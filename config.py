"""Central configuration for the 112 Blackout Forecaster.

Change the study area / storm here; every download and pipeline script reads this file.
"""
from pathlib import Path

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
STORM_START_UTC = "2026-08-22T12:00:00"   # T+0 of the timeline (adjust to real onset)
# Sentinel-1 passes found in the CDSE catalogue: relative orbit 153, descending, ~04:42 UTC
S1_PRE = ("2026-08-21", "2026-08-21")     # S1D, day before the storm
S1_POST = ("2026-08-27", "2026-08-27")    # S1C, 5 days after (same geometry -> clean change detection)
S1_ORBIT_DIRECTION = "DESCENDING"         # must match for pre and post
ERA5_DAYS = ["21", "22", "23"]
ERA5_YEAR, ERA5_MONTH = "2026", "08"
FALLBACK_GUST_MS = 28.0                   # used when no ERA5 file is present

# --- Model parameters (assumptions, documented in docs/MODEL.md) --------------
SEED = 42
# Line-risk intercept, calibrated so the peak expected share of masts off air (~13%) matches the
# national figure for the 22 Aug 2026 storm (~800 of ~6,000 base stations, LRT). Recalibrate with ERA5/CLMS.
RISK_INTERCEPT = -5.5
N_SIMULATIONS = 300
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
OPERATORS = {"01": "Telia", "02": "Bitė", "03": "Tele2"}  # MCC 246 network codes (verify)

# Population fallbacks when neither OSM population tags nor GHSL are available
PLACE_POP_DEFAULT = {"town": 3000, "village": 150, "hamlet": 25, "isolated_dwelling": 4}
