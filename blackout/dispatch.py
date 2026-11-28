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
    note("road_blockage_s1", "INFERRED", "Sentinel-1 change along forest roads (candidates)",
         f"{n_roads(hits.index)} roads with a forest-masked S1 VV drop > 3 dB (~{px_m:.0f} m pixels), "
         f"{n_roads(hits[hits.in_area & ~hits.residential].index)} rural roads inside the area; "
         "post-event image of 27 Aug, not field-validated: shown as 'needs field check', not used to block")
    return hits


def blocked_edges(G, seg, p_seg, forest_gdf, s1_change=None, gust=None, soil=None):
    """Road blockages by kind (PLAN_V2 D), indexed by directed graph edge (u, v, key).

    forecast     - trees falling on forest roads (blackout/roads.py, WP11), p_block per edge: dispatch
                   multiplies travel time by min(1 / (1 - p_block), MAX_SLOWDOWN).
    s1_candidate - post-event Sentinel-1 change next to a forest road; shown, not used for routing.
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
    fc = block[block["kind"] == "forecast"]
    for (u, v, k), p in zip(fc.index, fc["p_block"].astype(float)):
        if H.has_edge(u, v, k) and np.isfinite(p):
            H[u][v][k]["travel_time"] = H[u][v][k]["travel_time"] * min(1 / max(1 - p, 1e-6), MAX_SLOWDOWN)
    return H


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
        ok = "AUTHENTICATED" if s.get("authenticated") else "NOT AUTHENTICATED"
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
    if n_crews > 1:
        status[1] = "FAILED - simulated spoofing (demo scenario)"
        note("osnma_spoof_demo", "SIMULATED", "hard-coded spoofing failure on crew C2",
             "demo scenario only; no spoofing was observed")
    return status


def dispatch(G, masts, villages, covers, depots, block):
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
    per_depot = depots["crews"].astype(int) if "crews" in depots else [config.CREWS_PER_DEPOT] * len(depots)
    for n, name, k in zip(dnodes, depots["name"], per_depot):
        for c in range(k):
            crews.append({"crew": f"C{len(crews) + 1}", "depot": name, "node": n,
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
    legs = []
    while remaining:
        best = None
        for c in crews:
            if c["jobs"] >= MAX_JOBS_PER_CREW:
                continue
            dist, paths = times_from(c["node"])
            for mid in sorted(remaining):  # deterministic tie-breaking across processes
                tt = dist.get(tnode[mid])
                if tt is None:
                    continue
                arrive = c["t"] + tt / 3600 + config.SETUP_H
                on_time = arrive <= tinfo.at[mid, "deadline_h"]
                score = tinfo.at[mid, "value"] / arrive * (1.5 if on_time else 0.4)
                if best is None or score > best[0]:
                    best = (score, c, mid, arrive, on_time, paths[tnode[mid]])
        if best is None:
            break
        _, c, mid, arrive, on_time, path = best
        coords = [(H.nodes[n]["x"], H.nodes[n]["y"]) for n in path]
        if len(coords) < 2:
            coords = coords * 2
        legs.append({"crew": c["crew"], "depot": c["depot"], "seq": c["jobs"] + 1,
                     "mast_id": mid, "operator": tinfo.at[mid, "operator"],
                     "depart_h": round(c["t"], 2), "arrive_h": round(arrive, 2),
                     "deadline_h": float(tinfo.at[mid, "deadline_h"]), "on_time": bool(on_time),
                     "people_value": round(float(tinfo.at[mid, "value"]), 1),
                     "osnma": c["osnma"], "geometry": LineString(coords)})
        c.update(node=tnode[mid], t=arrive, jobs=c["jobs"] + 1)
        remaining.discard(mid)
    routes = gpd.GeoDataFrame(legs, crs=config.METRIC_CRS) if legs else \
        gpd.GeoDataFrame(columns=["geometry"], crs=config.METRIC_CRS)
    return routes, crews
