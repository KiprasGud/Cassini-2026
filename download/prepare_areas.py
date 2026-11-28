"""Crop national inputs into one area profile per municipality (PLAN_V2 A, national scope).

    python download/prepare_areas.py [--only varenos-r,vilniaus-m] [--buffer-km 15]

Reads (all of Lithuania):
  data/raw/osm_lt/           OSM layers + road network from `download/get_osm.py --pbf`
  data/raw/fire/             national fire stations (`download/get_fire_stations.py`)
  <AREAS_ROOT>/lt/raw/       ERA5/ERA5-Land, DEM tiles and the GHSL tile fetched with the "lt" profile
  data/raw/grid/             ESO lines, when present (WP04 `download/get_grid.py`)
  data/raw/s1/               Sentinel-1 20 m scenes for Varėna (the detailed area)
  data/raw/s1_lt/            Sentinel-1 national 50 m mosaic (`download/get_s1_national.py`), cropped into
                             every other area
Writes <AREAS_ROOT>/lt-<slug>/{profile.json, raw/..., processed/...}; AREAS_ROOT = $CASSINI_AREAS_ROOT
or data/areas. Every area gets its municipality polygon as area.gpkg plus a buffer of the other layers,
so masts, lines and roads just across the border still count. run_national.py then runs the pipeline
on each area.
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
import unicodedata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import geopandas as gpd
import numpy as np
import pandas as pd

import config

LT_OSM = config.ROOT / "data" / "raw" / "osm_lt"
LAYERS = ("power", "masts", "facilities", "places", "forest")
DETAIL_SLUG = "varenos-r"  # the S1 scenes in data/raw/s1 cover Varėna only


def slugify(name: str) -> str:
    n = name.replace(" savivaldybė", "").replace(" rajono", " r").replace(" miesto", " m")
    n = unicodedata.normalize("NFKD", n).encode("ascii", "ignore").decode().lower()
    return "-".join(n.replace(".", "").split())


def municipalities() -> gpd.GeoDataFrame:
    m = gpd.read_file(LT_OSM / "municipalities.gpkg").to_crs(config.METRIC_CRS)
    m["slug"] = m["name"].map(slugify)
    return m.sort_values("slug").reset_index(drop=True)


def _crop_raster(srcs: list[Path], bounds4326, dst: Path):
    import rasterio
    from rasterio.merge import merge
    if not srcs:
        return False
    w, s, e, n = bounds4326
    opened = [rasterio.open(p) for p in srcs]
    try:
        arr, tr = merge(opened, bounds=(w, s, e, n))
        prof = opened[0].profile.copy()
    finally:
        for o in opened:
            o.close()
    prof.update(driver="GTiff", height=arr.shape[1], width=arr.shape[2], transform=tr, compress="deflate",
                tiled=True)
    prof.pop("blockxsize", None), prof.pop("blockysize", None)
    dst.parent.mkdir(parents=True, exist_ok=True)
    with rasterio.open(dst, "w", **prof) as out:
        out.write(arr)
    return True


class RoadNet:
    """National drivable network, cropped per area into an osmnx-compatible graphml."""

    def __init__(self):
        self.nodes = gpd.read_parquet(LT_OSM / "roads_nodes.parquet")
        self.edges = gpd.read_parquet(LT_OSM / "roads_edges.parquet")
        self.edges_m = self.edges.geometry.to_crs(config.METRIC_CRS)

    def crop(self, zone, dst: Path):
        from pyrosm import OSM
        import osmnx as ox
        hit = self.edges_m.sindex.query(zone, predicate="intersects")
        e = self.edges.iloc[hit]
        ids = pd.unique(np.r_[e["u"].values, e["v"].values])
        nd = self.nodes[self.nodes["id"].isin(ids)]
        G = OSM.to_graph(nd, e, graph_type="networkx", osmnx_compatible=True, retain_all=False)
        G.graph["crs"] = "EPSG:4326"
        for _, _, d in G.edges(data=True):  # graphml needs scalars
            for k, v in list(d.items()):
                if k != "geometry" and not isinstance(v, (str, int, float, bool)):
                    d[k] = None if v is None or (isinstance(v, float) and np.isnan(v)) else str(v)
        dst.parent.mkdir(parents=True, exist_ok=True)
        ox.save_graphml(G, dst)
        return G.number_of_nodes(), G.number_of_edges()


def prepare(row, roads: RoadNet, national: Path, buffer_m: float, layers: dict, grid: dict):
    slug, name = row["slug"], row["name"]
    base = config.AREAS_ROOT / f"lt-{slug}"
    raw, proc = base / "raw", base / "processed"
    zone = row.geometry.buffer(buffer_m)
    bounds = gpd.GeoSeries([zone], crs=config.METRIC_CRS).to_crs("EPSG:4326").total_bounds
    w, s, e, n = [round(float(v), 4) for v in bounds]
    profile = {"id": f"lt-{slug}", "area_name": name, "area_osm_query": f"{name}, Lithuania",
               "bbox": [w, s, e, n], "storm_name": config.STORM_NAME, "storm_start_utc": config.STORM_START_UTC,
               "s1_early": list(config.S1_EARLY), "s1_pre": list(config.S1_PRE), "s1_post": list(config.S1_POST),
               "s1_relative_orbit": config.S1_REL_ORBIT, "era5_year": config.ERA5_YEAR,
               "era5_month": config.ERA5_MONTH, "era5_days": list(config.ERA5_DAYS)}
    base.mkdir(parents=True, exist_ok=True)
    (base / "profile.json").write_text(json.dumps(profile, ensure_ascii=False, indent=1), encoding="utf-8")
    osm = raw / "osm"
    osm.mkdir(parents=True, exist_ok=True)
    gpd.GeoDataFrame({"name": [name]}, geometry=[row.geometry], crs=config.METRIC_CRS).to_file(
        osm / "area.gpkg", driver="GPKG")
    for lname, g in layers.items():
        sub = g.iloc[g.sindex.query(zone, predicate="intersects")]
        if lname == "forest":
            sub = sub.clip(zone)
        sub.to_file(osm / f"{lname}.gpkg", driver="GPKG")
    nn, ne = roads.crop(zone, osm / "roads.graphml")
    # rasters and storm forcing
    for sub in ("era5",):
        src_dir = national / sub
        if src_dir.exists():
            (raw / sub).mkdir(parents=True, exist_ok=True)
            for f in src_dir.glob("*.nc"):
                shutil.copy2(f, raw / sub / f.name)
    _crop_raster(sorted((national / "dem").glob("*.tif")), (w, s, e, n), raw / "dem" / "copernicus_dem_area.tif")
    _crop_raster(sorted((national / "ghsl").glob("GHS_POP*.tif")), (w, s, e, n),
                 raw / "ghsl" / "ghsl_pop_2025_area.tif")
    fire = config.ROOT / "data" / "raw" / "fire" / "fire_stations.gpkg"
    if fire.exists():
        (raw / "fire").mkdir(parents=True, exist_ok=True)
        shutil.copy2(fire, raw / "fire" / fire.name)
    for gname, g in grid.items():  # ESO layers cropped to the buffered area
        (raw / "grid").mkdir(parents=True, exist_ok=True)
        g.iloc[g.sindex.query(zone, predicate="intersects")].to_file(raw / "grid" / gname, driver="GPKG")
    prepare_s1(slug, base, (w, s, e, n))
    proc.mkdir(parents=True, exist_ok=True)
    for f in ("calibration.json", "osnma_status.json", "osnma_track.geojson"):
        p = config.ROOT / "data" / "processed" / f
        if p.exists():
            shutil.copy2(p, proc / f)
    print(f"  lt-{slug}: {name}; roads {nn} nodes / {ne} edges", flush=True)


def prepare_s1(slug, base: Path, bounds):
    """Varėna: its 20 m orbit-153 scenes. Elsewhere: the national mosaic cropped to the area, and the
    profile's S1 dates/orbit set to the orbit used for most of the area."""
    raw_s1 = base / "raw" / "s1"
    if slug == DETAIL_SLUG and (config.ROOT / "data" / "raw" / "s1").exists():
        raw_s1.mkdir(parents=True, exist_ok=True)
        for f in (config.ROOT / "data" / "raw" / "s1").glob("*.tif"):
            shutil.copy2(f, raw_s1 / f.name)
        return
    import get_s1_national as s1n
    if not s1n.crop_area(bounds, raw_s1):
        return
    (raw_s1 / "pre_early.tif").unlink(missing_ok=True)
    dom = s1n.dominant_orbit(bounds)
    pf = base / "profile.json"
    if dom and pf.exists():
        prof = json.loads(pf.read_text(encoding="utf-8"))
        o, d0, d1 = dom
        prof.update(s1_relative_orbit=o, s1_pre=[d0, d0], s1_post=[d1, d1], s1_early=[d0, d0])
        pf.write_text(json.dumps(prof, ensure_ascii=False, indent=1), encoding="utf-8")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--only", help="comma-separated slugs")
    ap.add_argument("--buffer-km", type=float, default=15.0)
    ap.add_argument("--layers", help="re-crop only these OSM layers (e.g. places) in existing areas")
    ap.add_argument("--s1", action="store_true", help="only (re)crop Sentinel-1 into existing areas")
    a = ap.parse_args(argv)
    national = config.AREAS_ROOT / "lt" / "raw"
    mun = municipalities()
    if a.only:
        mun = mun[mun["slug"].isin(a.only.split(","))]
    print(f"Preparing {len(mun)} municipalities into {config.AREAS_ROOT}")
    if a.s1:
        for _, row in mun.iterrows():
            base = config.AREAS_ROOT / f"lt-{row['slug']}"
            prof = json.loads((base / "profile.json").read_text(encoding="utf-8"))
            prepare_s1(row["slug"], base, prof["bbox"])
        print(f"Sentinel-1 cropped into {len(mun)} areas")
        return
    layers = {n: gpd.read_file(LT_OSM / f"{n}.gpkg").to_crs(config.METRIC_CRS)
              for n in (a.layers.split(",") if a.layers else LAYERS)}
    if a.layers:
        for _, row in mun.iterrows():
            zone = row.geometry.buffer(a.buffer_km * 1000)
            osm = config.AREAS_ROOT / f"lt-{row['slug']}" / "raw" / "osm"
            for lname, g in layers.items():
                g.iloc[g.sindex.query(zone, predicate="intersects")].to_file(osm / f"{lname}.gpkg", driver="GPKG")
        print(f"re-cropped {', '.join(layers)} in {len(mun)} areas")
        return
    grid_dir = config.ROOT / "data" / "raw" / "grid"
    grid = {f.name: gpd.read_file(f).to_crs(config.METRIC_CRS) for f in sorted(grid_dir.glob("eso_*.gpkg"))}
    print(f"ESO layers: {', '.join(grid) or 'none (OSM medium voltage only)'}")
    roads = RoadNet()
    for _, row in mun.iterrows():
        prepare(row, roads, national, a.buffer_km * 1000, layers, grid)


if __name__ == "__main__":
    main()
