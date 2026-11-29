# 112 Blackout Forecaster — Submission Summary (max 2 pages)

**Challenge:** 2 — Space-enabled crisis response and civil resilience · **Location:** Kaunas, Lithuania
**Team coordinator:** **TODO (team): name** · **Team & roles:** **TODO (team): name – geospatial/backend · name – frontend · name – GNSS/Galileo · name – business & pitch** (placeholders — do not submit as is)
**Repository:** https://github.com/KiprasGud/Cassini-2026

Sources: every external fact is listed with its URL in `docs/RESEARCH.md` (IDs F01–F16). Model numbers come
from `web/data/meta.json` (key named in brackets) and are **model output (INFERRED)**, not observations.

## Problem
The 22 August 2026 storm (named Priska in Baltic insurer reporting [F07]) left about 268,000 electricity
customers in Lithuania without power at its peak [F01]. Around 800 of Lithuania's ~6,000 mobile base
stations were temporarily out of service, and their backup batteries last between 2 and 12 hours [F03, F04].
When those batteries drain, rural villages lose mobile service and with it **112 emergency calling**. Each
operator sees only its own towers and ESO sees only its power lines. **Nobody can tell a municipal crisis team
which villages will lose 112 next, or where a generator saves the most people.**

## Solution
A forecasting, dispatch and last-mile warning tool for civil protection (PAGD, municipalities), the regulator
(RRT) and operators, demonstrated on Varėna district:
1. **Grid failure forecast.** `10,705` power-line segments [`line_segments`], mostly ESO 10 kV (2,839 km on 182
   feeders) [`provenance.power_lines`], are scored from forest-corridor exposure, terrain (Copernicus DEM) and storm timing. Storm wind and soil are **real**
   Copernicus ERA5 hourly 10 m gusts (23.4–24.5 m/s per segment) and ERA5-Land soil moisture, 0.25° grid,
   retrieved through the public Open-Meteo archive API [`provenance.wind`, `provenance.soil`]. Storm onset
   22 Aug 09:00 UTC, the first hour the district-max ERA5 gust reached 20 m/s [`provenance.storm_onset`];
   LHMT's Varėna station confirms the timing (15 m/s at 10:00 UTC).
2. **Time-to-silence for every village.** `300` Monte Carlo runs [`simulations`] simulate mast battery
   countdowns for `91` mobile masts [`masts_modelled`; `39` of them inside the district; 35 non-mobile, broadcast or
   foreign OSM towers removed] and `324`
   settlements (`19,824` people) [`villages`, `people_in_area_model`]. Because a phone can place an emergency
   call on another operator's network [F12], a village loses 112 only when *every* covering mast is off air.
   The model is built to be cross-operator, but **all 91 masts have operator "unknown"** (OSM; OpenCelliD import
   pending). **`7,043` people in `207` villages have no mapped mast that reaches them** (5 km radius and terrain line of sight): their coverage is unknown and
   they are **not counted** in the figures below [`people_without_mapped_coverage`, `baseline_no_coverage_villages`].
3. **Resilience dispatch.** Generator crews from `16` fire stations within 30 km [`provenance.depots`] are routed on the OSM road graph.
   Sentinel-1 is a **post-event update** (27 Aug image), not a forecast input. At 20 m (terrain-corrected RTC, 15/21/27 Aug), Sentinel-1 shows a forest damage signal (forest VV drops 19:1 over rises at 3 dB; about 2:1 after removing the S1D/S1C calibration bias, 7:1 at 4 dB) but confirms no road closure inside the district
   [`provenance.road_blockage`, `docs/S1_VALIDATION.md`].
   **Galileo OSNMA:** we ran OSNMAlib on its bundled Septentrio recording from 2025-12-12 — a real Galileo
   signal, **not a crew device** — and authenticated `11` satellites from `155` subframes, first authenticated
   fix after `90 s` [`osnma`, `docs/OSNMA.md`]. In the demo this sample result is applied to every crew
   [`provenance.osnma`, PARTIAL]; real crew trust flags need a phone GnssLogger log. Crew C2's spoofing failure
   is **simulated** [`provenance.osnma_spoof_demo`].
4. **Village Resilience Node.** Node server + simulator built (`node/`); Teltonika integration documented
   (`docs/NODE.md`), **hardware test pending**. The pipeline can let a live (non-simulated) node on battery set
   the battery time of nearby masts; no live node fed this run.
5. **Last-mile warning.** `29` at-risk villages get a Lithuanian/English alert (Code Red or Code Yellow by the chance of losing 112 within
   12 h) with the expected crew arrival time, or the nearest help point where no crew can arrive in time,
   [`provenance.ewss_alerts`]. Each alert is also encoded as a 122-bit message following the field layout of the
   published Galileo EWSS Common Alert Message Format (CAMF Issue 1.2, March 2026,
   https://www.gsc-europa.eu/sites/default/files/sites/all/files/EWSS-CAMF_in_force.pdf). This is a structured
   draft: the provider ID and library version are placeholders, and there is no official test message to check
   it against. EWSS is not operational [F10], so the broadcast is simulated [`provenance.ewss_camf`]. Free
   Lithuanian text cannot be encoded, only CAMF instruction codes.

**Headline (model output, INFERRED, not validated against observed outages).** Without action, the model
expects **1,582** people without 112 at the peak, `T+16 h` after onset [`peak_people_without_112.no_plan`].
Crews delivering generators to 25 masts cut that peak to **263** [`peak_people_without_112.plan`] under
realistic assumptions: generators refuelled, 20 % generator failure, crews leave at T+2 h, travel time ×1.5,
OSNMA-failed crew not counted [`plan_assumptions`]. Across the 300 runs the plan peak ranges
from **0 to 838** (10th to 90th percentile, model settings fixed) [`headline_intervals`].
The plan avoids **25,736 people-hours** without 112 in the first 36 h [`people_hours_avoided_0_36`].

## EU Space Data and Services Used
| Programme | Asset | Use | Status |
|---|---|---|---|
| Copernicus | Sentinel-1 RTC (IW GRD, terrain-corrected), 15, 21 & 27 Aug 2026 at 20 m (relative orbit 153, `config.py`) | Post-event update (27 Aug): forest-masked VV drop > 3 dB → forest damage signal; road check finds 0 rural road closures inside the district at 20 m | imagery REAL, road blockage INFERRED (none) |
| Copernicus | DEM GLO-30 | Terrain exposure along lines | REAL |
| Copernicus | GHSL population grid (2025) | Settlement population | REAL |
| Copernicus | ERA5 / ERA5-Land | Gusts, soil wetness, storm onset | REAL (via the Open-Meteo archive API) |
| Galileo | OSNMA (Initial Service declared 24 Jul 2025 [F09]) | Crew-position trust | real verification of OSNMAlib's sample recording (PARTIAL); applied to crews for the demo; C2 spoof SIMULATED |
| Galileo | EWSS, CAMF Issue 1.2 (Mar 2026) [F11] | 122-bit CAMF-structured draft per alert (`camf_hex`) | service under development [F10]; encoding draft, broadcast SIMULATED |

APIs/tools: Copernicus Data Space Ecosystem (Copernicus Browser), CDS API, LHMT open API (api.meteo.lt),
OSNMAlib, OpenStreetMap / `osmnx`, GeoPandas, Leaflet, Teltonika RutOS `Data to Server` (documented).

## Users, Market and Business Model (details: `docs/BUSINESS.md`)
- **Users / buyers:** PAGD and municipalities (60 in Lithuania [F15]); operators facing RRT's requirement to
  have resources to maintain and restore communications by mid-2028 [F06]; ESO, which pays compensation
  automatically for outages not restored within 72 h [F08].
- **Revenue (hypotheses, not validated):** resilience audits per district/operator; Storm-Ops licence for
  municipalities/PAGD; Village Resilience Kits. Year 1: grant-funded pilot (EEA civil protection programme
  [F14], ESA BIC Lithuania [F13]).
- **Scale:** the same storm hit Latvia and Estonia [F16]; Finland and Poland are target markets.

## What Is Real and What Is Simulated (from `meta.json.provenance`)
- **Real:** Sentinel-1 imagery, Copernicus DEM, GHSL population, OSM study area, facilities and fire-station
  depots, Copernicus ERA5 wind and storm onset, ERA5-Land soil moisture.
- **Real grid:** ESO 10 kV lines and feeders (used with ESO's permission; Elektros tinklas: ESO).
- **Partial:** other voltages from OSM, OSM forest, OSM masts (91 modelled, operator unknown), OSNMA (real
  verification of OSNMAlib's sample recording, not a crew device).
- **Inferred:** road blockage forecast, mast coverage (terrain line of sight), Sentinel-1 road
  check (0 rural roads blocked inside the district at 20 m; post-event image), calibration, dispatch effect.
- **Simulated:** `2–12 h` batteries, C2 spoofing alert, crew
  track on the map (OSNMAlib sample status replayed on a demo route), EWSS alerts, CAMF encoding (draft) and broadcast, node telemetry.
- **Not counted:** 7,043 people in 207 villages with no mapped mast that reaches them.
- **Data security:** the demo uses public OSM data and ESO grid data published with ESO's permission; in the pilot, operator and ESO asset data stays
  inside the authority's environment; public outputs are village-level.

**Pilot ask:** one storm-exposed Lithuanian municipality + RRT-facilitated operator mast/battery data.
