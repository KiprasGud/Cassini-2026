"""Central configuration for the 112 Blackout Forecaster.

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
# Line-risk intercept, calibrated so the peak expected share of masts off air (~13%) matches the
# national figure for the 22 Aug 2026 storm (~800 of ~6,000 base stations, LRT). Fitted 28 Nov on Copernicus
# ERA5 gusts (sweep: -5.0 -> 11.0 %, -4.5 -> 15.1 %); was -4.1 on LHMT station gusts, -5.5 on a simulated
# uniform 28 m/s. Refit after any input change: python -m blackout.calibrate.
RISK_INTERCEPT = -4.75
B_FOREST = 3.0
B_GUST = 0.20
B_SOIL = 0.6
B_ELEV = 0.25
N_SIMULATIONS = 300
# Latent-normal shared storm correlation. Kept at zero until calibrated against
# observed joint failures; set e.g. 0.15 only for explicitly labelled sensitivity runs.
STORM_FAILURE_CORRELATION = 0.0
HORIZON_H = 48            # simulate 0..48 h after storm onset
STEP_H = 0.5
BATTERY_H = (2.0, 12.0)   # mast battery autonomy range, LRT Aug 2026 reporting
RESTORE_MEDIAN_H = 20.0   # median grid restoration time for a failed rural feeder (assumption)
RESTORE_SIGMA = 0.7       # lognormal spread
SEGMENT_M = 1000          # split power lines into ~1 km segments
FOREST_BUFFER_M = 30      # corridor half-width for forest exposure
MAST_FEED_MAX_M = 3000    # masts further than this from any mapped line get a synthetic feeder
DEFAULT_COVERAGE_M = 5000 # rural mast coverage radius when unknown
SETUP_H = 0.5             # time to hook up a generator on site
CREWS_PER_DEPOT = 1
OPERATORS = {"01": "Telia", "02": "Bitė", "03": "Tele2"}  # MCC 246 MNCs, ITU E.212 (see blackout/masts.py)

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
PLACE_POP_DEFAULT = {"town": 3000, "village": 150, "hamlet": 25, "isolated_dwelling": 4}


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
    base = ROOT / "data" / "areas" / slug
    RAW, PROCESSED, WEB_DATA = base / "raw", base / "processed", base / "web" / "data"


if os.environ.get("CASSINI_PROFILE"):
    _load_area_profile(os.environ["CASSINI_PROFILE"])
