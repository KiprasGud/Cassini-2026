"""Distribution grid topology: substation-to-mast feeder paths (WP04, Contract C04).

    python -m blackout.grid

Builds a NetworkX graph from distribution line segments (snapping endpoints within 20 m),
identifies energized sources from OSM substations and HV/EHV junctions, and traces shortest
feeder paths to each mast. Returns [] for any mast with no reachable feeder path so the
pipeline falls back cleanly to k-nearest segments.
"""
from __future__ import annotations

import csv
import json
import math
import sys
from pathlib import Path
from typing import Any

import networkx as nx
import numpy as np

import config

DIST_CLASSES = {"LV/MV", "MV", "MV?", "proxy", "UG"}
SOURCE_CLASSES = {"HV", "EHV"}
SNAP_TOL_M = 20.0
HV_JOIN_TOL_M = 50.0


def _note_provenance(status: str, source: str, detail: str = "") -> None:
    try:
        from blackout import sources as src
        src.note("grid_topology", status, source, detail)
    except ImportError:
        pass


def substations():
    """Load OSM power substations as EPSG:3346 Points (columns: sub_id, voltage, geometry)."""
    p = config.RAW / "osm" / "power.gpkg"
    if not p.exists():
        return None
    try:
        import geopandas as gpd
    except ImportError:
        return None

    g = gpd.read_file(p)
    if not len(g) or "power" not in g.columns:
        return None
    subs = g[g["power"].isin(["substation", "transformer", "sub_station"])].copy()
    if not len(subs):
        return None
    subs = subs.to_crs(config.METRIC_CRS)
    subs["geometry"] = subs.geometry.centroid
    subs = subs.reset_index(drop=True)
    subs["sub_id"] = [f"S{i:03d}" for i in range(len(subs))]
    if "voltage" not in subs.columns:
        subs["voltage"] = ""
    return subs[["sub_id", "voltage", "geometry"]]


def _cluster_points(pts: list[tuple[float, float]], tol_m: float) -> tuple[list[tuple[float, float]], list[int]]:
    """Snap 2D points within tol_m into canonical cluster centroids; return (centers, pt_to_cluster)."""
    if not pts:
        return [], []
    arr = np.asarray(pts, dtype=float)
    n = len(arr)
    parent = list(range(n))

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a: int, b: int) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    # O(N^2) in blocks is trivial for <=10k endpoints; use KDTree if scipy is installed
    try:
        from scipy.spatial import cKDTree
        pairs = cKDTree(arr).query_pairs(tol_m)
        for a, b in pairs:
            union(a, b)
    except ImportError:
        tol2 = tol_m * tol_m
        for i in range(n):
            dx = arr[i + 1 :, 0] - arr[i, 0]
            dy = arr[i + 1 :, 1] - arr[i, 1]
            hits = np.where(dx * dx + dy * dy <= tol2)[0] + i + 1
            for j in hits:
                union(i, int(j))

    groups: dict[int, list[int]] = {}
    for i in range(n):
        groups.setdefault(find(i), []).append(i)

    centers: list[tuple[float, float]] = []
    mapping = [0] * n
    for cid, idxs in enumerate(groups.values()):
        cx = float(arr[idxs, 0].mean())
        cy = float(arr[idxs, 1].mean())
        centers.append((cx, cy))
        for i in idxs:
            mapping[i] = cid
    return centers, mapping


def _line_endpoints_and_len(geom: Any) -> tuple[tuple[float, float], tuple[float, float], float]:
    coords = list(geom.coords)
    return (float(coords[0][0]), float(coords[0][1])), (float(coords[-1][0]), float(coords[-1][1])), float(geom.length)


def feeders(
    masts,
    seg,
    sub_gdf=None,
    snap_tol_m: float = SNAP_TOL_M,
    hv_join_tol_m: float = HV_JOIN_TOL_M,
    max_mast_dist_m: float | None = None,
) -> list[list[int]]:
    """Return positional seg indices on the shortest MV/LV path from substation to each mast.

    Returns [] for any mast without a reachable feeder path within max_mast_dist_m.
    """
    n_masts = len(masts)
    if n_masts == 0 or len(seg) == 0:
        return [[] for _ in range(n_masts)]

    max_d = float(config.MAST_FEED_MAX_M if max_mast_dist_m is None else max_mast_dist_m)
    if sub_gdf is None:
        sub_gdf = substations()

    vclasses = list(seg["vclass"]) if "vclass" in seg else ["MV"] * len(seg)
    geoms = list(seg.geometry)

    dist_entries: list[tuple[int, tuple[float, float], tuple[float, float], float]] = []
    hv_points: list[tuple[float, float]] = []
    raw_endpoints: list[tuple[float, float]] = []

    for pos_idx, (vc, geom) in enumerate(zip(vclasses, geoms)):
        if geom is None or geom.is_empty:
            continue
        p0, p1, length = _line_endpoints_and_len(geom)
        if vc in SOURCE_CLASSES:
            if "source_start" not in seg or bool(seg.iloc[pos_idx]["source_start"]):
                hv_points.append(p0)
            if "source_end" not in seg or bool(seg.iloc[pos_idx]["source_end"]):
                hv_points.append(p1)
            continue
        if vc in DIST_CLASSES or vc not in SOURCE_CLASSES:
            dist_entries.append((pos_idx, p0, p1, max(length, 1.0)))
            raw_endpoints.extend([p0, p1])

    if not dist_entries:
        return [[] for _ in range(n_masts)]

    centers, ep_map = _cluster_points(raw_endpoints, snap_tol_m)
    G = nx.Graph()
    for cid, (cx, cy) in enumerate(centers):
        G.add_node(cid, x=cx, y=cy)

    for k, (seg_pos, _p0, _p1, length) in enumerate(dist_entries):
        u = ep_map[2 * k]
        v = ep_map[2 * k + 1]
        if u == v:
            continue
        if G.has_edge(u, v):
            if length < G[u][v]["weight"]:
                G[u][v]["weight"] = length
                G[u][v]["seg_pos"] = seg_pos
        else:
            G.add_edge(u, v, weight=length, seg_pos=seg_pos)

    source_coords: list[tuple[float, float]] = list(hv_points)
    if sub_gdf is not None and len(sub_gdf):
        for g in sub_gdf.geometry:
            source_coords.append((float(g.x), float(g.y)))

    if not source_coords or G.number_of_nodes() == 0:
        return [[] for _ in range(n_masts)]

    center_arr = np.asarray(centers, dtype=float)
    from scipy.spatial import cKDTree
    source_nodes = set(np.where(cKDTree(source_coords).query(center_arr)[0] <= hv_join_tol_m)[0].tolist())
    if not source_nodes:
        return [[] for _ in range(n_masts)]

    dists, paths = nx.multi_source_dijkstra(G, source_nodes, weight="weight")

    # Map each mast to nearest distribution segment within max_d
    from shapely.geometry import Point
    from shapely import STRtree
    mast_geoms = list(masts.geometry)
    seg_geoms = [geoms[e[0]] for e in dist_entries]
    seg_pos_list = [e[0] for e in dist_entries]
    seg_uv = [(ep_map[2 * k], ep_map[2 * k + 1]) for k in range(len(dist_entries))]
    tree = STRtree(seg_geoms)

    out: list[list[int]] = []
    for mg in mast_geoms:
        pt = Point(float(mg.x), float(mg.y))
        indexes, distances = tree.query_nearest(pt, max_distance=max_d, return_distance=True)
        if not len(indexes):
            out.append([])
            continue
        best_k = int(indexes[0])

        u, v = seg_uv[best_k]
        cand_nodes = [n for n in (u, v) if n in dists]
        if not cand_nodes:
            out.append([])
            continue
        target_node = min(cand_nodes, key=lambda n: dists[n])
        node_path = paths[target_node]
        edge_segs = [G[node_path[i]][node_path[i + 1]]["seg_pos"] for i in range(len(node_path) - 1)]
        term_seg = seg_pos_list[best_k]
        if term_seg not in edge_segs:
            edge_segs.append(term_seg)
        out.append(edge_segs)
    return out


def virtual_feeder_along_roads(
    mast_xy: tuple[float, float],
    substation_xy: tuple[float, float],
    roads_graph: nx.Graph,
) -> dict[str, Any]:
    """M2 fallback: infer a virtual road-following feeder when no MV segment lies within 3 km."""
    if roads_graph.number_of_nodes() == 0:
        return {"inferred": True, "nodes": [], "length_m": 0.0}

    nodes = list(roads_graph.nodes(data=True))
    coords = np.array([[d["x"], d["y"]] for _, d in nodes], dtype=float)
    m_idx = int(np.argmin(((coords - np.asarray(mast_xy)) ** 2).sum(axis=1)))
    s_idx = int(np.argmin(((coords - np.asarray(substation_xy)) ** 2).sum(axis=1)))
    m_node = nodes[m_idx][0]
    s_node = nodes[s_idx][0]
    try:
        path = nx.shortest_path(roads_graph, s_node, m_node, weight="length")
        length = float(nx.path_weight(roads_graph, path, weight="length"))
    except nx.NetworkXNoPath:
        path = []
        length = float(math.hypot(mast_xy[0] - substation_xy[0], mast_xy[1] - substation_xy[1]))
    return {"inferred": True, "nodes": path, "length_m": round(length, 1)}


ESO_FILES = {"lines": "eso_10kv.gpkg", "old": "eso_old_overhead.gpkg", "forest": "eso_forest_lines.gpkg"}
ESO_MATCH_M = 5.0  # an ESO 10 kV segment is "old" / "through forest" when its midpoint lies this close


def _study_box_3346():
    import geopandas as gpd
    from shapely.geometry import box
    return gpd.GeoSeries([box(*config.BBOX)], crs="EPSG:4326").to_crs(config.METRIC_CRS).total_bounds


def eso_lines(raw_dir: Path | str | None = None):
    """ESO 10 kV lines (download/get_grid.py) in the study area, EPSG:3346, with
    feeder_id (LINIJOS_ID), age_old (overhead > 20 years, senos_OL) and eso_flag (ESO's lines-through-forest
    list, linijos_miskams). Returns None when data/raw/grid/eso_10kv.gpkg is missing."""
    import geopandas as gpd
    d = Path(raw_dir) if raw_dir else config.RAW / "grid"
    if not (d / ESO_FILES["lines"]).exists():
        return None
    bb = tuple(_study_box_3346())
    g = gpd.read_file(d / ESO_FILES["lines"], bbox=bb).to_crs(config.METRIC_CRS)
    g = g[g.geometry.notna() & ~g.geometry.is_empty].explode(index_parts=False).reset_index(drop=True)
    if not len(g):
        return None
    g["feeder_id"] = g["LINIJOS_ID"].astype(str) if "LINIJOS_ID" in g else None
    mids = gpd.GeoDataFrame(geometry=g.geometry.interpolate(0.5, normalized=True), crs=g.crs)
    for key, col in (("old", "age_old"), ("forest", "eso_flag")):
        g[col] = False
        f = d / ESO_FILES[key]
        if f.exists():
            other = gpd.read_file(f, bbox=bb).to_crs(config.METRIC_CRS)
            if len(other):
                hit = gpd.sjoin_nearest(mids, other[["geometry"]], max_distance=ESO_MATCH_M, how="inner")
                g.loc[hit.index.unique(), col] = True
    g["vclass"] = "MV"
    _note_provenance("REAL", "ESO 10 kV feeders (LINIJOS_ID), public ArcGIS layers",
                     f"{len(g)} segments, {g['feeder_id'].nunique()} feeders in the study area")
    return g[["feeder_id", "age_old", "eso_flag", "vclass", "geometry"]]


def eso_feeders(masts, seg, max_dist_m: float | None = None) -> list[list[int]]:
    """Mast -> positional indices of every segment on the ESO feeder of its nearest 10 kV segment.

    A fault anywhere on a radial 10 kV feeder trips its breaker at the substation, so the mast loses
    power when any segment of the feeder fails (sectionalisers that isolate parts are ignored).
    Masts with no ESO segment within max_dist_m get []."""
    from scipy.spatial import cKDTree
    max_dist_m = config.MAST_FEED_MAX_M if max_dist_m is None else max_dist_m
    fid = seg["feeder_id"].values if "feeder_id" in seg else np.full(len(seg), None)
    has = np.array([f is not None and str(f) not in ("", "None", "nan") for f in fid])
    if not has.any() or not len(masts):
        return [[] for _ in range(len(masts))]
    pos = np.flatnonzero(has)
    mids = seg.geometry.iloc[pos].interpolate(0.5, normalized=True)
    d, i = cKDTree(np.c_[mids.x, mids.y]).query(np.c_[masts.geometry.x, masts.geometry.y])
    by_feeder: dict[str, list[int]] = {}
    for p in pos:
        by_feeder.setdefault(str(fid[p]), []).append(int(p))
    return [by_feeder[str(fid[pos[ii]])] if dd <= max_dist_m else [] for dd, ii in zip(d, i)]


def grid_coverage(osm_power, eso, municipalities):
    """km of line by class per municipality, OSM vs ESO (PLAN_V2 B1) -> DataFrame."""
    import geopandas as gpd
    import pandas as pd
    rows = []
    for _, m in municipalities.iterrows():
        r = {"municipality": m["name"], "area_km2": round(m.geometry.area / 1e6, 1)}
        for label, g, col in (("osm", osm_power, "power"), ("eso", eso, None)):
            if g is None:
                continue
            sub = g.iloc[g.sindex.query(m.geometry, predicate="intersects")].clip(m.geometry)
            if col:
                for k, v in (sub.length.groupby(sub[col].astype(str)).sum() / 1000).items():
                    r[f"osm_{k}_km"] = round(float(v), 1)
            else:
                r["eso_10kv_km"] = round(float(sub.length.sum() / 1000), 1)
        rows.append(r)
    out = pd.DataFrame(rows).fillna(0)
    osm_mv = out.filter(regex="osm_(line|minor_line)_km").sum(axis=1)
    out["osm_mv_per_100km2"] = (100 * osm_mv / out["area_km2"]).round(1)
    if "eso_10kv_km" in out:
        out["eso_10kv_per_100km2"] = (100 * out["eso_10kv_km"] / out["area_km2"]).round(1)
    return out


def import_eso_feeder_csv(csv_path: Path | str) -> dict[str, dict[str, Any]]:
    """M3 importer stub for ESO-provided feeder tables.

    Required CSV columns: mast_id, substation_id, feeder_id, seg_ids (semicolon-separated ints).
    """
    path = Path(csv_path)
    required = {"mast_id", "substation_id", "feeder_id", "seg_ids"}
    with path.open("r", encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        if not reader.fieldnames or not required.issubset(set(reader.fieldnames)):
            raise ValueError(f"ESO feeder CSV must contain columns {sorted(required)}, got {reader.fieldnames}")
        mapping: dict[str, dict[str, Any]] = {}
        for row in reader:
            mid = row["mast_id"].strip()
            raw_segs = [s.strip() for s in row["seg_ids"].split(";") if s.strip()]
            seg_ids = [int(s) for s in raw_segs]
            mapping[mid] = {
                "substation_id": row["substation_id"].strip(),
                "feeder_id": row["feeder_id"].strip(),
                "seg_ids": seg_ids,
            }
    return mapping


def _run_on_web_geojson() -> dict[str, Any]:
    """Standalone CLI demonstration using committed web/data/lines.geojson + masts.geojson."""
    from shapely.geometry import LineString, Point

    masts_fc = json.loads((config.WEB_DATA / "masts.geojson").read_text(encoding="utf-8"))
    lines_fc = json.loads((config.WEB_DATA / "lines.geojson").read_text(encoding="utf-8"))

    m_lon = 111320.0 * math.cos(math.radians(54.2))
    m_lat = 110574.0

    class _Table:
        def __init__(self, rows):
            self._rows = rows
            self.geometry = [r["geometry"] for r in rows]
            self.vclass = [r.get("vclass", "MV") for r in rows]

        def __len__(self):
            return len(self._rows)

        def __contains__(self, item):
            return item in ("vclass", "geometry")

        def __getitem__(self, item):
            return getattr(self, item)

    m_rows = []
    for f in masts_fc["features"]:
        lon, lat = f["geometry"]["coordinates"][:2]
        m_rows.append({"geometry": Point(lon * m_lon, lat * m_lat), "mast_id": f["properties"]["mast_id"]})

    s_rows = []
    for f in lines_fc["features"]:
        coords = [(c[0] * m_lon, c[1] * m_lat) for c in f["geometry"]["coordinates"]]
        s_rows.append({"geometry": LineString(coords), "vclass": f["properties"].get("vclass", "MV")})

    masts_tbl = _Table(m_rows)
    seg_tbl = _Table(s_rows)
    paths = feeders(masts_tbl, seg_tbl)
    mapped = sum(1 for p in paths if p)
    mean_segs = float(np.mean([len(p) for p in paths if p])) if mapped else 0.0
    return {
        "source": "web/data/lines.geojson + masts.geojson (HV/EHV junction proxy)",
        "masts_total": len(m_rows),
        "masts_mapped": mapped,
        "mapped_pct": round(100.0 * mapped / max(len(m_rows), 1), 1),
        "mean_feeder_segments": round(mean_segs, 2),
    }


def coverage_main() -> int:
    """python -m blackout.grid --coverage: OSM vs ESO km per municipality -> data/processed/grid_coverage.csv."""
    import geopandas as gpd
    lt = config.ROOT / "data" / "raw" / "osm_lt"
    if not (lt / "municipalities.gpkg").exists():
        print("needs data/raw/osm_lt/ (python download/get_osm.py --pbf)")
        return 1
    mun = gpd.read_file(lt / "municipalities.gpkg").to_crs(config.METRIC_CRS)
    osm = gpd.read_file(lt / "power.gpkg").to_crs(config.METRIC_CRS)
    osm = osm[osm.geom_type.isin(["LineString", "MultiLineString"])]
    eso_f = config.ROOT / "data" / "raw" / "grid" / ESO_FILES["lines"]
    eso = gpd.read_file(eso_f).to_crs(config.METRIC_CRS) if eso_f.exists() else None
    out = grid_coverage(osm, eso, mun)
    config.PROCESSED.mkdir(parents=True, exist_ok=True)
    out.to_csv(config.PROCESSED / "grid_coverage.csv", index=False)
    print(out.sort_values("osm_mv_per_100km2").to_string(index=False))
    return 0


def main(argv: list[str] | None = None) -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if "--coverage" in (argv if argv is not None else sys.argv[1:]):
        return coverage_main()
    power_gpkg = config.RAW / "osm" / "power.gpkg"
    if power_gpkg.exists():
        try:
            from blackout import sources as src
            seg = src.power_segments()
            masts = src.masts()
            subs = substations()
            paths = feeders(masts, seg, sub_gdf=subs)
            mapped = sum(1 for p in paths if p)
            pct = 100.0 * mapped / max(len(masts), 1)
            _note_provenance("INFERRED", "OSM substation->feeder NetworkX graph", f"{mapped}/{len(masts)} masts mapped ({pct:.1f}%)")
            print(f"OSM Grid topology: {mapped}/{len(masts)} masts mapped ({pct:.1f}%)")
            return 0
        except ImportError:
            pass

    stats = _run_on_web_geojson()
    print(f"Grid topology ({stats['source']}): {stats['masts_mapped']}/{stats['masts_total']} masts mapped "
          f"({stats['mapped_pct']}%), mean {stats['mean_feeder_segments']} segments/feeder")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
