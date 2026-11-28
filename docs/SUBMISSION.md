# 112 Blackout Forecaster — Submission Summary (max 2 pages)

**Challenge:** 2 — Space-enabled crisis response and civil resilience · **Location:** Kaunas, Lithuania
**Team coordinator:** _name_ · **Team & roles:** _name – geospatial/backend · name – frontend · name – GNSS/Galileo · name – business & pitch_
**Repository:** https://github.com/KiprasGud/Cassini-2026

## Problem
On 22 August 2026 Cyclone Priska cut power to more than 268,000 electricity customers in Lithuania (https://www.alfa.lt/) and took roughly 800 of ~6,000 mobile base stations off the grid (LRT reporting, https://www.lrt.lt/). Backup batteries last 2–12 hours. Once they drain, residents in affected rural parishes lose mobile connectivity and **112 emergency calling**. Each mobile operator sees only its own towers, and ESO sees only its power lines. **Nobody can tell municipal crisis teams which communities will lose 112 next, or which generator deployment saves the most people.**

## Solution
A forecasting, dispatch, and last-mile warning platform for civil protection (PAGD, municipalities), the regulator (RRT), and operators:
1. **Grid failure forecast:** ~1 km power line segments (`1,242` segments in Varėna) are scored from forest corridor exposure, terrain (Copernicus DEM), soil wetness, and storm wind gusts.
2. **Cross-operator time-to-silence:** `300` Monte Carlo runs (`0–48 h`) simulate mast battery countdowns across `126` masts and `324` settlements (`19,824` residents in model). Under EU 112 rules, a village loses 112 only when *every* covering mast of *any* operator goes off air.
3. **Resilience dispatch & Village Nodes:** Mobile generators are routed from `8` OSM fire stations around Sentinel-1 road blocks, paired with **Teltonika-ready Village Resilience Nodes** (`node/server.py`, `node/device.py`) that stream live mains-loss and battery telemetry. Crew positions carry **Galileo OSNMA** verification (`osnma/run_osnma.py` verified via OSNMAlib on Septentrio SBF: `155` subframes, `11` authenticated satellites, `90 s` TTFAF).
4. **Last-mile satellite warning:** At-risk settlements receive **Galileo EWSS** alerts encoded into 122-bit **CAMF** hex payloads (`blackout/ewss.py`) with pre-indexed Lithuanian/English guidance pointing to the nearest safe hub.

**Demo highlights (`web/data/meta.json`):** Unmitigated peak reaches **1,235** people without 112 at `T+14 h`. Audited dispatch scenarios (WP06) show peak outage dropping across an operational range of **111–1,794** (`~851` under realistic 24 h fuel / 85% reliability vs `15` under ideal 36 h / 100% assumptions).

## EU Space Data and Services Used
| Programme | Asset | Use |
|---|---|---|
| Copernicus | Sentinel-1 IW GRD, 21 & 27 Aug 2026 (orbit 153) | Forest-masked VV drop (>3 dB) damage & blocked forest roads (`86` segments) |
| Copernicus | Copernicus DEM GLO-30 | Terrain exposure along power lines |
| Copernicus | GHSL population grid (2025) | Settlement-level population (`19,812` assigned) |
| Copernicus | ERA5 / ERA5-Land & CLMS (adapters ready) | Storm gusts, soil wetness, Tree Cover Density (fallback simulated where not yet downloaded) |
| Galileo | OSNMA (operational since 24 Jul 2025) | Real OSNMAlib authentication (`155` subframes, `11` sats, TTFAF `90 s`); scripted C2 spoof alert in demo |
| Galileo | EWSS / CAMF v1.2 format | 122-bit binary CAMF hex encoding (`blackout/ewss.py`, labelled simulated — service under development) |

APIs/tools: Copernicus Data Space Ecosystem (CDSE / Copernicus Browser), CDS API, OSNMAlib, OpenStreetMap/`osmnx`, GeoPandas, Leaflet, Teltonika RutOS (`Data to Server` / `Event Juggler`).

## Users, Market and Business Model
- **Buyers & operators:** Mobile operators (resilience audits toward RRT mid-2028 targets), ESO (reducing >72 h automatic compensation), PAGD & municipalities (storm-ops SaaS + Teltonika resilience kits).
- **Revenue model (hypotheses):** (1) District/operator resilience audits; (2) Storm-Ops municipal/national SaaS licence; (3) Village Resilience Kits (Teltonika RUT956 + 12 V LiFePO4 DC-UPS + monitoring). Year 1 targets grant-funded pilots (EEA/Norway Civil Protection Programme, ESA BIC Lithuania).
- **Scale:** Same storm → grid → 112 failure chain affects Latvia, Estonia, Finland, Poland, and Sweden.

## What Is Real and What Is Simulated (Full Transparency)
- **Real:** Sentinel-1 change, DEM, GHSL population, OSM study boundary/facilities/depots, OSNMAlib `--sample` run (`155` subframes, `11` sats).
- **Partial:** Power lines (`1,007 km` OSM), OSM forest polygons, OSM masts (operators unknown until OpenCelliD/RRT added).
- **Inferred:** Sentinel-1 forest road blockage (`86` segments), generator dispatch effect (audited range reported).
- **Simulated:** Uniform fallback `28 m/s` wind (`ERA5` adapter ready), `2–12 h` mast batteries (replaceable live by Teltonika/local `node/` telemetry), crew C2 spoof replay, and Galileo EWSS broadcast delivery.

**Pilot ask:** One storm-exposed Lithuanian municipality + RRT-facilitated operator mast/battery data exchange.
