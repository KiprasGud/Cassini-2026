"""Forecast of storm road blockage by falling trees (PLAN_V2 D1, WP11).

    python -m blackout.roads            # counts for the configured study area

Trees block a road the same way they break a line: a tree that is taller than its distance to the road
can reach it. Per drivable road edge:

    share   = fraction of points along the edge within reach of forest (distance to forest < H)
    p_km    = sigmoid(B0 + B_REACH*share + B_GUST*(gust - 20) + B_SOIL*soil)
    p_block = 1 - (1 - p_km) ** (length_in_reach_km)

H is the stand height: from `stand_height` (metres per edge, e.g. VMT cadastre via WP02) when given,
otherwise DEFAULT_STAND_H_M (assumption). Gust and soil come from the nearest power-line segment of the
pipeline's storm forcing. The slopes are judgement, B0 is set so the 22 Aug 2026 storm gives tens of
likely-blocked forest roads in Varėna, not thousands (docs/ROADS.md). Output is INFERRED.
"""
from __future__ import annotations

import sys

import numpy as np
import pandas as pd
import geopandas as gpd

import config

DEFAULT_STAND_H_M = 20.0   # mature pine/spruce stand height in southern Lithuania (assumption)
B0, B_REACH, B_GUST, B_SOIL = -5.8, 2.5, 0.25, 0.5
STEP_M = 40.0
MIN_P = 0.05               # edges below this are not returned (keeps the map layer small)


def _note(*a):
    from blackout.sources import note
    note(*a)


def _points(edges: gpd.GeoDataFrame, step=STEP_M):
    pts, owner = [], []
    for i, g in enumerate(edges.geometry):
        n = max(2, int(g.length // step) + 1)
        for d in np.linspace(0, g.length, n):
            pts.append(g.interpolate(d))
            owner.append(i)
    return gpd.GeoSeries(pts, crs=edges.crs), np.asarray(owner)


def _per_edge_forcing(edges, seg, values, default):
    """Value of the nearest line segment (within 20 km) at each edge midpoint."""
    if seg is None or values is None or not len(seg):
        return np.full(len(edges), default)
    values = np.asarray(values, float)
    from scipy.spatial import cKDTree
    sm = seg.geometry.interpolate(0.5, normalized=True)
    em = edges.geometry.interpolate(0.5, normalized=True)
    d, i = cKDTree(np.c_[sm.x, sm.y]).query(np.c_[em.x, em.y])
    return np.where(d <= 20_000, values[i], np.nanmedian(values))


def reach_share(edges: gpd.GeoDataFrame, forest: gpd.GeoDataFrame, stand_h) -> np.ndarray:
    """Share of each edge's sample points that a tree of height stand_h (per edge) can reach."""
    pts, owner = _points(edges)
    H = np.broadcast_to(np.asarray(stand_h, float), (len(edges),))[owner]
    near = gpd.sjoin_nearest(gpd.GeoDataFrame(geometry=pts), forest[["geometry"]],
                             max_distance=float(np.nanmax(H)) if len(H) else 0.0, how="left",
                             distance_col="d")
    near = near[~near.index.duplicated()]
    reach = (near["d"].values < H) & near["index_right"].notna().values
    return np.bincount(owner, weights=reach, minlength=len(edges)) / np.bincount(owner, minlength=len(edges))


def road_blockage(edges, forest, seg=None, gust=None, soil=None, stand_height=None):
    """p_block per road edge (index preserved) for edges with p_block >= MIN_P; None without inputs."""
    if edges is None or forest is None or not len(edges) or not len(forest):
        return None
    edges = edges.to_crs(config.METRIC_CRS)
    forest = forest.to_crs(config.METRIC_CRS)
    H = DEFAULT_STAND_H_M if stand_height is None else stand_height
    share = reach_share(edges, forest, H)
    g = _per_edge_forcing(edges, seg, gust, getattr(config, "FALLBACK_GUST_MS", 28.0))
    s = _per_edge_forcing(edges, seg, soil, 0.0)
    z = B0 + B_REACH * share + B_GUST * (g - 20.0) + B_SOIL * s
    p_km = 1 / (1 + np.exp(-z))
    km = edges.length.values * share / 1000
    p = np.where(share > 0, 1 - (1 - p_km) ** km, 0.0)
    out = pd.DataFrame({"p_block": np.round(p, 3), "reach_share": np.round(share, 2),
                        "cleared_by_h": float(getattr(config, "ROAD_CLEAR_MEDIAN_H", 4.0))},
                       index=edges.index)
    out = out[out["p_block"] >= MIN_P]
    roads = len({frozenset(k[:2]) for k in out.index}) if isinstance(out.index, pd.MultiIndex) else len(out)
    likely = out[out["p_block"] >= 0.2]
    n_likely = len({frozenset(k[:2]) for k in likely.index}) if isinstance(out.index, pd.MultiIndex) else len(likely)
    _note("road_blockage", "INFERRED", "trees within reach of forest roads x ERA5 gust (blackout/roads.py)",
          f"{roads} roads with p_block >= {MIN_P}, {n_likely} with p_block >= 0.2; stand height "
          + ("per edge" if stand_height is not None else f"{DEFAULT_STAND_H_M:g} m assumed")
          + "; slopes by judgement, not validated against observed closures")
    return out


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    import osmnx as ox
    from blackout import sources as src
    G = src.load_roads_graph()
    edges = ox.graph_to_gdfs(G, nodes=False)
    from blackout.dispatch import BLOCK_CLASSES
    edges = edges[edges["highway"].astype(str).str.contains("|".join(BLOCK_CLASSES))]
    out = road_blockage(edges, src._osm("forest"))
    if out is None:
        print("no roads or forest layer")
        return
    print(out["p_block"].describe().round(3).to_string())


if __name__ == "__main__":
    main()
