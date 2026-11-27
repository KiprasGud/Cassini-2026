# 112 Blackout Forecaster

**12th CASSINI Hackathon — EU Space for Peace & Resilience · Kaunas · Challenge 2 (crisis response & civil resilience)**

> *Which Lithuanian village loses mobile coverage — and with it 112 — next, and where should the next generator go?*

On 22 August 2026 a storm left 268,000+ customers without power in Lithuania and took ~800 of ~6,000 mobile
base stations off the grid. Their backup batteries last 2–12 hours. When they die, people in that area
cannot call 112. Each operator sees only its own masts; nobody sees which **communities** go silent across
all operators (a 112 call works on *any* operator's network) and the power grid together.

The 112 Blackout Forecaster:

1. **Forecasts power-line failures** from Copernicus forest cover, terrain, soil moisture and ERA5 storm gusts.
2. **Counts down mast batteries** and computes, for every village, the probability and time at which *all*
   masts covering it are off air (Monte Carlo, 300 runs).
3. **Dispatches generator / comms-kit crews** on roads that are still open (Sentinel-1 change detection),
   with **Galileo OSNMA**-authenticated crew positions (GNSS spoofing is common near Kaliningrad/Belarus).
4. **Warns the villages** that will go silent through a **Galileo EWSS** satellite message — the one channel
   that does not depend on the masts that just died (simulated: EWSS is not operational yet).

## EU Space data used

| Programme | Data / service | Role | Status in demo |
|---|---|---|---|
| Copernicus | Sentinel-1 IW GRD (pre/post storm) | confirm damage, find blocked roads | real (when downloaded) |
| Copernicus | CLMS Tree Cover Density / Forest Type | forest exposure of power lines | real (when downloaded) |
| Copernicus | Copernicus DEM GLO-30 | terrain exposure | real |
| Copernicus | ERA5 gusts, ERA5-Land soil moisture | storm forcing, uprooting risk | real (when downloaded) |
| Copernicus | GHSL population grid | people per village | real (when downloaded) |
| Galileo | OSNMA (Open Service Navigation Message Authentication) | trust flag on crew positions | real on recorded data |
| Galileo | EWSS (Emergency Warning Satellite Service) | last-mile warning | **simulated** |

Every layer falls back to a labelled placeholder if its data is missing; the map shows a
**REAL / PARTIAL / INFERRED / SIMULATED** badge for each one.

## Quick start

```powershell
pip install -r requirements.txt
python download/get_osm.py        # OSM power lines, masts, roads, villages (no account)
python download/get_dem.py        # Copernicus DEM (no account)
python run_pipeline.py            # model + dispatch -> web/data/
python -m http.server 8000 --directory web
# open http://localhost:8000
```

Then add the account-based data (see [docs/DATA.md](docs/DATA.md)) and re-run `python run_pipeline.py`.

## Repository layout

```
config.py            study area, storm dates, model parameters
download/            one script per data source
blackout/            sources (loading + provenance), model, s1_change, dispatch, alerts
osnma/run_osnma.py   Galileo OSNMA authentication via OSNMAlib
run_pipeline.py      runs everything, writes web/data/*.geojson + meta.json
web/index.html       dispatcher map with time slider (Leaflet)
docs/                DATA.md (how to get data), MODEL.md (method + assumptions), TEAM_TODO.md
```

## Honest limits

- Mast locations: OpenCelliD crowdsourced cells clustered into approximate sites (or synthetic). Exact sites,
  battery capacity and feeder topology belong to operators/ESO — **the pilot ask is RRT-mandated data sharing.**
- Battery autonomy is drawn from the published 2–12 h range.
- The failure model is a calibrated-by-judgement logistic score, to be backtested against ESO outage records.
- EWSS messages are simulated (CAMF-like JSON, not bit-encoded).

## Data already in the repo

To let everyone run the demo immediately, small area-cropped inputs are committed:

| File | What |
|---|---|
| `data/raw/s1/pre.tif` | Sentinel-1D IW GRD, VV, **21 Aug 2026** 04:42 UTC, relative orbit 153 descending (Copernicus Browser export, ~70 m) |
| `data/raw/s1/post.tif` | Sentinel-1C IW GRD, VV, **27 Aug 2026**, same orbit and grid |
| `data/raw/dem/copernicus_dem_area.tif` | Copernicus DEM GLO-30 merged and cropped to the box |
| `data/raw/ghsl/ghsl_pop_2025_area.tif` | GHSL population 2025, 3 arc-second, cropped |

OSM layers are not committed — run `python download/get_osm.py` (5–20 min; the public Overpass server is slow).

Data: © OpenStreetMap contributors (ODbL). Contains modified Copernicus Sentinel data 2026 and Copernicus Service
information 2026. GHSL: European Commission, Joint Research Centre. If OpenCelliD data is used, the map must
visibly credit OpenCelliD (CC BY-SA 4.0).
