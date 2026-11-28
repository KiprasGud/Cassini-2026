"""Generator / comms-kit crew dispatch.

Greedy assignment: repeatedly pick the (crew, mast) pair with the best
value / arrival-time, preferring arrivals before the mast's battery deadline.
Routing uses the OSM road graph: confirmed blockages removed, forecast ones slowed.
Crew positions carry a Galileo OSNMA trust flag (see osnma/).
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd
import geopandas as gpd
import networkx as nx
from shapely.geometry import LineString

import config
from blackout.sources import note, _sample_points_along

MAX_JOBS_PER_CREW = 3
MOBILISE_H = config.MOBILISE_H  # crews leave the depot after the gust front (WP06 audit)
BLOCK_CLASSES = ("unclassified", "track", "service", "residential", "tertiary")


def depot_inventory(depots, path=None):
    """Read optional per-depot inventory; missing depots use labelled demo assumptions.

    JSON: {"source": "https://...", "depots": [{"name": str, "crews": int,
    "generators": int, "connectors": [str]}]}. Generator counts are total per depot.
    """
    path = path or getattr(config, "DEPOT_INVENTORY", None) or config.RAW / "osm" / "depot_inventory.json"
    names = list(depots["name"])
    per = (depots["crews"].astype(int).tolist() if "crews" in depots  # by station kind (config.CREWS_BY_KIND)
           else [config.CREWS_PER_DEPOT] * len(names))
    defaults = {name: {"crews": k, "generators": k * MAX_JOBS_PER_CREW, "connectors": []}
                for name, k in zip(names, per)}
    if not path.exists():
        note("depot_inventory", "SIMULATED", "default inventory assumptions",
             f"{config.CREWS_PER_DEPOT} crew(s) per depot, {MAX_JOBS_PER_CREW} generators per crew; connector compatibility unknown")
        return defaults
    data = json.loads(path.read_text(encoding="utf-8"))
    source = data.get("source", "")
    operator = isinstance(source, str) and source.startswith("operator input")  # serve.py re-plan form
    if not isinstance(source, str) or not (operator or source.startswith(("https://", "http://"))):
        raise ValueError("depot inventory requires an http(s) source URL or 'operator input ...'")
    entries = data.get("depots")
    if not isinstance(entries, list):
        raise ValueError("depot inventory requires a depots list")
    seen = set()
    for row in entries:
        name = row.get("name")
        if name not in defaults or name in seen:
            raise ValueError(f"unknown or duplicate depot inventory name: {name}")
        crews, generators, connectors = row.get("crews"), row.get("generators"), row.get("connectors")
        if any(isinstance(x, bool) or not isinstance(x, int) or x < 0 for x in (crews, generators)):
            raise ValueError(f"{name}: crews and generators must be nonnegative integers")
        if not isinstance(connectors, list) or any(not isinstance(x, str) or not x.strip() for x in connectors):
            raise ValueError(f"{name}: connectors must be a list of nonempty strings")
        defaults[name] = {"crews": crews, "generators": generators, "connectors": connectors}
        seen.add(name)
    note("depot_inventory", "INFERRED", "operator-entered inventory" if operator else source,
         (f"{source}; " if operator else "")
         + f"{len(seen)} depot inventories supplied; {len(set(names) - seen)} use simulated defaults; connector matches only where known")
    return defaults


def marginal_people_value(mast_index, covers, down, population, vulnerability, served_at, hour_index):
    """Expected people with silence prevented at least once from arrival onward."""
    result = 0.0
    for v in np.flatnonzero(covers[:, mast_index]):
        affected = down[mast_index, :, hour_index:].copy()
        for other in np.flatnonzero(covers[v]):
            if other == mast_index:
                continue
            other_down = down[other, :, hour_index:].copy()
            if other in served_at:
                other_down[:, max(0, served_at[other] - hour_index):] = False
            affected &= other_down
        result += float(population[v] * vulnerability[v] * affected.any(axis=1).mean())
    return result


def schedule_refuels(G, routes, crews, masts, fuel_h, horizon):
    """Schedule finite-fuel visits after deliveries, including depot pickup/travel time.

    A crew returns to its depot for each refill, then travels to its earliest-expiring
    generator. Fuel availability and refill quantities are assumptions, not measured.
    """
    import osmnx as ox
    if fuel_h <= 0 or not np.isfinite(fuel_h):
        raise ValueError("finite positive generator runtime required")
    if routes is None or not len(routes):
        return {}, []
    H = G
    nodes = ox.distance.nearest_nodes(H, masts.geometry.x.values, masts.geometry.y.values)
    mast_nodes = dict(zip(masts["mast_id"], nodes))
    visits, events = {}, []
    for crew in crews:
        jobs = routes[routes["crew"] == crew["crew"]]
        if jobs.empty:
            continue
        due = {row.mast_id: float(row.arrive_h) + fuel_h for row in jobs.itertuples()}
        now, location, depot = float(crew["t"]), crew["node"], crew["home_node"]
        while due:
            mid = min(due, key=lambda key: (due[key], key))
            if due[mid] > horizon:
                break
            try:
                to_depot = nx.shortest_path_length(H, location, depot, weight="travel_time") / 3600
                to_mast = nx.shortest_path_length(H, depot, mast_nodes[mid], weight="travel_time") / 3600
            except nx.NetworkXNoPath:
                due.pop(mid)
                continue
            trip_h = to_depot + to_mast + config.SETUP_H
            depart = max(now, due[mid] - trip_h)
            arrival = depart + trip_h
            if arrival > horizon:
                break
            visits.setdefault(mid, []).append(arrival)
            events.append({"crew": crew["crew"], "mast_id": mid, "depart_h": round(depart, 3),
                           "arrive_h": round(arrival, 3), "previous_expiry_h": round(due[mid], 3)})
            now, location, due[mid] = arrival, mast_nodes[mid], arrival + fuel_h
        try:
            seconds = nx.shortest_path_length(H, location, depot, weight="travel_time")
            crew["return_h"] = round(now + seconds / 3600, 2)
        except nx.NetworkXNoPath:
            crew["return_h"] = None
    return visits, events


def n_roads(edge_index) -> int:
    """Number of distinct roads in a list of directed (u, v, key) edges: a two-way road is 2 edges."""
    return len({frozenset((u, v)) for u, v, *_ in edge_index})


HARD_KINDS = ("s1_confirmed", "reported", "manual")  # removed from the road graph
MAX_SLOWDOWN = 5.0  # cap on the expected-delay factor 1 / (1 - p_block) of a forecast blockage
BLOCK_COLUMNS = ["kind", "p_block", "cleared_by_h", "geometry"]


def _empty_block(crs):
    return gpd.GeoDataFrame({c: [] for c in BLOCK_COLUMNS[:-1]}, geometry=[], crs=crs)


def _s1_candidates(cand, s1_change):
    """Forest roads with a forest-masked S1 VV drop > 3 dB (post-event, unvalidated: shown, not blocked)."""
    from blackout.s1_change import _pixel_m, road_fractions
    from blackout.sources import _osm
    adj, forest_adj = road_fractions(cand, s1_change)
    px_m = _pixel_m(s1_change[1], s1_change[2], s1_change[0].shape[0])
    area = _osm("area")
    mid = cand.geometry.interpolate(0.5, normalized=True)
    inside = mid.within(area.union_all()).values if area is not None else np.ones(len(cand), bool)
    raw = (adj > 0.3) & (forest_adj >= 0.5)
    hits = cand[raw].assign(kind="s1_candidate", p_block=np.nan, cleared_by_h=np.nan,
                            in_area=inside[raw],
                            residential=cand["highway"].astype(str).str.contains("residential").values[raw])
    hits["reason"] = ["; ".join(x for x in ("outside study area" if not a else "", "residential street" if r else "")
                                if x) or "needs field check" for a, r in zip(hits["in_area"], hits["residential"])]
    note("road_blockage_s1", "INFERRED", "Sentinel-1 change along forest roads (candidates)",
         f"{n_roads(hits.index)} roads with a forest-masked S1 VV drop > 3 dB (~{px_m:.0f} m pixels), "
         f"{n_roads(hits[hits.in_area & ~hits.residential].index)} rural roads inside the area; "
         "post-event image of 27 Aug, not field-validated: shown as 'needs field check', not used to block")
    return hits


def blocked_edges(G, seg, p_seg, forest_gdf, s1_change=None, gust=None, soil=None):
    """Road blockages by kind (PLAN_V2 D), indexed by directed graph edge (u, v, key).

    forecast     - trees falling on forest roads (blackout/roads.py, WP11), p_block per edge: dispatch
                   multiplies travel time by min(1 / (1 - p_block), MAX_SLOWDOWN).
    s1_candidate - post-event Sentinel-1 change next to a forest road; shown and slowed 1.5x, not removed.
    s1_confirmed, reported, manual - removed from the graph (none are produced automatically yet).
    """
    import osmnx as ox
    edges = ox.graph_to_gdfs(G, nodes=False)
    hw = edges["highway"].astype(str)
    cand = edges[hw.str.contains("|".join(BLOCK_CLASSES))].copy()
    parts = []
    try:
        from blackout import roads as wp11
    except ImportError:
        wp11 = None
    fc = wp11.road_blockage(cand, forest_gdf, seg, gust, soil) if wp11 is not None else None
    if fc is not None and len(fc):
        parts.append(cand.loc[fc.index, ["geometry"]].join(fc[["p_block", "cleared_by_h"]]).assign(
            kind="forecast"))
    elif forest_gdf is not None and len(seg) and (p_seg > 0.15).any():
        risky = seg[p_seg > 0.15]
        near = gpd.sjoin_nearest(cand[["geometry"]], risky[["geometry"]], max_distance=150,
                                 how="inner").index.unique()
        sub = cand.loc[near]
        mids = gpd.GeoDataFrame(geometry=sub.geometry.interpolate(0.5, normalized=True), crs=sub.crs)
        in_forest = gpd.sjoin(mids, forest_gdf[["geometry"]], predicate="within").index.unique()
        sub = sub.loc[in_forest]
        parts.append(sub[["geometry"]].assign(kind="forecast", p_block=0.5,
                                              cleared_by_h=float(config.ROAD_CLEAR_MEDIAN_H)))
        note("road_blockage", "SIMULATED", "forest roads within 150 m of high-risk lines, p_block 0.5",
             f"{n_roads(sub.index)} roads; blackout/roads.py (WP11) not available")
    else:
        note("road_blockage", "SIMULATED", "none (no risky segments / forest layer)")
    if s1_change is not None:
        parts.append(_s1_candidates(cand, s1_change))
    if not parts:
        return _empty_block(G.graph.get("crs", config.METRIC_CRS))
    out = pd.concat(parts)
    out = out[~out.index.duplicated(keep="first")]
    return gpd.GeoDataFrame(out, geometry="geometry", crs=cand.crs)


def routing_graph(G, block):
    """Copy of G with hard blockages removed and forecast blockages slowed by their expected delay.
    `block` is a blocked_edges() frame or a plain list of (u, v, key) edges (all hard)."""
    H = G.copy()
    if block is None or not len(block):
        return H
    if isinstance(block, (list, tuple)):
        H.remove_edges_from(block)
        return H
    H.remove_edges_from(list(block.index[block["kind"].isin(HARD_KINDS)]))
    for u, v, k in block.index[block["kind"] == "s1_candidate"]:  # radar hint, not a closure: slow 1.5x
        if H.has_edge(u, v, k):
            H[u][v][k]["travel_time"] = H[u][v][k]["travel_time"] * 1.5
    fc = block[block["kind"] == "forecast"]
    for (u, v, k), p in zip(fc.index, fc["p_block"].astype(float)):
        if H.has_edge(u, v, k) and np.isfinite(p):
            H[u][v][k]["travel_time"] = H[u][v][k]["travel_time"] * min(1 / max(1 - p, 1e-6), MAX_SLOWDOWN)
    return H


DETOUR_MIN_P = 0.2  # a forecast blockage counts as "avoided" from this p_block on (the map shows the same set)


def block_pair_id(u, v) -> str:
    """Stable id of a road between two graph nodes, independent of direction (matches blocked_roads.geojson)."""
    a, b = sorted((int(u), int(v)))
    return f"{a}-{b}"


def path_time_s(G, path) -> float:
    """Travel time (s) of a node path on G, taking the fastest parallel edge between each pair."""
    return float(sum(min(d.get("travel_time", 0.0) for d in G[u][v].values()) for u, v in zip(path, path[1:])))


def likely_blocks(block) -> dict:
    """{block_pair_id: p} for roads that are hard-closed (p = 1) or forecast blocked with p >= DETOUR_MIN_P."""
    if block is None or not len(block):
        return {}
    if isinstance(block, (list, tuple)):
        return {block_pair_id(u, v): 1.0 for u, v, *_ in block}
    worst = {}
    for (u, v, _k), kind, p in zip(block.index, block["kind"], block["p_block"].astype(float)):
        if kind in HARD_KINDS:
            p = 1.0
        elif kind != "forecast" or not np.isfinite(p) or p < DETOUR_MIN_P:
            continue
        key = block_pair_id(u, v)
        worst[key] = max(worst.get(key, 0.0), float(p))
    return worst


def crossed_blocks(path, block) -> list[str]:
    """Likely blocked roads the chosen path still uses (no faster way around): the expected delay is already in
    the arrival time; on the ground the crew must clear or pass them."""
    worst = likely_blocks(block)
    return list(dict.fromkeys(k for k in (block_pair_id(u, v) for u, v in zip(path, path[1:])) if k in worst))


def detour_info(G, path, block):
    """Compare the chosen path with the naive fastest path on the unblocked graph G.

    Returns None when the naive path is the chosen one or uses no blockage worth avoiding. Otherwise a dict:
    avoided_blocks (roads on the naive path that are blocked: hard kinds, or forecast with p >= DETOUR_MIN_P),
    avoided_p_max, avoided_ids (block_pair_id), detour_min (extra minutes on unblocked times) and naive_path.
    "Avoided" means the planner expects a delay there (forecast p_block), not that the road is certainly closed."""
    if block is None or not len(block) or len(path) < 2:
        return None
    if isinstance(block, (list, tuple)):  # plain edge list = hard closures (see routing_graph)
        block = pd.DataFrame({"kind": "manual", "p_block": 1.0}, index=pd.MultiIndex.from_tuples(list(block)))
    try:
        naive = nx.shortest_path(G, path[0], path[-1], weight="travel_time")
    except (nx.NetworkXNoPath, nx.NodeNotFound):
        return None
    if list(naive) == list(path):
        return None
    worst = likely_blocks(block)
    chosen = {block_pair_id(u, v) for u, v in zip(path, path[1:])}
    hit = [block_pair_id(u, v) for u, v in zip(naive, naive[1:])]
    hit = list(dict.fromkeys(k for k in hit if k in worst and k not in chosen))
    if not hit:
        return None
    return {"avoided_blocks": len(hit), "avoided_p_max": round(max(worst[k] for k in hit), 2), "avoided_ids": hit,
            "detour_min": round((path_time_s(G, path) - path_time_s(G, naive)) / 60, 1), "naive_path": list(naive)}


def load_osnma_status() -> dict | None:
    f = config.PROCESSED / "osnma_status.json"
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else None


def osnma_crew_status(n_crews: int):
    """Trust flag per crew from Galileo OSNMA (contract C01, see docs/handoff/WP01.md).

    REAL only for a crew-phone recording that authenticated; OSNMAlib's bundled sample is a real
    cryptographic check of real Galileo signals but not of a crew device, so it is PARTIAL.
    Crew C2's spoofing failure is a hard-coded demo scenario and is labelled as such.
    """
    s = load_osnma_status()
    if s is not None:
        n_auth = s.get("max_authenticated_satellites") or 0
        ok = "AUTHENTICATED" if s.get("authenticated") else ("PARTIALLY AUTHENTICATED" if 0 < n_auth < 4 else "NOT AUTHENTICATED")
        detail = (f"{s.get('input')}: {ok}, {s.get('max_authenticated_satellites')} sats, "
                  f"TTFAF {s.get('ttfaf_s')} s")
        if s.get("crew_device") and s.get("authenticated"):
            real = ok
            note("osnma", "REAL", "OSNMAlib on crew phone GnssLogger recording", detail)
        else:
            real = f"{ok} (OSNMAlib sample recording, not crew device)" if not s.get("crew_device") else ok
            note("osnma", "PARTIAL", s.get("label", "OSNMAlib on recorded Galileo data"),
                 f"real OSNMA verification of the {s.get('recording_start_utc')} recording: {detail}; "
                 "the same result is applied to every crew for the demo")
    else:
        real = "AUTHENTICATED (simulated)"
        note("osnma", "SIMULATED", "no OSNMA run yet", "run osnma/run_osnma.py --sample")
    status = [real] * n_crews
    # storm demo only: a forecast or an operator's own inventory must not silently lose a crew
    if n_crews > 1 and not config.SCENARIO and not getattr(config, "DEPOT_INVENTORY", None):
        status[1] ="FAILED - simulated spoofing (demo scenario)"
        note("osnma_spoof_demo", "SIMULATED", "hard-coded spoofing failure on crew C2",
             "demo scenario only; no spoofing was observed")
    return status


def dispatch(G, masts, villages, covers, depots, block, down=None, T=None):
    import osmnx as ox
    H = routing_graph(G, block)

    # value of rescuing a mast = people who depend on it, shared among the masts covering them
    share = covers / np.maximum(covers.sum(1, keepdims=True), 1)
    w = (villages["population"] * villages["vulnerability"] * villages["p_silent_24h"]).values
    value = (share * w[:, None]).sum(0)
    targets = masts.assign(value=value)
    targets = targets[(targets.value > 1) & targets.deadline_h.notna()].sort_values(
        "value", ascending=False).head(40)
    if not len(targets) or not len(depots):
        osnma_crew_status(0)  # still record where crew trust would come from
        return gpd.GeoDataFrame(columns=["geometry"], crs=config.METRIC_CRS), []

    tnode = dict(zip(targets.mast_id, ox.distance.nearest_nodes(
        H, targets.geometry.x.values, targets.geometry.y.values)))
    dnodes = ox.distance.nearest_nodes(H, depots.geometry.x.values, depots.geometry.y.values)
    crews = []
    inventory = depot_inventory(depots)
    for i, (n, name) in enumerate(zip(dnodes, depots["name"])):
        spec = inventory[name]
        for c in range(spec["crews"]):
            capacity = spec["generators"] // spec["crews"] + (c < spec["generators"] % spec["crews"])
            crews.append({"crew": f"C{len(crews) + 1}", "depot": name, "node": n,
                          "home_node": n, "capacity": int(capacity), "connectors": spec["connectors"],
                          "t": MOBILISE_H, "jobs": 0})
    trust = osnma_crew_status(len(crews))
    for c, t in zip(crews, trust):
        c["osnma"] = t

    cache = {}

    def times_from(node):
        if node not in cache:
            cache[node] = nx.single_source_dijkstra(H, node, weight="travel_time")
        return cache[node]

    remaining = set(targets.mast_id)
    tinfo = targets.set_index("mast_id")
    mast_positions = {mid: i for i, mid in enumerate(masts["mast_id"])}
    served_at = {}
    legs = []
    while remaining:
        best = None
        for c in crews:
            if down is not None and config.PLAN_EXCLUDE_UNVERIFIED_CREWS and not str(c["osnma"]).startswith("AUTHENTICATED"):
                continue
            if c["jobs"] >= c["capacity"]:
                continue
            dist, paths = times_from(c["node"])
            for mid in sorted(remaining):  # deterministic tie-breaking across processes
                tt = dist.get(tnode[mid])
                if tt is None:
                    continue
                arrive = c["t"] + tt / 3600 + config.SETUP_H
                on_time = arrive <= tinfo.at[mid, "deadline_h"]
                connector = tinfo.at[mid, "connector_type"] if "connector_type" in tinfo else None
                if connector and not pd.isna(connector) and c["connectors"] and connector not in c["connectors"]:
                    continue
                value_now = tinfo.at[mid, "value"]
                if down is not None and T is not None:
                    if arrive > T[-1]:
                        continue
                    hour_index = min(int(np.searchsorted(T, arrive)), len(T) - 1)
                    value_now = marginal_people_value(mast_positions[mid], covers, down,
                                                      villages["population"].values, villages["vulnerability"].values,
                                                      served_at, hour_index)
                if value_now <= 0:
                    continue
                score = value_now / max(arrive, 1e-6) * (1.5 if on_time else 0.4)
                if best is None or score > best[0]:
                    best = (score, c, mid, arrive, on_time, paths[tnode[mid]], value_now)
        if best is None:
            break
        _, c, mid, arrive, on_time, path, value_now = best
        coords = [(H.nodes[n]["x"], H.nodes[n]["y"]) for n in path]
        if len(coords) < 2:
            coords = coords * 2
        det = detour_info(G, path, block)
        legs.append({"crew": c["crew"], "depot": c["depot"], "seq": c["jobs"] + 1,
                     "mast_id": mid, "operator": tinfo.at[mid, "operator"],
                     "depart_h": round(c["t"], 2), "arrive_h": round(arrive, 2),
                     "deadline_h": float(tinfo.at[mid, "deadline_h"]), "on_time": bool(on_time),
                     "people_value": round(float(value_now), 1),
                     "osnma": c["osnma"],
                     "avoided_blocks": det["avoided_blocks"] if det else 0,
                     "avoided_p_max": det["avoided_p_max"] if det else None,
                     "avoided_ids": ",".join(det["avoided_ids"]) if det else "",
                     "detour_min": det["detour_min"] if det else 0.0,
                     "crossed_ids": ",".join(crossed_blocks(path, block)),
                     "naive_coords": [(G.nodes[n]["x"], G.nodes[n]["y"]) for n in det["naive_path"]] if det else None,
                     "geometry": LineString(coords)})
        c.update(node=tnode[mid], t=arrive, jobs=c["jobs"] + 1)
        if T is not None:
            served_at[mast_positions[mid]] = min(int(np.searchsorted(T, arrive)), len(T) - 1)
        remaining.discard(mid)
    for crew in crews:
        distances, _ = times_from(crew["node"])
        seconds = distances.get(crew["home_node"])
        crew["return_h"] = round(crew["t"] + seconds / 3600, 2) if seconds is not None else None
    routes = gpd.GeoDataFrame(legs, crs=config.METRIC_CRS) if legs else \
        gpd.GeoDataFrame(columns=["geometry"], crs=config.METRIC_CRS)
    return routes, crews
