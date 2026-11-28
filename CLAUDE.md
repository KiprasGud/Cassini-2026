# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Read first
This repo is built by ~10 parallel work packages that never coordinate directly. **Before editing anything,
read [AGENTS.md](AGENTS.md)**, find your work package (WP00–WP10) in [docs/PLAN.md](docs/PLAN.md), then read
[docs/CONTRACTS.md](docs/CONTRACTS.md) and only your brief in `docs/workpackages/`. Edit only files your brief
says you own, work on branch `wp/<xx>-<slug>` (from tag `baseline-v1`), and leave a hand-off note in
`docs/handoff/WPxx.md`. Only WP00 edits `run_pipeline.py`, `config.py`, `blackout/{sources,model,dispatch,alerts}.py`
and `web/data/`.

## What this is
"112 Blackout Forecaster" (CASSINI Hackathon, Challenge 2): forecasts which villages in a Lithuanian district
(Varėna) lose mobile coverage — and therefore 112 — after a storm cuts power to masts, dispatches generator
crews, and drafts Galileo EWSS warnings. Scenario: the 22 Aug 2026 storm. Copernicus and Galileo use is a
hard requirement of the competition.

## Commands
```powershell
pip install -r requirements.txt                 # Python 3.12, pinned versions
python -m http.server 8000 --directory web      # view the demo (web/data is committed)
python download/get_osm.py                      # OSM layers -> data/raw/osm (slow Overpass, 5-20 min, no account)
python run_pipeline.py                          # full model -> web/data/*.geojson, meta.json (~20 s)
python osnma/run_osnma.py --sample              # Galileo OSNMA on OSNMAlib's bundled recording
python osnma/run_osnma.py --gnsslogger data/raw/gnss/<file>.txt [--chipset mediatek]
python -m pytest tests/test_<module>.py -q      # single test file (pytest is pinned; tests/ is created by WPs)
python -m pytest tests/test_<module>.py::test_name -q
```
On Windows with a deep checkout path, create the venv at a short path (`uv venv C:\venvs\cassini`) — long
paths break numpy wheels. Scripts call `sys.stdout.reconfigure(encoding="utf-8")` because Lithuanian names
crash the default console codec.

Account-based downloads (`download/get_s1.py`, `get_era5.py`, `get_cells.py`) read keys from `.env` /
`%USERPROFILE%\.cdsapirc`; see `docs/DATA.md`. The committed Sentinel-1 files come from
`get_s1.py --planetary` (Microsoft Planetary Computer, no account); ERA5 came via `get_era5.py --openmeteo`.

## Architecture (the big picture)
`run_pipeline.py` is the only orchestrator; it runs these stages in order:

1. **Inputs with provenance** (`blackout/sources.py`): every loader returns data in `config.METRIC_CRS`
   (EPSG:3346) and falls back to a labelled placeholder when a file in `data/raw/` is missing. Each loader
   calls `note(layer, STATUS, source, detail)` with STATUS ∈ REAL/PARTIAL/INFERRED/SIMULATED; these notes end
   up in `web/data/meta.json → provenance` and are shown as badges in the UI. Keeping these labels honest is a
   product requirement, not a nicety.
2. **Line risk** (`blackout/model.line_risk`): power lines split into ~1 km segments; logistic score of forest
   corridor share, ERA5 gust, soil wetness and DEM exposure, scaled by voltage class; intercept
   `config.RISK_INTERCEPT` is calibrated to the national Aug 2026 outage share (~13 % of masts off air).
   Sentinel-1 damage (`blackout/s1_change.py`, forest-masked VV drop > 3 dB between the 21 and 27 Aug passes)
   raises p_fail on confirmed segments.
3. **Masts → feeders → Monte Carlo** (`masts.load_masts` via `sources.masts`, `grid.feeders` with
   `model.map_masts_to_feeders` as fallback, `model.simulate`): each mast depends on its feeder segments;
   300 runs sample failures, onset, battery (2–12 h, per mast and run) and restoration → `down[mast, run, t]`.
   Storm forcing comes from `environment.storm_forcing` (ERA5) or the labelled fallback in `sources.wind`;
   `data/processed/calibration.json` (WP06) overrides config parameters at startup.
4. **Village silence** (`model.village_silence`): a village is without 112 only when **all** masts covering it,
   of any operator, are down (EU 112 calls use any network). Produces hourly probability series 0–36 h.
5. **Dispatch** (`blackout/dispatch.py`): OSM road graph minus roads blocked by Sentinel-1 change; greedy
   crew assignment from fire stations by people-value ÷ arrival time vs battery deadline; crew trust flags
   come from `data/processed/osnma_status.json` (Galileo OSNMA) if present.
6. **Plan effect** (`calibrate.apply_plan_realistic`, `model.plan_effect`): re-simulates with generators at
   served masts (generator failures, refuel/fuel, OSNMA-failed crews excluded; `config.PLAN_*`) →
   `people_kept_connected`, `people_hours_avoided_0_36`, `plan_assumptions`, `plan_range` in `meta.json`.
7. **Alerts + export** (`blackout/alerts.py`, `blackout/ewss.py`, `to_web` in `run_pipeline.py`): EWSS warnings
   with a 122-bit CAMF Issue 1.2 structured draft (`camf_hex`; broadcast simulated) and EPSG:4326 exports to
   `web/data/` (plus `osnma_track.geojson`, `nodes.json` when present). List-valued properties are written as JSON text and parsed back in
   `web/index.html` (fiona cannot store lists).

`web/index.html` is a single Leaflet page with no build step; it reads only `web/data/*` and must tolerate
optional keys being absent (schema in `docs/CONTRACTS.md` C09).

Work-package modules (`blackout/environment.py`, `masts.py`, `grid.py`, `calibrate.py`, `ewss.py`, `node/`)
return `None` when their inputs are missing; WP00 has wired them into the stages above per their hand-off notes.

`python -m pytest -q` runs offline: `tests/test_pipeline.py` runs the whole pipeline on a committed ~10 km OSM
crop (`tests/fixtures/wp00/`). CI (`.github/workflows/ci.yml`) also rejects PRs from `wp/<xx>-*` branches
that touch files the WP does not own (docs/PLAN.md §2). On Windows, git needs `core.longpaths true`.

## Data rules
- `data/raw/` is gitignored except small area-cropped Copernicus files (`s1/pre.tif`, `s1/post.tif`,
  `dem/copernicus_dem_area.tif`, `ghsl/ghsl_pop_2025_area.tif`); exceptions are listed in `.gitignore`.
- The repo is public. OpenCelliD data must be credited visibly (CC BY-SA); OSM is ODbL.
- Study area and storm dates live in `config.py` (`BBOX`, `AREA_OSM_QUERY`, `STORM_START_UTC`, `S1_PRE/POST`);
  villages are clipped to the municipality polygon `data/raw/osm/area.gpkg` (the box also covers Belarus).
- Model assumptions and their justification are in `docs/MODEL.md`; keep it in sync with code changes.
