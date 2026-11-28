# Mobile Signal Blackout Forecaster

The optional CARTO basemap requires an application key. Set `window.CASSINI_CARTO_KEY` before the
map module loads (for example in a deployment-specific script); without it the map retains its data
layers and shows an offline-basemap notice. Obtain a key and check usage limits at
https://carto.com/basemaps/apikey/. The key is public in browser requests; restrict it with the provider.

## Data flow and adapting to another municipality

```mermaid
flowchart LR
  C[Copernicus: Sentinel-1, ERA5, DEM, tree cover, population] --> I[Input loaders and provenance]
  O[OpenStreetMap: grid, masts, roads, communities] --> I
  G[Galileo OSNMA recording] --> I
  I --> M[Feeder and coverage models / Monte Carlo]
  M --> D[Generator dispatch and plan simulation]
  M --> A[Simulated EWSS alert drafts]
  D --> W[web/data and interactive map]
  A --> W
```

For another Lithuanian municipality, create an isolated area profile as described in
[the data guide](docs/DATA.md), with an authoritative area query and bounding box, storm time,
and verified Sentinel-1 acquisition windows and orbit. Obtain the OSM extract, roads, facilities,
population, meteorology and matching Copernicus imagery; run the downloads and `python run_pipeline.py`
with `CASSINI_PROFILE` set, then serve the resulting profile's web data. Acquisition and processing
times depend on area size, network, imagery and credentials; no general runtime benchmark has been
measured. Small offline fixture tests complete in seconds, but they are not a production runtime estimate.

Check `meta.json` provenance: REAL identifies a source observation, PARTIAL incomplete evidence,
INFERRED a modelled result and SIMULATED an assumption or demo. Some paths and assumptions remain
Lithuania-specific, and no independent second-municipality validation has been completed. Coverage,
feeders, road disruption, alerts and batteries are estimates; missing observations must not be treated
as proof of safety. See [model assumptions](docs/MODEL.md) and [validation](docs/VALIDATION.md).

**12th CASSINI Hackathon — EU Space for Peace & Resilience · Kaunas · Challenge 2 (crisis response & civil resilience)**

> *Which Lithuanian village loses mobile coverage — and with it 112 — next, and where should the next generator go?*

On 22 August 2026 a storm left about 268,000 customers without power in Lithuania
([LRT](https://www.lrt.lt/naujienos/lietuvoje/2/3030011/lietuva-nusiaube-audra-elektros-neturi-183-tukst-gyventoju-atstatymas-gali-uztrukti))
and put ~800 of ~6,000 mobile base stations out of service; their backup batteries last 2–12 hours
([LRT English](https://www.lrt.lt/en/news-in-english/19/3035169/lithuania-s-storm-exposed-a-weak-link-how-resilient-is-the-mobile-network)).
When they die, people in that area cannot call 112. Each operator sees only its own masts; nobody sees which **communities** go silent across
all operators (a 112 call works on *any* operator's network) and the power grid together.

The Mobile Signal Blackout Forecaster:

1. **Forecasts power-line failures** from Copernicus ERA5 storm gusts, ERA5-Land soil moisture, Copernicus
   terrain and forest cover (OSM forest until the Copernicus CLMS tree-cover raster is downloaded).
2. **Counts down mast batteries** and computes, for every village, the probability and time at which *all*
   masts covering it are off air (Monte Carlo, 300 runs).
3. **Dispatches generator / comms-kit crews** on roads that are still open (Sentinel-1 change detection),
   with **Galileo OSNMA**-authenticated crew positions (GNSS spoofing is common near Kaliningrad/Belarus),
   and shows how many people the plan keeps connected to 112.
4. **Warns the villages** that will go silent through a **Galileo EWSS** satellite message — the one channel
   that does not depend on the masts that just died (simulated: EWSS is not operational yet).

## 👉 Working on this repo? Start here
This project is built by ~10 parallel work packages that do not coordinate directly.
1. Read **[AGENTS.md](AGENTS.md)** — the rules (file ownership, branches, hand-off notes).
2. Find your work package in **[docs/PLAN.md](docs/PLAN.md)** (timeline, ownership table, milestones).
3. Read **[docs/CONTRACTS.md](docs/CONTRACTS.md)** and **only your brief** in [docs/workpackages/](docs/workpackages/).
4. Leave a hand-off note in [docs/handoff/](docs/handoff/) with your PR. Status: [docs/TEAM_TODO.md](docs/TEAM_TODO.md).

| WP | Work package | WP | Work package |
|---|---|---|---|
| [WP00](docs/workpackages/WP00-integrator.md) | Integrator & QA | [WP06](docs/workpackages/WP06-calibration.md) | Calibration & validation |
| [WP01](docs/workpackages/WP01-galileo-osnma.md) | Galileo OSNMA | [WP07](docs/workpackages/WP07-ewss.md) | Galileo EWSS / CAMF |
| [WP02](docs/workpackages/WP02-environment.md) | ERA5 + Copernicus forest | [WP08](docs/workpackages/WP08-node.md) | Village node (Teltonika) |
| [WP03](docs/workpackages/WP03-masts.md) | Masts, operators, coverage | [WP09](docs/workpackages/WP09-frontend.md) | Web map & report |
| [WP04](docs/workpackages/WP04-grid.md) | Grid topology | [WP10](docs/workpackages/WP10-business.md) | Business, pitch, submission |
| [WP05](docs/workpackages/WP05-sentinel1.md) | Sentinel-1 change | | |

**Deadlines:** feature freeze Sun 29 Nov 11:00 · Taikai submission Sun 29 Nov 14:30 · EU Demo Day Wed 2 Dec.

## EU Space data used

| Programme | Data / service | Role | Status in demo |
|---|---|---|---|
| Copernicus | Sentinel-1 RTC (IW GRD, terrain-corrected), 15, 21 & 27 Aug 2026 (orbit 153) | windthrow, blocked roads | **real** (forest-masked, 20 m) |
| Copernicus | Copernicus DEM GLO-30 | terrain exposure | **real** |
| Copernicus | GHSL population grid 2025 | people per village | **real** |
| Copernicus | ERA5 gusts, ERA5-Land soil moisture | storm forcing, uprooting risk, storm onset | **real** (0.25° grid, via the Open-Meteo archive API; `get_era5.py --openmeteo`); storm onset 22 Aug 09:00 UTC (first hour district-max gust ≥ 20 m/s), cross-checked with LHMT stations |
| Copernicus | CLMS Tree Cover Density | forest exposure of power lines | OSM forest (**partial**) until the CLMS raster is downloaded; loader built (WP02) |
| Galileo | OSNMA (Open Service Navigation Message Authentication) | trust flag on crew positions | **partial**: real OSNMAlib verification of a real recorded Galileo signal (OSNMAlib's bundled sample, 11 satellites, TTFAF 90 s), not yet of a crew phone; crew C2's spoofing alarm is a simulated demo scenario |
| Galileo | EWSS (Emergency Warning Satellite Service) | last-mile warning | **simulated** (service not operational) |

Every layer falls back to a labelled placeholder if its data is missing; the map shows a
**REAL / PARTIAL / INFERRED / SIMULATED** badge for each one (`web/data/meta.json → provenance`).

## Quick start

```powershell
# Windows: if the repo sits in a deep folder, create the venv at a short path (MAX_PATH breaks numpy otherwise)
#   uv venv C:\venvs\cassini ; uv pip install --python C:\venvs\cassini\Scripts\python.exe -r requirements.txt
pip install -r requirements.txt
python -m http.server 8000 --directory web      # the committed web/data already shows the demo
# open http://localhost:8000
```

To recompute from data:
```powershell
python download/get_osm.py        # OSM power lines, masts, roads, villages, forest (no account; 5–20 min)
python run_pipeline.py            # model + dispatch -> web/data/
```
Account-based data (ERA5, OpenCelliD, CLMS, Sentinel Hub API): see [docs/DATA.md](docs/DATA.md).

### Run it operationally (upcoming storms, all 60 municipalities)
```powershell
$env:CASSINI_AREAS_ROOT = "C:\cassini\areas"; python download/prepare_areas.py   # once
python run_forecast.py --all      # 7-day weather forecast + ensemble -> model for every municipality (~5 min)
python serve.py                   # map + action plan + "re-plan with my crews and generators" at http://127.0.0.1:8765
```
With a local forecast run, the map opens on it: on the municipality hit first, or on **All Lithuania** when
every municipality is calm. It shows:
- a Calm / Watch / Warning status for each municipality
- the 7-day weather (strongest gust, wind, rain, temperature per day) for every municipality, every day, also when calm
- the municipalities and villages that lose mobile signal first, in local clock time
- an action plan: which crew takes a generator to which mast, and when

**⟳ Forecast now** (header) fetches the newest weather for all of Lithuania straight from Open-Meteo in the browser,
so it also works on static hosting: the status and the 7-day weather update in about 2 s. With `serve.py` running it
then re-runs the model for every municipality (about 5 min) and reloads. A published copy without `serve.py` has no
forecast run (`web/data/forecast/` is local output), so it opens on the past storm and still shows today's weather.
The municipality list starts with **All Lithuania**.

Operators can enter the crews and generators each station really has and re-plan with the same model. The
22 Aug 2026 storm stays as a past event, the validation case, and the auto tour runs on it. Scheduling (every 6 h),
logs, status rules and security are in [docs/OPERATIONS.md](docs/OPERATIONS.md).

### Windows notes

Deep paths can exceed Windows path limits when installing packages. Create the environment at a short
path and use its Python explicitly (requires [uv](https://docs.astral.sh/uv/)):

```powershell
uv venv C:\venvs\cassini
uv pip install --python C:\venvs\cassini\Scripts\python.exe -r requirements.txt
C:\venvs\cassini\Scripts\python.exe -m pytest
```

For worktrees, use a short location such as `C:\w\cassini-wp05`; if Git reports long-path errors,
enable long paths for this repository with `git config core.longpaths true` before creating it.
If Lithuanian text fails in a Windows console, set `$env:PYTHONIOENCODING = 'utf-8'` in that
PowerShell session. Run tests from the repository root: `osnma/conftest.py` excludes the bundled
OSNMAlib tests from normal collection.

## Repository layout

```
AGENTS.md / CLAUDE.md  rules for agents and teammates
config.py              study area, storm dates, model parameters            (WP00)
run_pipeline.py        runs everything, writes web/data/*                    (WP00)
blackout/              sources, model, dispatch, alerts (WP00) · s1_change (WP05) ·
                       environment (WP02) · masts (WP03) · grid (WP04) · calibrate (WP06) · ewss (WP07)
download/              one script per data source
osnma/                 Galileo OSNMA via OSNMAlib                            (WP01)
node/                  village resilience node server + simulator            (WP08)
validation/            evidence for calibration                              (WP06)
web/                   dispatcher map (index.html, WP09) + generated data (web/data, WP00)
docs/                  PLAN, CONTRACTS, workpackages/, handoff/, MODEL, DATA, SUBMISSION, PITCH
```

## Honest limits
- Mast locations come from OSM (operator unknown) until OpenCelliD is merged (WP03). Exact sites, battery
  capacity and feeder topology belong to operators/ESO — **the pilot ask is RRT-facilitated data sharing.**
- Battery autonomy is drawn from the published 2–12 h range.
- Line-risk slopes are fitted on PAGD storm incidents (WP06, `validation/line_risk_fit.json`); the intercept is calibrated
  to the national Aug 2026 outage share. Both need a refit after any input change.
- The plan effect (people kept connected) is a model output with optimistic assumptions; WP06 audits it.
- EWSS messages are simulated (CAMF-like JSON, not bit-encoded until WP07 lands).

## Data already in the repo
Small area-cropped inputs are committed so everyone can run the demo immediately:

| File | What |
|---|---|
| `data/raw/s1/pre.tif` | Sentinel-1D RTC gamma0 VV, **21 Aug 2026** 04:42 UTC, relative orbit 153 descending, 20 m, municipality crop (`download/get_s1.py --planetary`, Microsoft Planetary Computer) |
| `data/raw/s1/post.tif` | Sentinel-1C RTC VV, **27 Aug 2026**, same orbit and grid |
| `data/raw/s1/pre_early.tif` | Sentinel-1C RTC VV, **15 Aug 2026**, same orbit and grid (pre-storm stability check) |
| `data/raw/dem/copernicus_dem_area.tif` | Copernicus DEM GLO-30 merged and cropped to the box |
| `data/raw/ghsl/ghsl_pop_2025_area.tif` | GHSL population 2025, 3 arc-second, cropped |

OSM layers are not committed — run `python download/get_osm.py`.

Data: © OpenStreetMap contributors (ODbL). Contains modified Copernicus Sentinel data 2026 and Copernicus Service
information 2026. GHSL: European Commission, Joint Research Centre. If OpenCelliD data is used, the map must
visibly credit OpenCelliD (CC BY-SA 4.0).
