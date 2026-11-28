"""Weather forecast of the next days for the forecast scenario (no account).

    python download/get_forecast.py                 # 7 days, every area profile + the district (data/raw/forecast)
    python download/get_forecast.py --days 3 --no-ensemble --only varenos-r
    python run_forecast.py                          # fetch + run the model for all municipalities (operations)
    python run_pipeline.py --scenario forecast      # the district only, on data/raw/forecast

Fetches hourly 10 m wind gusts and top-layer soil moisture from the Open-Meteo *forecast* API (numerical
weather prediction, not reanalysis) once for one 0.25 degree grid that covers every area, then crops it per
area and writes the ERA5 file layout (valid_time, latitude, longitude, fg10 / swvl1) to <RAW>/forecast/, so
blackout.environment reads it unchanged.

Storm window per area: onset = the first forecast hour whose area-max gust reaches 20 m/s (the same rule as
blackout.environment); the files keep onset - 6 h .. onset + 41 h, or the next 48 h when no onset is
forecast (48 hourly steps). T+0 of the scenario (start_utc) is the onset hour, or the issue hour without one.

Storm probability: the share of the ECMWF IFS ensemble members (51, Open-Meteo ensemble API) whose area-max
gust reaches 20 m/s in the window (p_storm) or anywhere in the forecast (p_storm_any). Status:
  warning  deterministic onset within 48 h of issue and p_storm >= 0.5 (or no ensemble available)
  watch    a deterministic onset later than that, or p_storm_any >= 0.1 (5+ of 51 members)
  calm     otherwise
forecast_meta.json records the fetch time (`issued_utc`; the hour the forecast was fetched, not the model
initialisation), window, status, probabilities and `daily`: one row per Europe/Vilnius day with the area-max
gust and the area-mean wind, rain total and temperature range (web map: 7-day weather).

Data: Open-Meteo (open-meteo.com, CC BY 4.0), "best_match" forecast models and the ECMWF IFS 0.25 ensemble.
A forecast is not an observation: the pipeline labels wind and soil INFERRED for this scenario.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
import numpy as np  # noqa: E402

import config  # noqa: E402

API = "https://api.open-meteo.com/v1/forecast"
ENS_API = "https://ensemble-api.open-meteo.com/v1/ensemble"
ENS_MODEL = "ecmwf_ifs025"
STEP = 0.25
ENS_STEP = 0.5       # ensemble on a coarser sub-grid: 51 members x 168 h per point
HOURS = 48
PRE_H = 6            # hours kept before the onset
ONSET_MS = 20.0      # same rule as blackout.environment ONSET_THRESHOLDS_MS[0]
WARN_WITHIN_H = 48
WARN_P = 0.5
WATCH_P = 0.1
CHUNK = 80           # locations per request (URL length)
VARS = (("era5_wind.nc", "wind_gusts_10m", "fg10", "m s**-1"),
        ("era5land_soil.nc", "soil_moisture_0_to_1cm", "swvl1", "m**3 m**-3"))
DAILY_VARS = ("wind_speed_10m", "precipitation", "temperature_2m")   # 7-day weather only, not written to .nc
VIA = "Open-Meteo forecast API (open-meteo.com, CC BY 4.0), best_match models"
UA = {"User-Agent": "mobile-signal-blackout-forecaster"}


# --- pure helpers (tests/test_forecast_window.py) --------------------------------------------------------
def axis(lo, hi, step=STEP):
    """Grid coordinates on multiples of `step`, one cell of margin on each side."""
    return np.round(np.arange(np.floor(lo / step) * step - step, hi + step + 1e-9, step), 2)


def storm_window(times, gmax, issued, onset_ms=ONSET_MS, hours=HOURS, pre_h=PRE_H, fallback=None):
    """-> (keep mask, onset index or None). times: datetime64[ns] hourly, gmax: area-max gust per hour.
    fallback: hour index to centre the window on when the deterministic run has no onset (ensemble onset)."""
    t0 = np.datetime64(issued, "ns")
    future = times >= t0
    over = np.flatnonzero(future & (gmax >= onset_ms))
    onset = int(over[0]) if len(over) else None
    centre = onset if onset is not None else fallback
    start = max(times[centre] - np.timedelta64(pre_h, "h"), t0) if centre is not None else t0
    keep = (times >= start) & (times < start + np.timedelta64(hours, "h"))
    return keep, onset


def storm_status(onset_lead_h, p_storm, p_storm_any):
    """calm | watch | warning (see module docstring)."""
    if onset_lead_h is not None and onset_lead_h <= WARN_WITHIN_H and (p_storm is None or p_storm >= WARN_P):
        return "warning"
    if onset_lead_h is not None or (p_storm_any is not None and p_storm_any >= WATCH_P):
        return "watch"
    return "calm"


def ensemble_onset(members, onset_ms=ONSET_MS, share=WATCH_P):
    """First hour index where at least `share` of the members reach onset_ms, else None."""
    if members is None or not len(members):
        return None
    sh = (np.nan_to_num(members, nan=0) >= onset_ms).mean(0)
    i = np.flatnonzero(sh >= share)
    return int(i[0]) if len(i) else None


def member_share(members, keep, onset_ms=ONSET_MS):
    """members: (n_members, hours) area-max gust -> (share reaching onset_ms in keep, share anywhere)."""
    if members is None or not len(members):
        return None, None
    ok = np.isfinite(members).any(1)
    m = members[ok]
    if not len(m):
        return None, None
    hit_win = (np.nan_to_num(m[:, keep], nan=0) >= onset_ms).any(1)
    hit_any = (np.nan_to_num(m, nan=0) >= onset_ms).any(1)
    return round(float(hit_win.mean()), 2), round(float(hit_any.mean()), 2)


def _r(x, nd=1):
    x = float(x)
    return round(x, nd) if np.isfinite(x) else None


def daily_summary(times, gmax, wind=None, rain=None, temp=None, tz="Europe/Vilnius"):
    """Per local day: [{date, gust_max, wind_mean, precip_mm, t_min, t_max, hours, partial}].
    times: naive-UTC datetime64 hourly; gmax: area-max gust per hour; wind/rain/temp: area-mean per hour.
    A day with fewer than 24 forecast hours (first and last day) is marked partial."""
    import pandas as pd
    day = pd.DatetimeIndex(times).tz_localize("UTC").tz_convert(tz).date
    cols = {"g": gmax, "w": wind, "r": rain, "t": temp}
    df = pd.DataFrame({k: (np.full(len(times), np.nan) if v is None else np.asarray(v, float))
                       for k, v in cols.items()})
    df["d"] = day
    out = []
    for d, g in df.groupby("d", sort=True):
        if not np.isfinite(g["g"]).any():
            continue
        out.append({"date": d.isoformat(), "gust_max": _r(g["g"].max()), "wind_mean": _r(g["w"].mean()),
                    "precip_mm": _r(g["r"].sum(min_count=1)), "t_min": _r(g["t"].min()), "t_max": _r(g["t"].max()),
                    "hours": int(len(g)), "partial": bool(len(g) < 24)})
    return out


# --- download -------------------------------------------------------------------------------------------
def _get(url, params, tries=4):
    """GET with a pause on HTTP 429 (Open-Meteo free tier: about 600 location-calls per minute) and a retry
    on network errors and 5xx."""
    import time
    import requests
    for k in range(tries):
        last = k + 1 >= tries
        try:
            r = requests.get(url, params=params, timeout=180, headers=UA)
        except (requests.ConnectionError, requests.Timeout) as ex:
            if last:
                raise
            print(f"  network error ({type(ex).__name__}), retrying in 10 s", flush=True)
            time.sleep(10)
            continue
        if r.status_code == 429 and not last:
            print("  rate limited by Open-Meteo, waiting 65 s", flush=True)
            time.sleep(65)
            continue
        if r.status_code >= 500 and not last:
            print(f"  Open-Meteo HTTP {r.status_code}, retrying in 10 s", flush=True)
            time.sleep(10)
            continue
        r.raise_for_status()
        res = r.json()
        return res if isinstance(res, list) else [res]


def fetch_grid(lats, lons, variables, days):
    """-> {variable: (times, arr[hours, lat, lon])}, all variables in one request per chunk."""
    pts = [(la, lo) for la in lats for lo in lons]
    times, out = None, {}
    for c in range(0, len(pts), CHUNK):
        part = pts[c:c + CHUNK]
        res = _get(API, {"latitude": ",".join(f"{p[0]:.2f}" for p in part),
                         "longitude": ",".join(f"{p[1]:.2f}" for p in part),
                         "hourly": ",".join(variables), "forecast_days": days, "wind_speed_unit": "ms",
                         "timezone": "GMT"})
        if times is None:
            times = np.array(res[0]["hourly"]["time"], dtype="datetime64[ns]")
            out = {v: np.full((len(times), len(lats), len(lons)), np.nan) for v in variables}
        for k, item in enumerate(res):
            i = c + k
            for v in variables:
                out[v][:, i // len(lons), i % len(lons)] = [np.nan if x is None else x for x in item["hourly"][v]]
    return {v: (times, a) for v, a in out.items()}


def fetch_ensemble(lats, lons, days):
    """-> (times, members[n_members, hours, lat, lon]) of wind_gusts_10m."""
    pts = [(la, lo) for la in lats for lo in lons]
    times, arr = None, None
    for c in range(0, len(pts), 40):
        part = pts[c:c + 40]
        res = _get(ENS_API, {"latitude": ",".join(f"{p[0]:.2f}" for p in part),
                             "longitude": ",".join(f"{p[1]:.2f}" for p in part),
                             "hourly": "wind_gusts_10m", "models": ENS_MODEL, "forecast_days": min(days, 7),
                             "wind_speed_unit": "ms", "timezone": "GMT"})
        if times is None:
            times = np.array(res[0]["hourly"]["time"], dtype="datetime64[ns]")
            keys = sorted(k for k in res[0]["hourly"] if k.startswith("wind_gusts_10m"))
            arr = np.full((len(keys), len(times), len(lats), len(lons)), np.nan)
        for k, item in enumerate(res):
            i = c + k
            for m, key in enumerate(keys):
                arr[m, :, i // len(lons), i % len(lons)] = [np.nan if v is None else v
                                                            for v in item["hourly"].get(key, [None] * len(times))]
    return times, arr


def targets(only=None):
    """[(slug, bbox, raw_dir)]: every area profile under AREAS_ROOT plus the district of config.py."""
    out = [("district", tuple(config.BBOX), config.RAW / "forecast")]
    for p in sorted(config.AREAS_ROOT.glob("lt-*")):
        f = p / "profile.json"
        if f.exists():
            prof = json.loads(f.read_text(encoding="utf-8"))
            out.append((p.name[3:], tuple(prof["bbox"]), p / "raw" / "forecast"))
    if only:
        keep = set(only)
        out = [t for t in out if t[0] in keep or (t[0] == "district" and "district" in keep)]
    return out


def _crop(lats, lons, bbox, step=STEP):
    w, s, e, n = bbox
    li = np.flatnonzero((lats >= np.floor(s / step) * step - step - 1e-9) & (lats <= n + step + 1e-9))
    lo = np.flatnonzero((lons >= np.floor(w / step) * step - step - 1e-9) & (lons <= e + step + 1e-9))
    return li, lo


def write_area(slug, bbox, out, issued, grids, ens):
    import xarray as xr
    out.mkdir(parents=True, exist_ok=True)
    lats, lons = grids["lats"], grids["lons"]
    li, lo = _crop(lats, lons, bbox)
    times, wind = grids["wind_gusts_10m"]
    import warnings
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)   # all-NaN hours stay NaN
        gmax = np.nanmax(wind[:, li][:, :, lo].reshape(len(times), -1), axis=1)
        area_mean = {v: np.nanmean(grids[v][1][:, li][:, :, lo].reshape(len(times), -1), axis=1)
                     for v in DAILY_VARS if v in grids}
    if not np.isfinite(gmax).any():
        raise ValueError(f"{slug}: forecast grid has no gust values for this area")
    p_storm = p_any = None
    ens_n, mm, et, e_on = 0, None, None, None
    if ens is not None:
        et, members, elats, elons = ens
        eli, elo = _crop(elats, elons, bbox, ENS_STEP)
        if len(eli) and len(elo):
            mm = np.nanmax(members[:, :, eli][:, :, :, elo].reshape(members.shape[0], len(et), -1), axis=2)
            mm = mm[:, et >= np.datetime64(issued, "ns")]
            et = et[et >= np.datetime64(issued, "ns")]
            ens_n = int(np.isfinite(mm).any(1).sum())
            k = ensemble_onset(mm)
            if k is not None:
                hit = np.flatnonzero(times == et[k])
                e_on = int(hit[0]) if len(hit) else None
    keep, onset = storm_window(times, gmax, issued, fallback=e_on)
    if mm is not None:
        p_storm, p_any = member_share(mm, np.isin(et, times[keep]))
    for fname, var, name, units in VARS:
        t, arr = grids[var]
        a = arr[keep][:, li][:, :, lo]
        da = xr.DataArray(a, dims=("valid_time", "latitude", "longitude"),
                          coords={"valid_time": t[keep], "latitude": lats[li], "longitude": lons[lo]}, name=name,
                          attrs={"units": units, "retrieved_via": VIA, "forecast": 1,
                                 "issued_utc": issued.strftime("%Y-%m-%dT%H:%M:%SZ")})
        ds = da.to_dataset()
        ds.attrs.update(source=f"weather forecast via {VIA}")
        ds.to_netcdf(out / fname)
    centre = onset if onset is not None else e_on
    t0 = times[centre] if centre is not None else np.datetime64(issued, "ns")
    lead = None if onset is None else float((times[onset] - np.datetime64(issued, "ns")) / np.timedelta64(1, "h"))
    wt, wg = times[keep], np.where(np.isfinite(gmax[keep]), gmax[keep], -np.inf)
    now = times >= np.datetime64(issued, "ns")
    fut = gmax[now]
    meta = {"issued_utc": issued.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "start_utc": str(np.datetime_as_string(t0, unit="s")),
            "storm_in_forecast": onset is not None,
            "onset_utc": None if onset is None else str(np.datetime_as_string(times[onset], unit="s")),
            "onset_lead_h": lead,
            "ensemble_onset_utc": None if e_on is None else str(np.datetime_as_string(times[e_on], unit="s")),
            "status": storm_status(lead, p_storm, p_any),
            "p_storm": p_storm, "p_storm_any": p_any,
            "ensemble": f"{ENS_MODEL}, {ens_n} members" if ens_n else None,
            "peak_gust_ms": _r(wg.max()) if np.isfinite(wg).any() else None,
            "peak_gust_utc": str(np.datetime_as_string(wt[int(np.argmax(wg))], unit="s")) if len(wg) else None,
            "forecast_peak_gust_ms": _r(np.nanmax(fut)) if np.isfinite(fut).any() else None,
            "hours": int(keep.sum()), "forecast_days": grids["days"], "source": VIA,
            "daily": daily_summary(times[now], fut, *(area_mean[v][now] if v in area_mean else None
                                                      for v in DAILY_VARS))}
    (out / "forecast_meta.json").write_text(json.dumps(meta, indent=1), encoding="utf-8")
    return meta


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--days", type=int, default=7, choices=range(1, 17), metavar="1-16")
    ap.add_argument("--only", help="comma-separated area slugs (e.g. varenos-r,district)")
    ap.add_argument("--no-ensemble", action="store_true", help="skip the storm probability")
    a = ap.parse_args(argv)
    todo = targets(a.only.split(",") if a.only else None)
    if not todo:
        raise SystemExit("no areas to fetch")
    issued = dt.datetime.now(dt.timezone.utc).replace(minute=0, second=0, microsecond=0, tzinfo=None)
    w = min(b[0] for _, b, _ in todo); s = min(b[1] for _, b, _ in todo)
    e = max(b[2] for _, b, _ in todo); n = max(b[3] for _, b, _ in todo)
    grids = {"lats": axis(s, n), "lons": axis(w, e), "days": a.days}
    print(f"forecast grid {len(grids['lats'])} x {len(grids['lons'])} for {len(todo)} areas, {a.days} days")
    grids.update(fetch_grid(grids["lats"], grids["lons"], [v for _, v, _, _ in VARS] + list(DAILY_VARS), a.days))
    ens = None
    if not a.no_ensemble:
        try:
            elats, elons = axis(s, n, ENS_STEP), axis(w, e, ENS_STEP)
            et, members = fetch_ensemble(elats, elons, a.days)
            ens = (et, members, elats, elons)
            print(f"ensemble {ENS_MODEL}: {members.shape[0]} members on {len(elats)} x {len(elons)} points")
        except Exception as ex:  # the probability is optional; the deterministic forecast still runs
            print(f"ensemble not available ({ex}); p_storm left out")
    summary = {}
    for slug, bbox, out in todo:
        m = write_area(slug, bbox, out, issued, grids, ens)
        summary[slug] = m
        print(f"  {slug:24s} {m['status']:8s} peak {m['forecast_peak_gust_ms'] or float('nan'):5.1f} m/s"
              + (f", onset {m['onset_utc']}" if m["onset_utc"] else "")
              + (f", p_storm {m['p_storm']:.0%}" if m["p_storm"] is not None else ""))
    (config.RAW / "forecast").mkdir(parents=True, exist_ok=True)
    (config.RAW / "forecast" / "forecast_summary.json").write_text(
        json.dumps({"issued_utc": issued.strftime("%Y-%m-%dT%H:%M:%SZ"), "areas": summary}, indent=1),
        encoding="utf-8")
    print("Weather data by Open-Meteo.com (CC BY 4.0).")
    return issued, summary


if __name__ == "__main__":
    main()
