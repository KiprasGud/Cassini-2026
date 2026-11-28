"""Environment forcing for line-failure risk: Copernicus ERA5 storm gusts, ERA5-Land soil moisture,
storm onset time and (optional) Copernicus CLMS tree cover.  Contract C02 (docs/CONTRACTS.md).

Every public function returns None when its input file is missing, so the pipeline keeps its old
behaviour.  Inputs (all under data/raw/, produced by download/get_era5.py and get_landcover.py):

  era5/era5_wind.nc        ERA5 single levels, `fg10` (10 m gust since previous post-processing)
                           new-CDS layout: dims valid_time, latitude, longitude (+ number, expver).
                           A zip with several stepType files (what CDS returns when fg10 and u/v are
                           requested together) is also accepted.
  era5/era5land_soil.nc    ERA5-Land `swvl1` (volumetric soil water layer 1, m3/m3)
  era5/lhmt_obs.json       LHMT (meteo.lt) hourly station observations, public API, no account
  clms/tcd_area.tif        CLMS Tree Cover Density 0..100 (M2)

CLI:  python -m blackout.environment [--raw DIR] [--era5 DIR]   (prints a suggested config.STORM_START_UTC)
"""
from __future__ import annotations

import json
import sys
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd

import config
from blackout.sources import note

# ---- WP02 constants (WP00 may move these to config.py) ------------------------------------------
ERA5_DIR = getattr(config, "ERA5_DIR", config.RAW / "era5")  # forecast scenario: data/raw/forecast
CLMS_DIR = config.RAW / "clms"
WIND_FILE = "era5_wind.nc"
SOIL_FILE = "era5land_soil.nc"
LHMT_FILE = "lhmt_obs.json"
TCD_FILE = "tcd_area.tif"
GUST_VARS = ("fg10", "i10fg", "gust", "p10fg")  # fg10 = 10m_wind_gust_since_previous_post_processing
SOIL_VARS = ("swvl1",)
ONSET_THRESHOLDS_MS = (20.0, 15.0)  # first try 20 m/s (brief); fall back to 15 m/s and say so
TCD_FOREST_PCT = 30.0               # forest_raster: tree cover density >= 30 %


# ----------------------------------------------------------------------------- NetCDF loading
def _normalise(ds):
    """Bring old-CDS / other layouts to the new-CDS names: valid_time, latitude, longitude."""
    ren = {}
    if "valid_time" not in ds.dims and "time" in ds.dims:
        ren["time"] = "valid_time"
    if "lat" in ds.dims:
        ren["lat"] = "latitude"
    if "lon" in ds.dims:
        ren["lon"] = "longitude"
    ds = ds.rename(ren) if ren else ds
    for c in ("number", "expver"):
        if c in ds.coords and c not in ds.dims:
            ds = ds.drop_vars(c)
    # old-CDS 'expver' as a dimension (ERA5 + ERA5T): combine to one series
    if "expver" in ds.dims:
        ds = ds.max("expver", skipna=True)
    return ds


def open_era5(path: Path):
    """Open an ERA5 NetCDF (or a CDS zip of several NetCDFs) fully into memory; None if missing."""
    import xarray as xr
    path = Path(path)
    if not path.exists():
        return None
    if zipfile.is_zipfile(path):
        out = path.parent / (path.stem + "_unzipped")
        with zipfile.ZipFile(path) as z:
            members = [m for m in z.namelist() if m.endswith(".nc")]
            z.extractall(out, members)
        parts = []
        for m in members:
            with xr.open_dataset(out / m) as d:
                parts.append(_normalise(d.load()))
        return xr.merge(parts, compat="override", join="outer") if parts else None
    with xr.open_dataset(path) as d:
        return _normalise(d.load())


def _pick(ds, names):
    for n in names:
        if n in ds.data_vars:
            return ds[n]
    return None


def _wind_da():
    ds = open_era5(ERA5_DIR / WIND_FILE)
    if ds is None:
        return None
    da = _pick(ds, GUST_VARS)
    if da is None:
        cand = [v for v in ds.data_vars if "fg" in v or "gust" in v]
        da = ds[cand[0]] if cand else None
    return da


def _at_points(da, lon, lat):
    import xarray as xr
    return da.sel(latitude=xr.DataArray(np.asarray(lat), dims="p"),
                  longitude=xr.DataArray(np.asarray(lon), dims="p"), method="nearest")


def _midpoints_lonlat(seg):
    mid = seg.geometry.interpolate(0.5, normalized=True).to_crs("EPSG:4326")
    return mid.x.values, mid.y.values


# ----------------------------------------------------------------------------- onset
def first_exceedance(times, values, thresholds=ONSET_THRESHOLDS_MS):
    """(time, threshold) of the first value >= the first threshold that is ever reached.
    If none is reached: (time of the maximum, None)."""
    times = pd.to_datetime(pd.Index(times))
    v = np.asarray(values, dtype=float)
    for thr in thresholds:
        hit = np.where(v >= thr)[0]
        if len(hit):
            return times[hit[0]], thr
    return times[int(np.nanargmax(v))], None


def _district_max_series(da):
    w, s, e, n = config.BBOX
    lat = da["latitude"]
    lat_sl = slice(n, s) if float(lat[0]) > float(lat[-1]) else slice(s, n)
    sub = da.sel(latitude=lat_sl, longitude=slice(w, e))
    if sub.sizes.get("latitude", 0) == 0 or sub.sizes.get("longitude", 0) == 0:
        sub = da
    ser = sub.max(["latitude", "longitude"])
    return pd.to_datetime(ser["valid_time"].values), ser.values.astype(float)


def lhmt_observations(path: Path | None = None) -> pd.DataFrame | None:
    """Hourly LHMT station observations saved by `get_era5.py --lhmt` (format of api.meteo.lt)."""
    path = Path(path) if path else ERA5_DIR / LHMT_FILE
    if not path.exists():
        return None
    raw = json.loads(path.read_text(encoding="utf-8"))
    rows = []
    for st in raw:  # list of API responses: {"station":{code,name,coordinates}, "observations":[...]}
        s = st["station"]
        for o in st.get("observations", []):
            rows.append({"station": s["code"], "name": s["name"],
                         "lon": s["coordinates"]["longitude"], "lat": s["coordinates"]["latitude"],
                         "t_utc": pd.Timestamp(o["observationTimeUtc"]),
                         "gust_ms": o.get("windGust"), "wind_ms": o.get("windSpeed")})
    df = pd.DataFrame(rows)
    if not len(df):
        return None
    df["gust_ms"] = pd.to_numeric(df["gust_ms"], errors="coerce")
    return df


def _onset_from_era5():
    da = _wind_da()
    if da is None:
        return None
    t, v = _district_max_series(da)
    when, thr = first_exceedance(t, v)
    rule = (f"first hour district-max gust >= {thr:.0f} m/s" if thr else
            f"no hour reached {ONSET_THRESHOLDS_MS[-1]:.0f} m/s; time of district-max gust")
    name = "weather forecast gust" if da.attrs.get("forecast") else f"Copernicus ERA5 {da.name}"
    return when, name, f"{rule}; peak {np.nanmax(v):.1f} m/s"


def _onset_from_stations():
    df = lhmt_observations()
    if df is None:
        return None
    w, s, e, n = config.BBOX
    inside = df[df.lon.between(w, e) & df.lat.between(s, n) & df.gust_ms.notna()]
    use = inside if len(inside) else df[df.gust_ms.notna()]
    if not len(use):
        return None
    ser = use.groupby("t_utc")["gust_ms"].max().sort_index()
    when, thr = first_exceedance(ser.index, ser.values)
    names = ", ".join(sorted(use["name"].unique()))
    rule = (f"first hour station gust >= {thr:.0f} m/s" if thr else
            f"no hour reached {ONSET_THRESHOLDS_MS[-1]:.0f} m/s; time of max gust")
    return when, f"LHMT station observations (api.meteo.lt): {names}", \
        f"{rule}; max {ser.max():.1f} m/s at {ser.idxmax():%Y-%m-%d %H:%M} UTC"


def storm_onset_utc() -> str | None:
    """Best estimate of the real storm onset (ISO8601 UTC). ERA5 first, LHMT stations second."""
    first = "INFERRED" if getattr(config, "SCENARIO", "") == "today" else "REAL"  # a forecast onset is not observed
    for f, status in ((_onset_from_era5, first), (_onset_from_stations, "REAL")):
        r = f()
        if r is not None:
            when, src, detail = r
            iso = pd.Timestamp(when).strftime("%Y-%m-%dT%H:%M:%S")
            note("storm_onset", status, src, f"{iso} UTC: {detail}")
            return iso
    return None


# ----------------------------------------------------------------------------- forcing
def _soil_z(lon, lat):
    ds = open_era5(ERA5_DIR / SOIL_FILE)
    da = _pick(ds, SOIL_VARS) if ds is not None else None
    if da is None:
        return None
    v = _at_points(da.mean("valid_time", skipna=True), lon, lat).values.astype(float)
    if np.isnan(v).all():
        return None
    v = np.where(np.isnan(v), np.nanmean(v), v)
    z = (v - v.mean()) / (v.std() + 1e-9)
    return np.clip(z, -1.0, 1.0)


def storm_forcing(seg) -> dict | None:
    """Per-segment peak ERA5 gust, hour of the peak after T+0, soil wetness z (-1..1). None if no ERA5."""
    da = _wind_da()
    if da is None or not len(seg):
        return None
    lon, lat = _midpoints_lonlat(seg)
    sel = _at_points(da, lon, lat)  # (valid_time, p)
    vals = sel.values.astype(float)
    ok = ~np.isnan(vals).all(axis=0)
    gust = np.full(len(seg), np.nan)
    tpk = np.zeros(len(seg), dtype=int)
    gust[ok] = np.nanmax(vals[:, ok], axis=0)
    tpk[ok] = np.nanargmax(vals[:, ok], axis=0)
    gust = np.where(np.isnan(gust), np.nanmax(gust) if ok.any() else config.FALLBACK_GUST_MS, gust)
    times = pd.to_datetime(sel["valid_time"].values)
    start = pd.Timestamp(config.STORM_START_UTC)
    onset = np.clip((times[tpk] - start).total_seconds().values / 3600.0, 0, config.HORIZON_H)
    via = da.attrs.get("retrieved_via")
    forecast = bool(da.attrs.get("forecast"))
    if forecast:  # download/get_forecast.py: numerical weather prediction, not an observation
        note("wind", "INFERRED", f"weather forecast hourly 10 m gust issued {da.attrs.get('issued_utc', '?')}, nearest 0.25° cell"
             + (f", via {via}" if via else ""),
             f"peak per segment {np.nanmin(gust):.1f}-{np.nanmax(gust):.1f} m/s; "
             f"onset_h = hour of peak after {config.STORM_START_UTC}")
    else:
        note("wind", "REAL", f"Copernicus ERA5 hourly {da.name} (10 m gust), nearest 0.25° cell"
             + (f", via {via}" if via else ""),
             f"peak per segment {np.nanmin(gust):.1f}-{np.nanmax(gust):.1f} m/s; "
             f"onset_h = hour of peak after {config.STORM_START_UTC}")
    soil = _soil_z(lon, lat)
    if soil is None:
        soil = np.zeros(len(seg))
        note("soil", "SIMULATED", "not used (0)", "download ERA5-Land swvl1 to include")
        src = f"Copernicus ERA5 {da.name}"
    elif forecast:
        note("soil", "INFERRED", "weather forecast top-layer soil moisture (mean over the forecast)",
             "spatial z-score across segments, clipped to -1..1")
        src = "weather forecast gust + soil moisture"
    else:
        note("soil", "REAL", "Copernicus ERA5-Land swvl1, mean 21-23 Aug",
             "spatial z-score across segments, clipped to -1..1")
        src = f"Copernicus ERA5 {da.name} + ERA5-Land swvl1"
    return {"gust_ms": gust.astype(float), "onset_h": onset.astype(float),
            "soil_z": soil.astype(float), "source": src}


# ----------------------------------------------------------------------------- land cover (M2)
def forest_fraction(seg) -> np.ndarray | None:
    """Mean CLMS tree cover / 100 along each segment (points every 100 m). None without the raster."""
    p = CLMS_DIR / TCD_FILE
    if not p.exists() or not len(seg):
        return None
    from blackout.sources import _sample_points_along, sample_rasters
    pts, owner = _sample_points_along(seg)
    tcd = sample_rasters([p], pts)
    tcd[(tcd < 0) | (tcd > 100)] = np.nan
    val = np.nan_to_num(tcd, nan=0.0) / 100.0
    note("forest", "REAL", "Copernicus CLMS Tree Cover Density", f"{p.name}, mean along line")
    return pd.Series(val).groupby(owner).mean().reindex(range(len(seg)), fill_value=0).values


def forest_raster():
    """(forest bool array, Affine, CRS) with TCD >= TCD_FOREST_PCT; None without the raster."""
    p = CLMS_DIR / TCD_FILE
    if not p.exists():
        return None
    import rasterio
    with rasterio.open(p) as src:
        a = src.read(1).astype(float)
        if src.nodata is not None:
            a[a == src.nodata] = np.nan
        return (np.nan_to_num(a, nan=0) >= TCD_FOREST_PCT) & (a <= 100), src.transform, src.crs


# ----------------------------------------------------------------------------- CLI
def status() -> dict:
    return {f: (ERA5_DIR / f).exists() for f in (WIND_FILE, SOIL_FILE, LHMT_FILE)} | \
        {TCD_FILE: (CLMS_DIR / TCD_FILE).exists()}


def main(argv=None):
    import argparse
    global ERA5_DIR, CLMS_DIR
    ap = argparse.ArgumentParser(description="WP02 environment forcing report")
    ap.add_argument("--raw", help="data/raw directory to read (default config.RAW)")
    ap.add_argument("--era5", help="ERA5/LHMT directory (default <raw>/era5)")
    a = ap.parse_args(argv)
    if a.raw:
        config.RAW = Path(a.raw)
        ERA5_DIR, CLMS_DIR = config.RAW / "era5", config.RAW / "clms"
    if a.era5:
        ERA5_DIR = Path(a.era5)
    print("inputs:", status())
    onset = storm_onset_utc()
    print(f"suggested config.STORM_START_UTC = {onset!r}" if onset else
          "no ERA5 / LHMT file -> onset unknown (run download/get_era5.py [--lhmt])")
    print("current config.STORM_START_UTC   =", repr(config.STORM_START_UTC))
    if (config.RAW / "osm" / "power.gpkg").exists():
        from blackout.sources import power_segments
        seg = power_segments()
        f = storm_forcing(seg)
        if f is None:
            print("storm_forcing: None (no data/raw/era5/era5_wind.nc) -> pipeline keeps sources.wind()")
        else:
            for k in ("gust_ms", "onset_h", "soil_z"):
                print(f"  {k}: min {f[k].min():.2f} mean {f[k].mean():.2f} max {f[k].max():.2f}")
        ff = forest_fraction(seg)
        print("forest_fraction:", None if ff is None else f"mean {ff.mean():.2f}")
    print("forest_raster:", None if forest_raster() is None else "ok")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    main()
