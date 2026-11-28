"""Masts, operators and coverage (WP03, contract C03).

Sources
-------
1. OpenCelliD per-country export ``data/raw/cells/246.csv.gz`` (crowdsourced cell positions, CC BY-SA 4.0,
   https://docs.opencellid.org/docs/attribution). Columns per
   https://docs.opencellid.org/docs/downloads/database-format :
   radio, mcc, net, area, cell, unit, lon, lat, range (metres), samples, changeable, created, updated,
   averageSignal. The file may or may not carry a header row; both are handled.
2. OpenStreetMap ``data/raw/osm/masts.gpkg`` (ODbL) - physical towers, used to snap cell sites onto a real
   structure and as the fallback when no cell file is present.

Method (M1)
-----------
* Cells inside ``config.BBOX`` with MCC 246 and a public mobile network code are grouped per network code;
  cells closer than ``SITE_CLUSTER_M`` (single-linkage) form one site of that operator.
* Operator from the MNC: 01 Telia, 02 Bite, 03 Tele2 (ITU E.212 list, see ``MNC_OPERATORS``).
* Coverage radius = median OpenCelliD ``range`` of the site's cells, clipped to [COV_MIN_M, COV_MAX_M].
  OpenCelliD ``range`` is an estimate from the spread of measurements, not a planned cell radius.
* An OSM mast within ``MERGE_M`` of a cell site -> the site is placed on the OSM mast, ``source: merged``.
  Unmatched OSM masts are kept as ``operator: unknown``, ``source: osm``. Broadcast / TV / radio, lighting,
  observation and similar towers, and towers of foreign (Belarusian) operators, are dropped.

Contract C03: ``load_masts()`` -> GeoDataFrame[mast_id, operator, coverage_m, n_cells, source, geometry]
in EPSG:3346 (no ``battery_h``), ``coverage_matrix(villages, masts)`` -> bool (n_villages, n_masts).

CLI: ``python -m blackout.masts [--cells PATH] [--osm PATH]`` prints counts and writes
``data/processed/masts_sites.geojson`` (EPSG:4326).
"""
from __future__ import annotations

import argparse
import gzip
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import geopandas as gpd
from shapely.geometry import Point

import config
from blackout.sources import note

# ----------------------------------------------------------------------------- constants (WP03)
CELLS_PATH = config.RAW / "cells" / "246.csv.gz"
OSM_MASTS_PATH = config.RAW / "osm" / "masts.gpkg"
OUT_PATH = config.PROCESSED / "masts_sites.geojson"

MCC_LT = 246
# MCC 246 network codes. Source: ITU-T E.212 list as compiled in
# https://en.wikipedia.org/wiki/Mobile_Network_Codes_in_ITU_region_2xx_(Europe)#Lithuania_%E2%80%93_LT
# (246 01 Telia Lietuva, 246 02 UAB Bite Lietuva, 246 03 UAB Tele2 / Tele2 Lietuva).
MNC_OPERATORS = {1: "Telia", 2: "Bitė", 3: "Tele2"}

OCID_COLUMNS = ["radio", "mcc", "net", "area", "cell", "unit", "lon", "lat", "range", "samples",
                "changeable", "created", "updated", "averageSignal"]

SITE_CLUSTER_M = 250.0     # cells of one operator closer than this are one site
MERGE_M = 300.0            # OSM mast within this distance of a cell site = same structure
COV_MIN_M, COV_MAX_M = 1500.0, 10000.0
DEFAULT_COVERAGE_M = float(getattr(config, "DEFAULT_COVERAGE_M", 5000))

# OSM: tower types that are not mobile base stations
NON_MOBILE_TOWER_TYPES = {"broadcast", "observation", "lighting", "bell_tower", "watchtower", "defensive",
                          "cooling", "minaret", "clock", "siren", "monitoring", "radar", "climbing",
                          "transmission", "power", "bridge", "suspension", "aircraft_control"}
BROADCAST_OPERATORS = ("telecentras", "lrtc", "lrt")          # Lithuanian broadcast-tower operator
FOREIGN_OPERATORS = ("mts", "velcom", "a1", "life", "beltelecom")   # Belarus networks across the border
OPERATOR_ALIASES = {"telia": "Telia", "omnitel": "Telia", "bite": "Bitė", "bitė": "Bitė", "tele2": "Tele2"}

OUT_COLS = ["mast_id", "operator", "coverage_m", "n_cells", "source", "geometry"]


# ----------------------------------------------------------------------------- OpenCelliD
def read_cells(path: Path | str | None = None, bbox=None) -> pd.DataFrame | None:
    """Read an OpenCelliD export (with or without header). Returns the MCC 246 rows inside bbox, or None."""
    path = Path(path) if path else CELLS_PATH
    if not path.exists():
        return None
    try:
        opener = gzip.open if path.suffix == ".gz" else open
        with opener(path, "rt", encoding="utf-8", errors="replace") as fh:
            first = fh.readline()
        has_header = first.strip().lower().startswith("radio")
        df = pd.read_csv(path, header=0 if has_header else None,
                         names=None if has_header else OCID_COLUMNS, low_memory=False)
    except Exception as e:  # corrupt / HTML error page saved as .gz
        print(f"  could not read {path}: {e}")
        return None
    df.columns = [str(c).strip().lower() for c in df.columns]
    if not {"mcc", "net", "lon", "lat"} <= set(df.columns):
        print(f"  {path}: unexpected columns {list(df.columns)[:8]}")
        return None
    for c in ("mcc", "net", "lon", "lat", "range"):
        if c in df:
            df[c] = pd.to_numeric(df[c], errors="coerce")
    w, s, e, n = bbox or config.BBOX
    df = df[(df.mcc == MCC_LT) & df.lon.between(w, e) & df.lat.between(s, n)]
    return df.reset_index(drop=True)


def _single_linkage(xy: np.ndarray, d: float) -> np.ndarray:
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    from scipy.spatial import cKDTree
    n = len(xy)
    pairs = cKDTree(xy).query_pairs(d, output_type="ndarray") if n > 1 else np.empty((0, 2), int)
    if not len(pairs):
        return np.arange(n)
    adj = coo_matrix((np.ones(len(pairs)), (pairs[:, 0], pairs[:, 1])), shape=(n, n))
    return connected_components(adj, directed=False)[1]


def coverage_from_range(ranges) -> float:
    r = pd.to_numeric(pd.Series(ranges), errors="coerce")
    r = r[r > 0]
    med = float(r.median()) if len(r) else DEFAULT_COVERAGE_M
    return float(np.clip(med, COV_MIN_M, COV_MAX_M))


def cell_sites(cells: pd.DataFrame) -> gpd.GeoDataFrame:
    """Cluster cells per operator into sites. Cells of non-public MNCs are dropped."""
    cells = cells[cells.net.isin(list(MNC_OPERATORS))]
    g = gpd.GeoDataFrame(cells, geometry=gpd.points_from_xy(cells.lon, cells.lat),
                         crs="EPSG:4326").to_crs(config.METRIC_CRS)
    rows = []
    for net, grp in g.groupby("net"):
        lab = _single_linkage(np.c_[grp.geometry.x, grp.geometry.y], SITE_CLUSTER_M)
        for _, site in grp.groupby(lab):
            radios = sorted({str(r) for r in site["radio"].dropna()}) if "radio" in site else []
            rows.append({"operator": MNC_OPERATORS[int(net)],
                         "coverage_m": coverage_from_range(site.get("range", [])),
                         "n_cells": int(len(site)), "radios": ",".join(radios),
                         "geometry": Point(site.geometry.x.mean(), site.geometry.y.mean())})
    return gpd.GeoDataFrame(rows, columns=["operator", "coverage_m", "n_cells", "radios", "geometry"],
                            geometry="geometry", crs=config.METRIC_CRS)


# ----------------------------------------------------------------------------- OSM
def _col(g: pd.DataFrame, name: str) -> pd.Series:
    if name in g:
        return g[name].astype("string").fillna("").str.strip().str.lower()
    return pd.Series("", index=g.index, dtype="string")


def osm_masts(path: Path | str | None = None) -> tuple[gpd.GeoDataFrame | None, dict]:
    """Mobile-network candidate towers from OSM, with non-mobile and foreign towers removed."""
    path = Path(path) if path else OSM_MASTS_PATH
    if not path.exists():
        return None, {}
    g = gpd.read_file(path)
    if not len(g):
        return None, {}
    g = g.to_crs(config.METRIC_CRS)
    mm, tt = _col(g, "man_made"), _col(g, "tower:type")
    mob = _col(g, "communication:mobile_phone")
    tv, radio = _col(g, "communication:television"), _col(g, "communication:radio")
    op = _col(g, "operator")
    is_mobile = mob.eq("yes")
    cand = mm.isin(["mast", "communications_tower"]) | tt.eq("communication") | is_mobile
    non_mobile_type = tt.isin(NON_MOBILE_TOWER_TYPES)
    broadcast = (tv.eq("yes") | radio.eq("yes") | op.str.contains("|".join(BROADCAST_OPERATORS))) \
        & ~is_mobile
    op_tokens = op.str.split(r"[;,/ ]+")
    foreign = op_tokens.apply(lambda t: bool(t) and any(x.startswith(FOREIGN_OPERATORS) for x in t)) \
        & ~op.str.contains("telia|bite|bitė|tele2")
    keep = cand & ~(non_mobile_type & ~is_mobile) & ~broadcast & ~foreign
    stats = {"osm_total": int(len(g)), "osm_candidates": int(cand.sum()),
             "dropped_non_mobile_type": int((cand & non_mobile_type & ~is_mobile).sum()),
             "dropped_broadcast": int((cand & broadcast).sum()),
             "dropped_foreign": int((cand & foreign).sum()), "osm_kept": int(keep.sum())}
    k = g[keep].copy()
    k["geometry"] = k.geometry.centroid
    opk = op[keep]
    k["operator"] = [next((v for a, v in OPERATOR_ALIASES.items() if a in o), "unknown") for o in opk]
    return gpd.GeoDataFrame(k[["operator", "geometry"]], geometry="geometry",
                            crs=config.METRIC_CRS).reset_index(drop=True), stats


# ----------------------------------------------------------------------------- merge
def merge_sites(sites: gpd.GeoDataFrame | None, osm: gpd.GeoDataFrame | None) -> gpd.GeoDataFrame:
    parts = []
    used = np.zeros(len(osm) if osm is not None else 0, bool)
    if sites is not None and len(sites):
        s = sites.copy()
        s["source"] = "opencellid"
        if osm is not None and len(osm):
            from scipy.spatial import cKDTree
            oxy = np.c_[osm.geometry.x, osm.geometry.y]
            d, j = cKDTree(oxy).query(np.c_[s.geometry.x, s.geometry.y])
            hit = d <= MERGE_M
            s.loc[hit, "source"] = "merged"
            s.loc[hit, "geometry"] = [Point(*oxy[i]) for i in j[hit]]
            used[np.unique(j[hit])] = True
        parts.append(s)
    if osm is not None and len(osm):
        o = osm[~used].copy()
        o["coverage_m"], o["n_cells"], o["source"] = DEFAULT_COVERAGE_M, 0, "osm"
        parts.append(o)
    if not parts:
        return gpd.GeoDataFrame(columns=OUT_COLS, geometry="geometry", crs=config.METRIC_CRS)
    m = gpd.GeoDataFrame(pd.concat(parts, ignore_index=True), geometry="geometry", crs=config.METRIC_CRS)
    m["mast_id"] = [f"M{i:03d}" for i in range(len(m))]
    m["coverage_m"] = m["coverage_m"].astype(float)
    m["n_cells"] = m["n_cells"].astype(int)
    return m[OUT_COLS]


def load_masts(cells_path=None, osm_path=None, register: bool = True) -> gpd.GeoDataFrame | None:
    """C03. Cell sites (OpenCelliD) merged with OSM towers; OSM-only fallback; None if neither exists."""
    cells = read_cells(cells_path)
    sites = cell_sites(cells) if cells is not None and len(cells) else None
    osm, st = osm_masts(osm_path)
    m = merge_sites(sites, osm)
    if not len(m):
        return None
    if register:
        ops = m["operator"].value_counts().to_dict()
        src = m["source"].value_counts().to_dict()
        counts = ", ".join(f"{k} {v}" for k, v in ops.items())
        filt = (f"OSM: kept {st.get('osm_kept', 0)} of {st.get('osm_candidates', 0)} candidates "
                f"(dropped {st.get('dropped_non_mobile_type', 0)} non-mobile type, "
                f"{st.get('dropped_broadcast', 0)} broadcast, {st.get('dropped_foreign', 0)} foreign)")
        if sites is not None:
            note("masts", "PARTIAL",
                 "OpenCelliD (CC BY-SA 4.0) cells clustered per operator + OpenStreetMap towers (ODbL)",
                 f"{len(m)} sites: {counts}; by source {src}; coverage = median cell range clipped "
                 f"{COV_MIN_M:.0f}-{COV_MAX_M:.0f} m; {filt}")
        else:
            note("masts", "PARTIAL", "OpenStreetMap mobile towers (ODbL); OpenCelliD file missing",
                 f"{len(m)} masts, operator mostly unknown ({counts}); fixed {DEFAULT_COVERAGE_M:.0f} m "
                 f"radius; {filt}; add data/raw/cells/246.csv.gz for operators")
    return m


def coverage_matrix(villages: gpd.GeoDataFrame, masts: gpd.GeoDataFrame) -> np.ndarray | None:
    """Radius-limited terrain line of sight, with per-path radius fallback for missing DEM data.

    This is an inferred geometric screening model, not a validated radio coverage map.
    """
    if villages is None or masts is None or not len(villages) or not len(masts):
        return None
    vxy = np.c_[villages.geometry.x, villages.geometry.y]
    mxy = np.c_[masts.geometry.x, masts.geometry.y]
    d = np.hypot(vxy[:, None, 0] - mxy[None, :, 0], vxy[:, None, 1] - mxy[None, :, 1])
    covered = d <= masts["coverage_m"].to_numpy(float)[None, :]
    dem_path = config.RAW / "dem" / "copernicus_dem_area.tif"
    if not dem_path.exists():
        note("coverage", "INFERRED", "mast radius rule", "DEM missing; terrain not considered")
        return covered
    try:
        import rasterio
        from rasterio.warp import transform as transform_coords
        checked = fallback = 0
        with rasterio.open(dem_path) as dem:
            if dem.crs is None:
                raise ValueError("DEM has no CRS")
            for vi, mi in zip(*np.where(covered)):
                length = d[vi, mi]
                n = max(2, int(np.ceil(length / 100.0)) + 1)
                fractions = np.linspace(0, 1, n)
                x = mxy[mi, 0] + (vxy[vi, 0] - mxy[mi, 0]) * fractions
                y = mxy[mi, 1] + (vxy[vi, 1] - mxy[mi, 1]) * fractions
                xs, ys = transform_coords(config.METRIC_CRS, dem.crs, x.tolist(), y.tolist())
                samples = list(dem.sample(zip(xs, ys), indexes=1, masked=True))
                heights = np.ma.asarray(samples).reshape(-1)
                if np.ma.getmaskarray(heights).any() or not np.isfinite(heights.data).all():
                    fallback += 1
                    continue
                raw_height = masts.iloc[mi].get("height_m", masts.iloc[mi].get("height", 40.0))
                try:
                    mast_height = float(raw_height)
                except (TypeError, ValueError):
                    mast_height = 40.0
                if not np.isfinite(mast_height) or mast_height <= 0:
                    mast_height = 40.0
                sightline = (heights.data[0] + mast_height) * (1 - fractions) + (heights.data[-1] + 1.5) * fractions
                covered[vi, mi] = bool(np.all(heights.data[1:-1] <= sightline[1:-1]))
                checked += 1
        note("coverage", "INFERRED", "Copernicus DEM line of sight with radius fallback",
             f"{checked} paths tested, {fallback} paths use radius fallback; 100 m sampling, "
             "40 m default mast height and 1.5 m receiver; no propagation or clutter model")
    except (OSError, ValueError, rasterio.errors.RasterioError) as exc:
        covered = d <= masts["coverage_m"].to_numpy(float)[None, :]
        note("coverage", "INFERRED", "mast radius rule", f"DEM unavailable ({type(exc).__name__}); terrain not considered")
    return covered


# ----------------------------------------------------------------------------- CLI
def main(argv=None):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--cells", default=None, help=f"OpenCelliD file (default {CELLS_PATH})")
    ap.add_argument("--osm", default=None, help=f"OSM masts gpkg (default {OSM_MASTS_PATH})")
    ap.add_argument("--out", default=str(OUT_PATH))
    a = ap.parse_args(argv)
    m = load_masts(a.cells, a.osm)
    if m is None:
        print("no masts: neither OpenCelliD nor OSM masts file found")
        return 1
    print(f"{len(m)} masts")
    print(m.groupby(["operator", "source"]).agg(n=("mast_id", "size"), cells=("n_cells", "sum"),
                                                 cov_med_m=("coverage_m", "median")).to_string())
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    m.to_crs("EPSG:4326").to_file(out, driver="GeoJSON")
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
