"""Generator / comms-kit crew dispatch.

Greedy assignment: repeatedly pick the (crew, mast) pair with the best
value / arrival-time, preferring arrivals before the mast's battery deadline.
Routing uses the OSM road graph with storm-blocked roads removed.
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


def blocked_edges(G, seg, p_seg, forest_gdf, s1_change=None):
    """Edges assumed impassable. With Sentinel-1: roads whose pixels changed > 3 dB.
    Without: forest roads running next to high-risk line segments (model inference).
    The S1 rule is forest-masked: > 30 % of the road's samples have a forest VV drop > 3 dB within
    1 pixel (3x3), and >= 50 % of its samples are within 1 pixel of forest (it is a forest road)."""
    import osmnx as ox
    edges = ox.graph_to_gdfs(G, nodes=False)
    hw = edges["highway"].astype(str)
    cand = edges[hw.str.contains("|".join(BLOCK_CLASSES))].copy()
    if s1_change is not None:
        from blackout.s1_change import _pixel_m, road_fractions
        adj, forest_adj = road_fractions(cand, s1_change)
        px_m = _pixel_m(s1_change[1], s1_change[2], s1_change[0].shape[0])
        # Only inside the study area and not residential streets: a town-street pixel mixes
        # buildings, gardens and trees, and WP05 found 40 of 45 unfiltered hits were town streets in
        # Alytus/Druskininkai (docs/S1_VALIDATION.md).
        from blackout.sources import _osm
        area = _osm("area")
        mid = cand.geometry.interpolate(0.5, normalized=True)
        inside = mid.within(area.union_all()).values if area is not None else np.ones(len(cand), bool)
        rural = ~cand["highway"].astype(str).str.contains("residential").values
        raw = (adj > 0.3) & (forest_adj >= 0.5)
        blocked = cand[raw & inside & rural]
        note("road_blockage", "INFERRED", "Sentinel-1 change along forest roads",
             f"forest-masked S1 VV drop > 3 dB next to non-residential roads in the study area: "
             f"{n_roads(blocked.index)} roads (of {n_roads(cand[raw].index)} before the area/street filter) "
             f"blocked (~{px_m:.0f} m pixels; not field-validated; post-event image of 27 Aug used as if known "
             "at dispatch time)")
    else:
        risky = seg[p_seg > 0.15]
        if len(risky) == 0 or forest_gdf is None:
            note("road_blockage", "SIMULATED", "none (no risky segments / forest layer)")
            return []
        near = gpd.sjoin_nearest(cand[["geometry"]], risky[["geometry"]], max_distance=150,
                                 how="inner").index.unique()
        cand = cand.loc[near]
        mids = gpd.GeoDataFrame(geometry=cand.geometry.interpolate(0.5, normalized=True),
                                crs=cand.crs)
        in_forest = gpd.sjoin(mids, forest_gdf[["geometry"]], predicate="within").index.unique()
        blocked = cand.loc[in_forest]
        r = np.random.default_rng(config.SEED + 7)
        blocked = blocked[r.random(len(blocked)) < 0.5]
        note("road_blockage", "SIMULATED", "random 50% of forest roads next to high-risk lines",
             f"{n_roads(blocked.index)} roads; replace with Sentinel-1 change when available")
    return list(blocked.index)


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
    H = G.copy()
    H.remove_edges_from(block)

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
    for i, (n, name) in enumerate(zip(dnodes, depots["name"])):
        for c in range(config.CREWS_PER_DEPOT):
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
