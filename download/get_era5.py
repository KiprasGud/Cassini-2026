"""Download ERA5 storm wind gusts and ERA5-Land soil moisture (Copernicus Climate Data Store),
and (no account needed) LHMT hourly station observations from api.meteo.lt.

Setup once for ERA5:
  1. Accept the licence on both dataset pages (Download tab, bottom):
     https://cds.climate.copernicus.eu/datasets/reanalysis-era5-single-levels
     https://cds.climate.copernicus.eu/datasets/reanalysis-era5-land
  2. Create %USERPROFILE%\\.cdsapirc with:
       url: https://cds.climate.copernicus.eu/api
       key: <your key from https://cds.climate.copernicus.eu/profile>

Output: data/raw/era5/era5_wind.nc     (fg10 only -> one stepType -> plain NetCDF, not a zip)
        data/raw/era5/era5_wind_uv.nc  (u10, v10; optional, direction only)
        data/raw/era5/era5land_soil.nc (swvl1)
        data/raw/era5/lhmt_obs.json    (--lhmt: station observations, public API, CC BY-SA 4.0)
Usage:  python download/get_era5.py --dry-run   validate requests, no credentials or network
        python download/get_era5.py             ERA5 + ERA5-Land (requests are queued; can be slow)
        python download/get_era5.py --lhmt      LHMT observations only (no account)
"""
import argparse
import datetime as dt
import json
import os
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config

OUT = config.RAW / "era5"
W, S, E, N = config.BBOX
AREA = [N + 0.5, W - 0.5, S - 0.5, E + 0.5]  # N, W, S, E with margin
HOURS = [f"{h:02d}:00" for h in range(24)]
LHMT_API = "https://api.meteo.lt/v1"
LHMT_MARGIN_DEG = 0.5

# fg10 is requested alone: the new CDS zips the result when stepTypes are mixed (fg10 = "max",
# u10/v10 = "instant"), see https://confluence.ecmwf.int/x/uhDeGg . A plain .nc keeps
# blackout/sources.wind() working on the same file.
REQUESTS = [
    ("reanalysis-era5-single-levels", "era5_wind.nc",
     {"product_type": ["reanalysis"], "variable": ["10m_wind_gust_since_previous_post_processing"]}),
    ("reanalysis-era5-single-levels", "era5_wind_uv.nc",
     {"product_type": ["reanalysis"],
      "variable": ["10m_u_component_of_wind", "10m_v_component_of_wind"]}),
    ("reanalysis-era5-land", "era5land_soil.nc", {"variable": ["volumetric_soil_water_layer_1"]}),
]
KNOWN_VARIABLES = {
    "reanalysis-era5-single-levels": {"10m_wind_gust_since_previous_post_processing",
                                      "instantaneous_10m_wind_gust", "10m_u_component_of_wind",
                                      "10m_v_component_of_wind", "2m_temperature",
                                      "total_precipitation"},
    "reanalysis-era5-land": {"volumetric_soil_water_layer_1", "2m_temperature",
                             "total_precipitation"},
}


def build_requests():
    out = []
    for dataset, fname, extra in REQUESTS:
        req = dict(extra)
        req.update({"year": [config.ERA5_YEAR], "month": [config.ERA5_MONTH],
                    "day": list(config.ERA5_DAYS), "time": HOURS, "area": AREA,
                    "data_format": "netcdf", "download_format": "unarchived"})
        out.append((dataset, fname, req))
    return out


def validate(reqs, today=None) -> list[str]:
    """Return a list of problems (empty = request is well formed)."""
    errs = []
    today = today or dt.date.today()
    n, w, s, e = AREA
    if not (-90 <= s < n <= 90 and -180 <= w < e <= 180):
        errs.append(f"area must be [N, W, S, E] with S<N and W<E, got {AREA}")
    for dataset, fname, r in reqs:
        if dataset not in KNOWN_VARIABLES:
            errs.append(f"unknown dataset {dataset}")
        bad = set(r["variable"]) - KNOWN_VARIABLES.get(dataset, set())
        if bad:
            errs.append(f"{dataset}: unknown variable(s) {sorted(bad)}")
        for y in r["year"]:
            for m in r["month"]:
                for d in r["day"]:
                    try:
                        day = dt.date(int(y), int(m), int(d))
                    except ValueError:
                        errs.append(f"{fname}: invalid date {y}-{m}-{d}")
                        continue
                    if day > today - dt.timedelta(days=6):
                        errs.append(f"{fname}: {day} is newer than ERA5T latency (~5 days)")
        if any(h not in HOURS for h in r["time"]):
            errs.append(f"{fname}: bad hour in {r['time']}")
        if r["data_format"] != "netcdf":
            errs.append(f"{fname}: data_format must be netcdf")
    return errs


def cdsapirc_status() -> str:
    if os.environ.get("CDSAPI_KEY") and os.environ.get("CDSAPI_URL"):
        return "credentials from CDSAPI_URL/CDSAPI_KEY environment variables"
    p = Path(os.environ.get("CDSAPI_RC", Path.home() / ".cdsapirc"))
    if not p.exists():
        return f"MISSING {p} (needed for the real download, not for --dry-run)"
    txt = p.read_text(encoding="utf-8", errors="replace")
    ok = "url:" in txt and "key:" in txt
    return f"{p} found" + ("" if ok else " but has no url:/key: lines")


def dry_run() -> int:
    reqs = build_requests()
    for dataset, fname, r in reqs:
        print(f"{dataset} -> {OUT / fname}\n  {json.dumps(r)}")
    errs = validate(reqs)
    print("credentials:", cdsapirc_status())
    try:
        import cdsapi  # noqa: F401
        print("cdsapi: importable")
    except ImportError:
        errs.append("cdsapi not installed")
    print("request OK" if not errs else "PROBLEMS:\n  " + "\n  ".join(errs))
    return 1 if errs else 0


def download_era5():
    import cdsapi
    OUT.mkdir(parents=True, exist_ok=True)
    c = cdsapi.Client()
    for dataset, fname, r in build_requests():
        c.retrieve(dataset, r, str(OUT / fname))
        print(f"{fname} ok")


def stations_near(stations, margin=LHMT_MARGIN_DEG):
    return [s for s in stations
            if W - margin <= s["coordinates"]["longitude"] <= E + margin
            and S - margin <= s["coordinates"]["latitude"] <= N + margin]


def download_lhmt():
    import requests
    OUT.mkdir(parents=True, exist_ok=True)
    st = requests.get(f"{LHMT_API}/stations", timeout=30).json()
    out = []
    for s in stations_near(st):
        obs = []
        for d in config.ERA5_DAYS:
            day = f"{config.ERA5_YEAR}-{config.ERA5_MONTH}-{d}"
            r = requests.get(f"{LHMT_API}/stations/{s['code']}/observations/{day}", timeout=30)
            if r.ok:
                obs += r.json().get("observations", [])
        n_gust = sum(o.get("windGust") is not None for o in obs)
        print(f"  {s['code']:22} {len(obs):3} obs, {n_gust:3} with windGust")
        out.append({"station": s, "observations": obs})
    (OUT / "lhmt_obs.json").write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    print(f"lhmt_obs.json ok ({len(out)} stations). Source: LHMT (meteo.lt), CC BY-SA 4.0")


OPENMETEO_API = "https://archive-api.open-meteo.com/v1/archive"
OPENMETEO_STEP = 0.25  # ERA5 native grid spacing


def openmeteo_grid(step=OPENMETEO_STEP):
    """0.25° grid points covering config.BBOX plus one cell of margin (ERA5 grid alignment)."""
    import numpy as np
    lats = np.round(np.arange(np.floor(S / step) * step - step, N + step + 1e-9, step), 2)
    lons = np.round(np.arange(np.floor(W / step) * step - step, E + step + 1e-9, step), 2)
    return lats, lons


def _openmeteo_fetch(lats, lons, variable, model):
    """One request for all grid points; returns (times, array[time, lat, lon])."""
    import numpy as np
    import requests
    pts = [(la, lo) for la in lats for lo in lons]
    days = sorted(config.ERA5_DAYS)
    params = {"latitude": ",".join(f"{p[0]:.2f}" for p in pts),
              "longitude": ",".join(f"{p[1]:.2f}" for p in pts),
              "start_date": f"{config.ERA5_YEAR}-{config.ERA5_MONTH}-{days[0]}",
              "end_date": f"{config.ERA5_YEAR}-{config.ERA5_MONTH}-{days[-1]}",
              "hourly": variable, "models": model, "wind_speed_unit": "ms", "timezone": "GMT"}
    r = requests.get(OPENMETEO_API, params=params, timeout=120)
    r.raise_for_status()
    res = r.json()
    res = res if isinstance(res, list) else [res]
    times = np.array(res[0]["hourly"]["time"], dtype="datetime64[ns]")
    arr = np.full((len(times), len(lats), len(lons)), np.nan)
    for k, item in enumerate(res):
        vals = np.array([np.nan if v is None else v for v in item["hourly"][variable]], dtype=float)
        arr[:, k // len(lons), k % len(lons)] = vals
    return times, arr


def download_openmeteo():
    """ERA5 (gust) and ERA5-Land (soil layer 1) through the public Open-Meteo archive API - the same
    Copernicus reanalysis, no CDS account. Writes era5_wind.nc / era5land_soil.nc in the new-CDS layout
    (valid_time, latitude, longitude, fg10 / swvl1) so blackout.environment reads them unchanged.
    Data: Copernicus Climate Change Service (ERA5, ERA5-Land), via Open-Meteo (CC BY 4.0)."""
    import xarray as xr
    OUT.mkdir(parents=True, exist_ok=True)
    lats, lons = openmeteo_grid()
    via = "Open-Meteo archive API (open-meteo.com, CC BY 4.0)"
    for fname, var, model, name, units in (
            ("era5_wind.nc", "wind_gusts_10m", "era5", "fg10", "m s**-1"),
            ("era5land_soil.nc", "soil_moisture_0_to_7cm", "era5_land", "swvl1", "m**3 m**-3")):
        times, arr = _openmeteo_fetch(lats, lons, var, model)
        da = xr.DataArray(arr, dims=("valid_time", "latitude", "longitude"),
                          coords={"valid_time": times, "latitude": lats, "longitude": lons}, name=name,
                          attrs={"units": units, "retrieved_via": via, "openmeteo_model": model})
        ds = da.to_dataset()
        ds.attrs.update(source=f"Copernicus {'ERA5-Land' if model == 'era5_land' else 'ERA5'} via {via}")
        ds.to_netcdf(OUT / fname)
        print(f"{fname}: {name} {arr.shape} max {float(xr.DataArray(arr).max()):.2f} {units}")
    print("Contains modified Copernicus Climate Change Service information (ERA5, ERA5-Land); "
          "retrieved via Open-Meteo.")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--dry-run", action="store_true", help="validate requests without credentials")
    ap.add_argument("--lhmt", action="store_true", help="only fetch LHMT station observations")
    ap.add_argument("--openmeteo", action="store_true",
                    help="ERA5 + ERA5-Land via the public Open-Meteo archive API (no CDS account)")
    a = ap.parse_args(argv)
    if a.dry_run:
        return dry_run()
    if a.lhmt:
        download_lhmt()
        return 0
    if a.openmeteo:
        download_openmeteo()
        return 0
    download_era5()
    print("next: python -m blackout.environment")
    return 0


if __name__ == "__main__":
    sys.exit(main())
