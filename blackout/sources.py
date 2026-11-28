"""Load every input layer with graceful fallbacks, and record provenance.

Each loader returns data in config.METRIC_CRS and registers how real it is:
  REAL       - measured / official data used as-is
  PARTIAL    - real data with known gaps or approximations
  INFERRED   - derived by our model from real data
  SIMULATED  - placeholder, must be labelled as such in the demo
"""
from __future__ import annotations

import gzip
import io
import math
from pathlib import Path

import numpy as np
import pandas as pd
import geopandas as gpd
from shapely.geometry import Point, box
from shapely.ops import substring
from scipy.spatial import cKDTree

import config

PROVENANCE: dict[str, dict] = {}


def note(layer: str, status: str, source: str, detail: str = ""):
    PROVENANCE[layer] = {"status": status, "source": source, "detail": detail}
    print(f"  [{status:9}] {layer}: {source}" + (f" - {detail}" if detail else ""))


def rng(offset: int = 0) -> np.random.Generator:
    return np.random.default_rng(config.SEED + offset)


def study_area() -> gpd.GeoSeries:
    return gpd.GeoSeries([box(*config.BBOX)], crs="EPSG:4326").to_crs(config.METRIC_CRS)


def _osm(name: str) -> gpd.GeoDataFrame | None:
    p = config.RAW / "osm" / f"{name}.gpkg"
    if not p.exists():
        return None
    g = gpd.read_file(p)
    return g.to_crs(config.METRIC_CRS) if len(g) else None


# ----------------------------------------------------------------------------- rasters
def sample_rasters(paths: list[Path], pts: gpd.GeoSeries, nodata_vals=(None,)) -> np.ndarray:
    """Sample the first band of one or more (tiled) rasters at points. NaN where no data."""
    import rasterio
    out = np.full(len(pts), np.nan)
    for p in paths:
        with rasterio.open(p) as src:
            local = pts.to_crs(src.crs)
            xs, ys = local.x.values, local.y.values
            l, b, r, t = src.bounds
            inside = (xs >= l) & (xs <= r) & (ys >= b) & (ys <= t) & np.isnan(out)
            if not inside.any():
                continue
            vals = np.array([v[0] for v in src.sample(zip(xs[inside], ys[inside]))], dtype=float)
            nd = src.nodata
            if nd is not None:
                vals[vals == nd] = np.nan
            out[np.where(inside)[0]] = vals
    return out


# ----------------------------------------------------------------------------- power lines
def _voltage_class(row) -> str:
    power = str(row.get("power"))
    # Underground or submarine cable: trees cannot fall on it (PLAN_V2 B2)
    if power == "cable" or str(row.get("location")) in ("underground", "underwater"):
        return "UG"
    if power == "minor_line":
        return "LV/MV"
    v = str(row.get("voltage") or "")
    nums = [int(x) for x in v.replace(",", ";").split(";") if x.strip().isdigit()]
    if not nums:
        return "MV?"
    m = max(nums)
    if m >= 300_000:
        return "EHV"
    if m >= 100_000:
        return "HV"
    if m < 1_000:  # 0.4 kV / 230 V service lines tagged in volts
        return "LV/MV"
    return "MV"


def _infer_untagged(lines: gpd.GeoDataFrame, max_d: float = 30.0) -> gpd.GeoDataFrame:
    """Lines with no voltage tag take the class of a tagged overhead line running within max_d m
    (OSM often maps a second circuit without tags); the rest are assumed 10 kV distribution."""
    lines = lines.copy()
    lines["class_inferred"] = (lines["vclass"] == "MV?").values
    unk = lines[lines["class_inferred"]]
    known = lines[~lines["vclass"].isin(["MV?", "UG"])]
    if len(unk) and len(known):
        mids = gpd.GeoDataFrame(geometry=unk.geometry.interpolate(0.5, normalized=True), crs=lines.crs)
        hit = gpd.sjoin_nearest(mids, known[["vclass", "geometry"]], max_distance=max_d, how="left")
        hit = hit[~hit.index.duplicated()]
        lines.loc[unk.index, "vclass"] = hit["vclass"].fillna("MV").values
    else:
        lines.loc[unk.index, "vclass"] = "MV"
    return lines


def _with_eso(lines: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """ESO's 10 kV network (WP04 grid.eso_lines, data/raw/grid/) replaces OSM medium voltage; OSM keeps
    HV/EHV, 0.4 kV minor lines and underground cables. Without ESO files the OSM lines are returned."""
    try:
        from blackout import grid
        eso = grid.eso_lines() if hasattr(grid, "eso_lines") else None
    except ImportError:
        eso = None
    if eso is None or not len(eso):
        return lines
    keep = lines[lines["vclass"].isin(["HV", "EHV", "LV/MV", "UG"])] if "vclass" in lines else lines.iloc[:0]
    eso = eso.assign(vclass=eso.get("vclass", "MV"), class_inferred=False, power="line", voltage="10000")
    out = gpd.GeoDataFrame(pd.concat([keep, eso], ignore_index=True), geometry="geometry", crs=config.METRIC_CRS)
    note("power_lines", "REAL", "ESO 10 kV network with feeder IDs (public ArcGIS, permission granted) + "
         "OpenStreetMap 110-330 kV, 0.4 kV and cables",
         f"{eso.length.sum() / 1000:.0f} km ESO 10 kV on {eso['feeder_id'].nunique()} feeders "
         f"({eso['age_old'].mean():.0%} older than 20 years, {eso['eso_flag'].mean():.0%} on ESO's lines-through-"
         f"forest list); OSM: {keep.length.sum() / 1000:.0f} km other voltages (PARTIAL)")
    return out


def power_segments() -> gpd.GeoDataFrame:
    g = _osm("power")
    lines = None
    if g is not None:
        lines = g[g.geom_type.isin(["LineString", "MultiLineString"])].explode(index_parts=False)
        lines = lines[lines["power"].isin(["line", "minor_line", "cable"])] if "power" in lines else lines
    if lines is not None and len(lines) and lines.length.sum() > 50_000:
        lines = lines.reset_index(drop=True)
        lines["vclass"] = lines.apply(_voltage_class, axis=1)
        lines = _infer_untagged(lines)
        ug_km = lines.length[lines["vclass"] == "UG"].sum() / 1000
        inf_km = lines.length[lines["class_inferred"]].sum() / 1000
        note("power_lines", "PARTIAL", "OpenStreetMap power=line/minor_line/cable",
             f"{lines.length.sum() / 1000:.0f} km mapped ({ug_km:.0f} km underground cable at low risk; "
             f"{inf_km:.0f} km with no voltage tag, class inferred); rural low-voltage lines may be missing")
    else:
        # Proxy: rural medium-voltage lines mostly follow local roads.
        roads = load_roads_gdf()
        lines = roads[roads["highway"].astype(str).str.contains(
            "tertiary|unclassified|secondary")].copy()
        if {"u", "v", "key"}.issubset(lines.columns):
            undirected = lines.apply(lambda row: (frozenset((row.u, row.v)), row.key), axis=1)
            lines = lines.loc[~undirected.duplicated()].copy()
        lines["vclass"] = "proxy"
        lines["class_inferred"] = True
        lines = lines[["vclass", "class_inferred", "geometry"]]
        note("power_lines", "INFERRED", "road network used as proxy for MV feeders",
             "OSM power lines missing in this area")
    lines = _with_eso(lines)
    for c, default in (("power", None), ("voltage", None), ("feeder_id", None), ("age_old", False),
                       ("eso_flag", False)):
        if c not in lines:
            lines[c] = default
    keep = ["vclass", "class_inferred", "power", "voltage", "feeder_id", "age_old", "eso_flag"]
    segs = []
    for geom, *vals in zip(lines.geometry, *(lines[c] for c in keep)):
        L = geom.length
        n = max(1, math.ceil(L / config.SEGMENT_M))
        for i in range(n):
            segs.append((substring(geom, i * L / n, (i + 1) * L / n), *vals, i == 0, i == n - 1))
    seg = gpd.GeoDataFrame({c: [s[k + 1] for s in segs] for k, c in enumerate(keep)},
                           geometry=[s[0] for s in segs], crs=config.METRIC_CRS)
    seg["source_start"] = [s[-2] for s in segs]  # first / last piece of its source line (grid topology)
    seg["source_end"] = [s[-1] for s in segs]
    seg["class_inferred"] = seg["class_inferred"].astype(bool)
    seg["voltage"] = seg["voltage"].fillna("").astype(str)
    seg["age_old"] = seg["age_old"].fillna(False).astype(bool)
    seg["eso_flag"] = seg["eso_flag"].fillna(False).astype(bool)
    seg = seg[seg.length > 1].reset_index(drop=True)
    seg["seg_id"] = np.arange(len(seg))
    return seg


def _sample_points_along(seg: gpd.GeoDataFrame, step: float = 100.0):
    """Points every `step` m along each segment; returns (points GeoSeries, owner index)."""
    pts, owner = [], []
    for i, geom in enumerate(seg.geometry):
        n = max(2, int(geom.length // step) + 1)
        for d in np.linspace(0, geom.length, n):
            pts.append(geom.interpolate(d))
            owner.append(i)
    return gpd.GeoSeries(pts, crs=seg.crs), np.array(owner)


def forest_exposure(seg: gpd.GeoDataFrame) -> np.ndarray:
    """Fraction (0..1) of each segment's corridor that is forest."""
    pts, owner = _sample_points_along(seg)
    tifs = sorted((config.RAW / "clms").glob("*.tif")) if (config.RAW / "clms").exists() else []
    if tifs:
        tcd = sample_rasters(tifs, pts)
        tcd[(tcd < 0) | (tcd > 100)] = np.nan
        val = np.nan_to_num(tcd, nan=0.0) / 100.0
        note("forest", "REAL", "Copernicus CLMS Tree Cover Density", f"{len(tifs)} raster(s)")
    else:
        forest = _osm("forest")
        if forest is None:
            note("forest", "SIMULATED", "no forest layer", "uniform 0.5")
            return np.full(len(seg), 0.5)
        forest = forest[forest.geom_type.isin(["Polygon", "MultiPolygon"])]
        forest = gpd.GeoDataFrame(geometry=forest.buffer(config.FOREST_BUFFER_M), crs=seg.crs)
        hit = gpd.sjoin(gpd.GeoDataFrame(geometry=pts), forest, predicate="within", how="left")
        inside = ~hit.index_right.isna()
        val = inside.groupby(level=0).any().reindex(range(len(pts)), fill_value=False).values
        val = val.astype(float)
        note("forest", "PARTIAL", "OpenStreetMap landuse=forest / natural=wood",
             "replace with Copernicus Tree Cover Density in data/raw/clms/")
    return pd.Series(val).groupby(owner).mean().reindex(range(len(seg)), fill_value=0).values


def wind(seg: gpd.GeoDataFrame) -> tuple[np.ndarray, np.ndarray]:
    """Peak gust (m/s) and hour of peak (relative to STORM_START) per segment."""
    mid = seg.geometry.interpolate(0.5, normalized=True).to_crs("EPSG:4326")
    f = config.RAW / "era5" / "era5_wind.nc"
    if f.exists():
        import xarray as xr
        ds = xr.open_dataset(f)
        var = "fg10" if "fg10" in ds else [v for v in ds.data_vars if "fg" in v or "gust" in v][0]
        tdim = "valid_time" if "valid_time" in ds.dims else "time"
        da = ds[var]
        sel = da.sel(latitude=xr.DataArray(mid.y.values, dims="p"),
                     longitude=xr.DataArray(mid.x.values, dims="p"), method="nearest")
        gust = sel.max(tdim).values.astype(float)
        tmax = pd.to_datetime(sel.idxmax(tdim).values)
        start = pd.Timestamp(config.STORM_START_UTC)
        hours = ((tmax - start).total_seconds() / 3600).values.astype(float)
        hours = np.clip(hours, 0, config.HORIZON_H)
        note("wind", "REAL", "Copernicus ERA5 10 m wind gust", f"max {np.nanmax(gust):.1f} m/s")
        return gust, hours
    st = _station_gusts(mid)
    if st is not None:
        return st
    # Fallback: uniform gust, storm front moving west -> east over ~3 h
    w, _, e, _ = config.BBOX
    hours = (mid.x.values - w) / (e - w) * 3.0
    note("wind", "SIMULATED", f"uniform {config.FALLBACK_GUST_MS} m/s gust, W->E front",
         "download ERA5 to make this real")
    return np.full(len(seg), config.FALLBACK_GUST_MS), hours


def _station_gusts(mid: gpd.GeoSeries, min_stations: int = 3):
    """Peak gust and its hour per segment from LHMT station observations (data/raw/era5/lhmt_obs.json),
    inverse-distance weighted (power 2). Real measurements, but only a few point stations: PARTIAL.
    Returns None when fewer than `min_stations` stations reported gusts."""
    from blackout import environment
    df = environment.lhmt_observations()
    if df is None or "gust_ms" not in df:
        return None
    df = df.dropna(subset=["gust_ms"])
    if df["station"].nunique() < min_stations:
        return None
    peak = df.loc[df.groupby("station")["gust_ms"].idxmax()]
    start = pd.Timestamp(config.STORM_START_UTC)
    peak_h = ((pd.to_datetime(peak["t_utc"]) - start).dt.total_seconds() / 3600).clip(0, config.HORIZON_H)
    sxy = gpd.GeoSeries(gpd.points_from_xy(peak["lon"], peak["lat"]), crs="EPSG:4326").to_crs(config.METRIC_CRS)
    pxy = mid.to_crs(config.METRIC_CRS)
    d = np.hypot(pxy.x.values[:, None] - sxy.x.values[None, :], pxy.y.values[:, None] - sxy.y.values[None, :])
    wgt = 1.0 / np.maximum(d, 1000.0) ** 2
    wgt /= wgt.sum(1, keepdims=True)
    gust = wgt @ peak["gust_ms"].values
    hours = wgt @ peak_h.values
    names = ", ".join(f"{n.replace(' AMS', '')} {g:.1f}" for n, g in zip(peak["name"], peak["gust_ms"]))
    note("wind", "PARTIAL", "LHMT station gusts (api.meteo.lt, CC BY-SA 4.0), inverse-distance weighted",
         f"peak gust per station (m/s): {names}; segment range {gust.min():.1f}-{gust.max():.1f} m/s; "
         "point stations, not a gridded field - replace with ERA5")
    return gust, hours


def soil_wetness(seg: gpd.GeoDataFrame) -> np.ndarray:
    """Soil wetness anomaly in -1..1 (wet soil -> more uprooting)."""
    f = config.RAW / "era5" / "era5land_soil.nc"
    if not f.exists():
        note("soil", "SIMULATED", "not used", "download ERA5-Land soil moisture to include")
        return np.zeros(len(seg))
    import xarray as xr
    ds = xr.open_dataset(f)
    var = "swvl1" if "swvl1" in ds else list(ds.data_vars)[0]
    mid = seg.geometry.interpolate(0.5, normalized=True).to_crs("EPSG:4326")
    tdim = "valid_time" if "valid_time" in ds.dims else "time"
    v = ds[var].mean(tdim).sel(latitude=xr.DataArray(mid.y.values, dims="p"),
                               longitude=xr.DataArray(mid.x.values, dims="p"),
                               method="nearest").values.astype(float)
    v = np.nan_to_num(v, nan=np.nanmean(v))
    z = (v - v.mean()) / (v.std() + 1e-9)
    note("soil", "REAL", "Copernicus ERA5-Land soil moisture layer 1")
    return np.clip(z / 2, -1, 1)


def elevation_z(seg: gpd.GeoDataFrame) -> np.ndarray:
    tifs = sorted((config.RAW / "dem").glob("*.tif")) if (config.RAW / "dem").exists() else []
    if not tifs:
        note("dem", "SIMULATED", "not used", "run download/get_dem.py")
        return np.zeros(len(seg))
    mid = seg.geometry.interpolate(0.5, normalized=True)
    el = sample_rasters(tifs, mid)
    el = np.nan_to_num(el, nan=np.nanmedian(el))
    note("dem", "REAL", "Copernicus DEM GLO-30", f"{len(tifs)} tile(s)")
    return np.clip((el - np.median(el)) / (el.std() + 1e-9), -2, 2)


# ----------------------------------------------------------------------------- masts
def masts() -> gpd.GeoDataFrame:
    # WP03 (blackout/masts.py): OpenCelliD sites per operator merged with OSM masts, non-mobile towers
    # (lighting, broadcast, TV/radio) removed. Registers its own provenance note.
    from blackout import masts as wp03
    m = wp03.load_masts()
    if m is not None and len(m) >= 5:
        return _finish_masts(m)
    f = config.RAW / "cells" / "246.csv.gz"
    if f.exists():
        m = _masts_from_opencellid(f)
        if len(m) >= 5:
            return m
    osm = _osm("masts")
    if osm is not None:
        mm = osm.get("man_made", pd.Series("", index=osm.index)).astype(str)
        tt = osm.get("tower:type", pd.Series("", index=osm.index)).astype(str)
        mob = osm.get("communication:mobile_phone", pd.Series("", index=osm.index)).astype(str)
        osm = osm[mm.isin(["mast", "communications_tower"]) | tt.eq("communication") | mob.eq("yes")]
    if osm is not None and len(osm) >= 5:
        pts = osm.geometry.centroid.values
        m = gpd.GeoDataFrame({"operator": ["unknown"] * len(pts),
                              "coverage_m": [float(config.DEFAULT_COVERAGE_M)] * len(pts),
                              "n_cells": [0] * len(pts)}, geometry=pts, crs=config.METRIC_CRS)
        note("masts", "PARTIAL", "OpenStreetMap man_made=mast/tower",
             "operator unknown; add OpenCelliD (data/raw/cells/246.csv.gz)")
        return _finish_masts(m)
    return _synthetic_masts()


def _masts_from_opencellid(f: Path) -> gpd.GeoDataFrame:
    from scipy.sparse.csgraph import connected_components
    from scipy.spatial import cKDTree
    from scipy.sparse import coo_matrix
    names = ["radio", "mcc", "net", "area", "cell", "unit", "lon", "lat", "range", "samples",
             "changeable", "created", "updated", "averageSignal"]
    with gzip.open(f, "rt") as fh:
        first = fh.readline()
    header = 0 if first.lower().startswith("radio") else None
    df = pd.read_csv(f, compression="gzip", header=header,
                     names=None if header == 0 else names, low_memory=False)
    df.columns = [c.strip().lower() for c in df.columns]
    w, s, e, n = config.BBOX
    df = df[(df.lon.between(w, e)) & (df.lat.between(s, n)) & (df.mcc == 246)]
    g = gpd.GeoDataFrame(df, geometry=gpd.points_from_xy(df.lon, df.lat), crs="EPSG:4326")
    g = g.to_crs(config.METRIC_CRS)
    rows = []
    for net, grp in g.groupby("net"):
        xy = np.c_[grp.geometry.x, grp.geometry.y]
        pairs = cKDTree(xy).query_pairs(250, output_type="ndarray")
        nn = len(xy)
        if len(pairs):
            adj = coo_matrix((np.ones(len(pairs)), (pairs[:, 0], pairs[:, 1])), shape=(nn, nn))
            _, lab = connected_components(adj, directed=False)
        else:
            lab = np.arange(nn)
        grp = grp.assign(site=lab)
        for _, site in grp.groupby("site"):
            rng_m = pd.to_numeric(site["range"], errors="coerce").median()
            cov = float(np.clip(rng_m if rng_m and rng_m > 0 else config.DEFAULT_COVERAGE_M,
                                1500, 10000))
            rows.append({"operator": config.OPERATORS.get(f"{int(net):02d}", f"net {int(net)}"),
                         "coverage_m": cov, "n_cells": len(site),
                         "geometry": Point(site.geometry.x.mean(), site.geometry.y.mean())})
    m = gpd.GeoDataFrame(rows, crs=config.METRIC_CRS)
    note("masts", "PARTIAL", "OpenCelliD crowdsourced cells (MCC 246) clustered into sites",
         f"{len(m)} approximate sites; exact positions belong to operators")
    return _finish_masts(m)


def _synthetic_masts() -> gpd.GeoDataFrame:
    area = study_area().iloc[0]
    minx, miny, maxx, maxy = area.bounds
    r = rng(1)
    rows = []
    for k, op in enumerate(config.OPERATORS.values()):
        sp = 7000.0
        for y in np.arange(miny + sp / 2 + k * 1500, maxy, sp * 0.87):
            off = (int((y - miny) / (sp * 0.87)) % 2) * sp / 2
            for x in np.arange(minx + off + k * 2000, maxx, sp):
                jx, jy = r.normal(0, 800, 2)
                rows.append({"operator": op, "coverage_m": float(r.uniform(4000, 7000)),
                             "n_cells": 0, "geometry": Point(x + jx, y + jy)})
    m = gpd.GeoDataFrame(rows, crs=config.METRIC_CRS)
    note("masts", "SIMULATED", "synthetic hexagonal mast layout, 3 operators",
         "replace with OpenCelliD or RRT data")
    return _finish_masts(m)


def _finish_masts(m: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    m = m.reset_index(drop=True)
    if "source" not in m:  # every loader path exports the same columns (WP03 sets its own)
        m["source"] = "osm" if (m["operator"] == "unknown").all() else "opencellid"
    if "n_cells" not in m:
        m["n_cells"] = 0
    m["mast_id"] = [f"M{i:03d}" for i in range(len(m))]
    m["battery_h"] = rng(2).uniform(*config.BATTERY_H, len(m)).round(1)
    note("battery", "SIMULATED", f"uniform {config.BATTERY_H[0]}-{config.BATTERY_H[1]} h per mast",
         "range from LRT reporting on the Aug 2026 storm; real values only from operators")
    return m


# ----------------------------------------------------------------------------- villages
def villages() -> gpd.GeoDataFrame:
    p = _osm("places")
    if p is None or not len(p):
        raise SystemExit("No places found - run download/get_osm.py first")
    p = p.copy()
    p["geometry"] = p.geometry.centroid
    p = p[p["place"].isin(list(config.PLACE_POP_DEFAULT))].reset_index(drop=True)
    area = _osm("area")
    if area is not None:
        p = p[p.within(area.union_all())].reset_index(drop=True)
        note("study_area", "REAL", f"OSM boundary: {config.AREA_OSM_QUERY}", f"{len(p)} settlements")
    p["name"] = p["name"].fillna("(unnamed)") if "name" in p else "(unnamed)"
    pop = pd.to_numeric(p.get("population"), errors="coerce") if "population" in p else None
    ghsl = sorted((config.RAW / "ghsl").glob("*.tif")) if (config.RAW / "ghsl").exists() else []
    if ghsl:
        est, info = _ghsl_population(ghsl, p.geometry, area.union_all() if area is not None else None)
        note("population", "REAL",
             f"Copernicus GHSL population grid (each cell to nearest village within {info['max_d']:.0f} m)",
             f"{info['assigned']:.0f} people assigned, {info['outside']:.0f} in cells farther than "
             f"{info['max_d']:.0f} m from any village not counted; OSM population tag only where GHSL gives 0")
    else:
        est = p["place"].map(config.PLACE_POP_DEFAULT).astype(float).values
        note("population", "PARTIAL", "OSM population tag, else typical size per place type",
             "add GHSL raster to data/raw/ghsl/")
    if pop is not None:
        if ghsl:
            # GHSL is the primary source (one consistent, recent grid, no double counting); OSM population
            # tags (older census, e.g. Varena town 9240) only fill villages that got no GHSL cells.
            est = np.where((est <= 0) & pop.notna(), pop, est)
        else:
            est = np.where(pop.notna(), pop, est)
    p["population"] = np.maximum(np.nan_to_num(est, nan=10), 1).round().astype(int)
    p["village_id"] = [f"V{i:03d}" for i in range(len(p))]
    return p[["village_id", "name", "place", "population", "geometry"]]


def _ghsl_population(paths, pts: gpd.GeoSeries, area=None, max_d=3000.0) -> tuple[np.ndarray, dict]:
    """Assign every GHSL cell to its single nearest village (no double counting between neighbours).

    Cells are only counted if their centre lies inside the study area (when known) and within max_d
    of a village point; the rest is reported as unassigned.
    """
    import rasterio
    from scipy.spatial import cKDTree
    out = np.zeros(len(pts))
    tree = cKDTree(np.c_[pts.x.values, pts.y.values])
    assigned = outside = 0.0
    for path in paths:
        with rasterio.open(path) as src:
            arr = src.read(1).astype(float)
            if src.nodata is not None:
                arr[arr == src.nodata] = 0
            arr[~np.isfinite(arr) | (arr < 0)] = 0
            rows, cols = np.nonzero(arr)
            if not len(rows):
                continue
            xs, ys = rasterio.transform.xy(src.transform, rows, cols)
            cells = gpd.GeoSeries(gpd.points_from_xy(xs, ys), crs=src.crs).to_crs(config.METRIC_CRS)
        vals = arr[rows, cols]
        if area is not None:
            keep = cells.within(area).values
            cells, vals = cells[keep], vals[keep]
        d, idx = tree.query(np.c_[cells.x.values, cells.y.values])
        ok = d <= max_d
        np.add.at(out, idx[ok], vals[ok])
        assigned += vals[ok].sum()
        outside += vals[~ok].sum()
    return out, {"assigned": assigned, "outside": outside, "max_d": max_d}


def facilities() -> gpd.GeoDataFrame | None:
    f = _osm("facilities")
    if f is None:
        return None
    f = f.copy()
    f["geometry"] = f.geometry.centroid
    f["name"] = f["name"].fillna(f["amenity"]) if "name" in f else f["amenity"]
    note("facilities", "REAL", "OpenStreetMap amenities (fire stations, care homes, halls...)")
    return f


def station_kind(name) -> str:
    """PGT = state fire and rescue service (PAGD), UK = municipal fire brigade."""
    n = " " + str(name or "").lower().replace(",", " ") + " "
    if "mokykl" in n or "postas" in n:
        return "other"
    if ("savivaldyb" in n or "ugniagesi" in n or "apsaugos tarnyba" in n or " uk " in n
            or "priešgaisrinė tarnyba" in n
            or " gaisrinė " in n or n.strip().endswith("gaisrinė")):
        return "UK"
    if any(k in n for k in (" pgt ", "pgv", "gelbėjimo", "gelbejimo", "komanda")):
        return "PGT"
    return "other"


def _unnamed(name) -> bool:
    return pd.isna(name) or str(name).strip().lower() in ("", "fire_station", "fire station")


def _read_metric(p: Path) -> gpd.GeoDataFrame | None:
    if not p.exists():
        return None
    g = gpd.read_file(p)
    return g.to_crs(config.METRIC_CRS) if len(g) else None


def depots(fac, villages_gdf, reach_m: float = 30_000) -> gpd.GeoDataFrame:
    """Crew depots: fire stations in the study area and within reach_m of its border.

    Prefers the national station list (data/raw/fire/fire_stations.gpkg from
    download/get_fire_stations.py), then OSM fire stations of the area, then town centres. Never
    exports the bare name "fire_station". Crews per station: config.CREWS_BY_KIND (assumption)."""
    area = _osm("area")
    zone = (area.union_all() if area is not None else study_area().iloc[0]).buffer(reach_m)
    st = _read_metric(config.RAW / "fire" / "fire_stations.gpkg")
    source = "national fire-station list (OSM amenity=fire_station + PAGD municipality units)"
    if st is not None:
        st = st[st.geometry.within(zone)].copy()
    if st is None or not len(st):
        st = fac[fac["amenity"] == "fire_station"].copy() if fac is not None and "amenity" in fac else None
        source = "OpenStreetMap fire stations of the study area"
        if st is not None and len(st):
            st["source"] = "osm"
            if "name" in st:  # facilities() fills a missing name with the amenity value
                st.loc[st["name"].astype(str) == "fire_station", "name"] = None
    if st is None or not len(st):
        d = villages_gdf[villages_gdf["place"] == "town"].assign(
            name=lambda d: d["name"] + " (depot)", kind="other", source="simulated", municipality="")
        d["crews"] = config.CREWS_PER_DEPOT
        note("depots", "SIMULATED", "town centres used as crew depots")
        return d[["name", "kind", "municipality", "source", "crews", "geometry"]]
    st = st.reset_index(drop=True)
    if len(villages_gdf):
        _, near = cKDTree(np.c_[villages_gdf.geometry.x, villages_gdf.geometry.y]).query(
            np.c_[st.geometry.x, st.geometry.y])
        near_name = villages_gdf["name"].values[near]
    else:
        near_name = ["?"] * len(st)
    names = st["name"] if "name" in st else pd.Series([None] * len(st))
    st["name"] = [f"Fire station (OSM, unnamed) – {v}" if _unnamed(n) else str(n)
                  for n, v in zip(names, near_name)]
    if "kind" not in st:
        st["kind"] = st["name"].map(station_kind)
    st["kind"] = st["kind"].fillna("other")
    for c, default in (("municipality", ""), ("source", "osm")):
        if c not in st:
            st[c] = default
    st["crews"] = st["kind"].map(config.CREWS_BY_KIND).fillna(config.CREWS_PER_DEPOT).astype(int)
    geocoded = int((st["source"] == "geocoded").sum())
    note("depots", "PARTIAL" if geocoded else "REAL", source,
         f"{len(st)} stations within {reach_m / 1000:.0f} km of the area ({(st.kind == 'PGT').sum()} state PGT, "
         f"{(st.kind == 'UK').sum()} municipal UK, {geocoded} geocoded); crews per station assumed "
         + ", ".join(f"{k} {v}" for k, v in config.CREWS_BY_KIND.items()))
    return st[["name", "kind", "municipality", "source", "crews", "geometry"]]


# ----------------------------------------------------------------------------- roads
def load_roads_graph():
    import osmnx as ox
    p = config.RAW / "osm" / "roads.graphml"
    if not p.exists():
        raise SystemExit("roads.graphml missing - run download/get_osm.py first")
    G = ox.load_graphml(p)
    G = ox.routing.add_edge_speeds(G)
    G = ox.routing.add_edge_travel_times(G)
    return ox.project_graph(G, to_crs=config.METRIC_CRS)


def load_roads_gdf() -> gpd.GeoDataFrame:
    import osmnx as ox
    G = load_roads_graph()
    return ox.graph_to_gdfs(G, nodes=False).reset_index()
