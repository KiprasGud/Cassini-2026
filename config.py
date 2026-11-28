"""Central configuration for the Mobile Signal Blackout Forecaster.

Change the study area / storm here; every download and pipeline script reads this file.
"""
from pathlib import Path
import json
import os
import re
from datetime import datetime

ROOT = Path(__file__).resolve().parent
RAW = ROOT / "data" / "raw"
PROCESSED = ROOT / "data" / "processed"
WEB_DATA = ROOT / "web" / "data"

# --- Study area -------------------------------------------------------------
# Varėna district (generous box). lon_min, lat_min, lon_max, lat_max (WGS84).
# Verify the 22 Aug 2026 storm actually hit this district before committing to it.
AREA_NAME = "Varėna district"
AREA_OSM_QUERY = "Varėnos rajono savivaldybė, Lithuania"  # used to clip villages to the municipality
BBOX = (23.95, 53.90, 25.20, 54.50)
METRIC_CRS = "EPSG:3346"  # LKS94 / Lithuania TM, metres

# --- Storm scenario -----------------------------------------------------------
STORM_NAME = "22 August 2026 storm"
STORM_START_UTC = "2026-08-22T09:00:00"   # T+0: first hour the district-max ERA5 gust >= 20 m/s (Varena AMS station: 15 m/s at 10:00)
# Sentinel-1 passes found in the CDSE catalogue: relative orbit 153, descending, ~04:42 UTC
S1_PRE = ("2026-08-21", "2026-08-21")     # S1D, day before the storm
S1_POST = ("2026-08-27", "2026-08-27")    # S1C, 5 days after (same geometry -> clean change detection)
S1_EARLY = ("2026-08-15", "2026-08-15")
S1_REL_ORBIT = 153
S1_ORBIT_DIRECTION = "DESCENDING"         # must match for pre and post
ERA5_DAYS = ["21", "22", "23"]
ERA5_YEAR, ERA5_MONTH = "2026", "08"
FALLBACK_GUST_MS = 28.0                   # used when no ERA5 file is present

# --- Model parameters (assumptions, documented in docs/MODEL.md) --------------
SEED = 42
# Line-risk intercept, calibrated so the national peak expected share of masts off air (~13 %) matches the
# 22 Aug 2026 figure (~800 of ~6,000 base stations, LRT), on the national run with ESO feeders and the fitted
# slopes: -5.614 -> 11.2 %, -5.46 -> 12.6 % of 1,122 OSM masts. Refit after any input change
# (python run_pipeline.py --scope national, then python -m blackout.calibrate fit). History: -4.75 (OSM lines,
# judgement slopes), -3.85 (plan v2 cable fix + correlated storms), -7.6 (ESO whole-feeder dependence).
RISK_INTERCEPT = -5.46
# Line-risk slopes, fitted 28 Nov 2026 on PAGD storm incidents (WP06, validation/line_risk_fit.json); the
# earlier judgement values were 3.0 / 0.20 / 0.6 / 0.25. calibration.json may override them.
B_FOREST = 1.122
B_GUST = 0.143
B_SOIL = 0.0
B_ELEV = 0.0
N_SIMULATIONS = 300
# Correlated storm outcomes (PLAN_V2 E4), latent-normal: a per-run storm-severity factor shared by all
# segments plus a per-run field on a STORM_CELL_M grid (storm cells). Assumed, not estimated from joint
# outage observations; WP06 calibration.json overrides them once fitted. Marginal p_fail is unchanged.
STORM_FAILURE_CORRELATION = 0.3
STORM_SPATIAL_CORRELATION = 0.2
STORM_CELL_M = 10_000
HORIZON_H = 48            # simulate 0..48 h after storm onset
STEP_H = 0.5
BATTERY_H = (2.0, 12.0)   # mast battery autonomy range, LRT Aug 2026 reporting
RESTORE_MEDIAN_H = 20.0   # median grid restoration time for a failed rural feeder (assumption)
RESTORE_SIGMA = 0.7       # lognormal spread
SEGMENT_M = 1000          # split power lines into ~1 km segments
FOREST_BUFFER_M = 30      # corridor half-width for forest exposure
MAST_FEED_MAX_M = 3000    # masts further than this from any mapped line get a synthetic feeder
DEFAULT_COVERAGE_M = 5000 # rural mast coverage radius when unknown
ROAD_CLEAR_MEDIAN_H = 4.0 # median time to clear a tree from a forest road (assumption, PAGD to confirm)
SETUP_H = 0.5             # time to hook up a generator on site
CREWS_PER_DEPOT = 1       # fallback when a depot has no kind
# Crews per fire station by kind (assumption, PAGD to confirm): state PGT, municipal UK
CREWS_BY_KIND = {"PGT": 2, "UK": 1, "other": 1}
OPERATORS = {"01": "Telia", "02": "Bitė", "03": "Tele2"}  # MCC 246 MNCs, ITU E.212 (see blackout/masts.py)

# EWSS early warning when P(village without 112 within 24 h) reaches this (severe if >= 0.5 within 12 h)
LINES_EXPORT_MIN_P = 0.005  # segments below this p_fail are modelled but not drawn on the map
ALERT_P_24H = 0.25

# --- Dispatch plan realism (WP06 audit, docs/VALIDATION.md). All are assumptions without a source yet;
# data/processed/calibration.json "params" overrides them when present.
MOBILISE_H = 2.0          # crews leave the depot once the gust front has passed
PLAN_TRAVEL_MULT = 1.5    # storm debris slows roads that are not fully blocked
PLAN_GEN_FAIL = 0.2       # share of generators that fail to start / wrong connector
PLAN_REFUEL = False       # default: finite tank runtime; refuel trips have not been verified/modelled
PLAN_FUEL_H = 12.0        # assumed tank runtime at load unless measured values are supplied
PLAN_TANK_L = None        # optional measured litres; together with consumption overrides PLAN_FUEL_H
PLAN_CONSUMPTION_LPH = None  # optional measured litres per hour at operational load
PLAN_EXCLUDE_UNVERIFIED_CREWS = True  # crews whose OSNMA check FAILED deliver nothing in the plan effect

# Population fallbacks when neither OSM population tags nor GHSL are available
PLACE_POP_DEFAULT = {"city": 50000, "town": 3000, "village": 150, "hamlet": 25, "isolated_dwelling": 4}


def _load_area_profile(path):
    """Apply an explicit JSON profile and isolate its data products from the demo."""
    global RAW, PROCESSED, WEB_DATA, AREA_NAME, AREA_OSM_QUERY, BBOX
    global STORM_NAME, STORM_START_UTC, S1_EARLY, S1_PRE, S1_POST, S1_REL_ORBIT, ERA5_YEAR, ERA5_MONTH, ERA5_DAYS
    profile = json.loads(Path(path).read_text(encoding="utf-8"))
    required = {"id", "area_name", "area_osm_query", "bbox", "storm_name", "storm_start_utc",
                "s1_early", "s1_pre", "s1_post", "s1_relative_orbit", "era5_year", "era5_month", "era5_days"}
    missing = required - profile.keys()
    if missing:
        raise ValueError(f"area profile missing fields: {', '.join(sorted(missing))}")
    slug = profile["id"]
    if not isinstance(slug, str) or not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,39}", slug):
        raise ValueError("area profile id must contain only lowercase letters, digits, _ or -")
    box = profile["bbox"]
    if not isinstance(box, list) or len(box) != 4 or not all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in box):
        raise ValueError("area profile bbox must contain four numbers")
    w, s, e, n = box
    if not (-180 <= w < e <= 180 and -90 <= s < n <= 90):
        raise ValueError("area profile bbox must be ordered WGS84 coordinates")
    for key in ("area_name", "area_osm_query", "storm_name"):
        if not isinstance(profile[key], str) or not profile[key].strip():
            raise ValueError(f"area profile {key} must be a nonempty string")
    datetime.fromisoformat(profile["storm_start_utc"].replace("Z", "+00:00"))
    for key in ("s1_early", "s1_pre", "s1_post"):
        dates = profile[key]
        if not isinstance(dates, list) or len(dates) != 2:
            raise ValueError(f"area profile {key} must be a two-date list")
        if datetime.fromisoformat(dates[0]) > datetime.fromisoformat(dates[1]):
            raise ValueError(f"area profile {key} start must precede end")
    year, month, days = profile["era5_year"], profile["era5_month"], profile["era5_days"]
    if not isinstance(days, list) or not days:
        raise ValueError("area profile era5_days must be a nonempty list")
    for day in days:
        datetime(int(year), int(month), int(day))
    orbit = profile["s1_relative_orbit"]
    if isinstance(orbit, bool) or not isinstance(orbit, int) or not 1 <= orbit <= 175:
        raise ValueError("area profile s1_relative_orbit must be an integer from 1 to 175")
    AREA_NAME, AREA_OSM_QUERY, BBOX = profile["area_name"], profile["area_osm_query"], tuple(box)
    STORM_NAME, STORM_START_UTC = profile["storm_name"], profile["storm_start_utc"]
    S1_EARLY, S1_PRE, S1_POST = tuple(profile["s1_early"]), tuple(profile["s1_pre"]), tuple(profile["s1_post"])
    S1_REL_ORBIT = orbit
    ERA5_YEAR, ERA5_MONTH, ERA5_DAYS = str(year), str(month).zfill(2), [str(d).zfill(2) for d in days]
    base = AREAS_ROOT / slug
    RAW, PROCESSED, WEB_DATA = base / "raw", base / "processed", base / "web" / "data"


# Area profiles live under data/areas/<id>/; CASSINI_AREAS_ROOT moves them (e.g. to a short path on Windows,
# where deep checkouts exceed the 260-character path limit).
AREAS_ROOT = Path(os.environ.get("CASSINI_AREAS_ROOT") or ROOT / "data" / "areas")

if os.environ.get("CASSINI_PROFILE"):
    _load_area_profile(os.environ["CASSINI_PROFILE"])


# --- Scenario: weather forecast of an upcoming storm ---------------------------
# CASSINI_SCENARIO=forecast (alias: today; or run_pipeline.py --scenario forecast) runs the same model on the
# forecast that download/get_forecast.py stored in <RAW>/forecast/, and writes <WEB_DATA>/scenarios/today/
# (run_forecast.py points CASSINI_WEB_DATA at web/data/forecast/<issued>/m/<slug>/ instead).
# Sentinel-1 is not used (no satellite image of the future); wind and soil are labelled INFERRED.
SCENARIO = os.environ.get("CASSINI_SCENARIO", "").strip()
if SCENARIO == "forecast":
    SCENARIO = "today"  # one code path; "today" is the historical name
ERA5_DIR = RAW / "era5"
FORECAST_DIR = RAW / "forecast"
FORECAST_META = {}
if SCENARIO == "today":
    _fm = FORECAST_DIR / "forecast_meta.json"
    if not _fm.exists():
        raise SystemExit(f"CASSINI_SCENARIO=forecast needs {FORECAST_DIR} - run: python download/get_forecast.py")
    FORECAST_META = json.loads(_fm.read_text(encoding="utf-8"))
    STORM_START_UTC = FORECAST_META["start_utc"]
    STORM_NAME = f"weather forecast fetched {FORECAST_META['issued_utc'].replace('T', ' ').rstrip('Z')} UTC"
    ERA5_DIR = FORECAST_DIR
    WEB_DATA = WEB_DATA / "scenarios" / "today"
elif SCENARIO:
    raise SystemExit(f"unknown CASSINI_SCENARIO {SCENARIO!r} (known: forecast, today)")


# --- Operator inputs (serve.py re-plan, run_forecast.py) -----------------------
# Read only when set; every value is bounded so a bad request cannot produce a silent nonsense plan.
def _env_float(name, lo, hi):
    v = os.environ.get(name, "").strip()
    if not v:
        return None
    x = float(v)
    if not lo <= x <= hi:
        raise SystemExit(f"{name}={v} outside {lo}..{hi}")
    return x


if os.environ.get("CASSINI_WEB_DATA"):  # output folder (a forecast run or a saved operator plan)
    WEB_DATA = Path(os.environ["CASSINI_WEB_DATA"]).resolve()
DEPOT_INVENTORY = Path(os.environ["CASSINI_INVENTORY"]) if os.environ.get("CASSINI_INVENTORY") else None
OPERATOR_OVERRIDES = {k: v for k, v in (("MOBILISE_H", _env_float("CASSINI_MOBILISE_H", 0, 12)),
                                        ("PLAN_FUEL_H", _env_float("CASSINI_PLAN_FUEL_H", 1, 72)))
                      if v is not None}
