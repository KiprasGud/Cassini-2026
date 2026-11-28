# 112 Blackout Forecaster — Submission Summary (max 2 pages)

**Challenge:** 2 — Space-enabled crisis response and civil resilience · **Location:** Kaunas, Lithuania
**Team coordinator:** **TODO (team): name** · **Team & roles:** **TODO (team): name – geospatial/backend · name – frontend · name – GNSS/Galileo · name – business & pitch** (placeholders — do not submit as is)
**Repository:** https://github.com/KiprasGud/Cassini-2026

Sources: every external fact is listed with its URL in `docs/RESEARCH.md` (IDs F01–F16). Model numbers come
from `web/data/meta.json` or the WP06 audit `docs/VALIDATION.md` and are **model output (INFERRED)**, not
observations.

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
1. **Grid failure forecast.** `1,242` ~1 km power-line segments are scored from forest-corridor exposure,
   terrain (Copernicus DEM) and storm timing. Wind is currently a **simulated uniform 28 m/s** gust and soil
   wetness is **not yet used**; ERA5 / ERA5-Land loaders are built (branch `wp/02-environment`, waiting for a
   CDS download), and storm onset is estimated from LHMT station observations on the same branch.
2. **Time-to-silence for every village.** `300` Monte Carlo runs simulate mast battery countdowns for `126`
   masts and `324` settlements (`19,824` people in the model) [meta.json]. Because a phone can place an
   emergency call on another operator's network [F12], a village loses 112 only when *every* covering mast is
   off air. The model is built to be cross-operator, but today **all 126 masts have operator "unknown"** (OSM;
   OpenCelliD import pending).
3. **Resilience dispatch.** Generator crews from `8` OSM fire stations are routed around `86` forest-road
   segments that Sentinel-1 suggests are blocked (INFERRED). Crew positions carry a **Galileo OSNMA** trust
   flag: these flags are **simulated** in the demo until a phone GnssLogger log is processed. Separately, we ran
   OSNMAlib on its bundled Septentrio recording from 2025-12-12 — a real Galileo signal, **not a crew device** —
   and authenticated `11` satellites from `155` subframes with first authenticated fix after `90 s` (branch
   `wp/01-osnma`, `docs/OSNMA.md`).
4. **Village Resilience Node.** Node server + simulator built (`node/`, 25 tests); Teltonika integration
   documented (`docs/NODE.md`), **hardware test pending**. Node telemetry is not yet wired into the forecast.
5. **Last-mile warning.** At-risk villages get a Lithuanian/English alert pointing to the nearest help point,
   in CAMF-like fields; a **CAMF-structured message draft is in progress** (WP07). Galileo EWSS is still under
   development [F10], so **EWSS delivery is simulated**.

**Headline (model output, INFERRED; `docs/VALIDATION.md`).** Without action about **1,200** people
(range 870–1,800; meta.json peak `1,235` at `T+14 h`) are expected to be without 112 at the peak. Eight crews
delivering 24 generators would cut the peak to **about 100** (range 15–600) **provided generators are
refuelled**, avoiding about **18,000 people-hours** without 112 in the first 36 h. Without a refuel round
the peak stays near **1,050**. Not yet validated against observed outages.

## EU Space Data and Services Used
| Programme | Asset | Use | Status |
|---|---|---|---|
| Copernicus | Sentinel-1 IW GRD, 21 & 27 Aug 2026 (relative orbit 153, `config.py`) | Forest-masked VV drop > 3 dB → damage and `86` blocked forest-road segments | imagery REAL, blockage INFERRED |
| Copernicus | DEM GLO-30 | Terrain exposure along lines | REAL |
| Copernicus | GHSL population grid (2025) | Settlement population | REAL |
| Copernicus | ERA5 / ERA5-Land, CLMS Tree Cover Density | Gusts, soil wetness, forest | loaders built, **not yet used** (wind SIMULATED) |
| Galileo | OSNMA (Initial Service declared 24 Jul 2025 [F09]) | Crew-position trust | OSNMAlib sample recording verified; crew flags SIMULATED |
| Galileo | EWSS, CAMF v1.2 (Mar 2026) [F11] | Last-mile warning format | service under development [F10]; delivery SIMULATED |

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
  depots. OSNMAlib verification of its bundled real-signal recording (not a crew device; branch `wp/01-osnma`).
- **Partial:** OSM power lines (`1,007 km`), OSM forest, OSM masts (operator unknown).
- **Inferred:** Sentinel-1 road blockage (`86` segments, not field-validated), dispatch effect.
- **Simulated:** uniform `28 m/s` wind, soil wetness not used, `2–12 h` batteries, crew OSNMA flags (incl. the
  scripted C2 spoofing alert), EWSS alerts and delivery, node telemetry in the demo.
- **Data security:** the demo uses only public OSM data; in the pilot, operator and ESO asset data stays
  inside the authority's environment; public outputs are village-level.

**Pilot ask:** one storm-exposed Lithuanian municipality + RRT-facilitated operator mast/battery data.
