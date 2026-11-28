# 112 Blackout Forecaster — submission summary (draft, max 2 pages)

**Challenge:** 2 — Space-enabled crisis response and civil resilience · **Location:** Kaunas, Lithuania
**Team coordinator:** _name_ · **Team & roles:** _name – geospatial/backend · name – frontend · name – GNSS/Galileo · name – business & pitch_
**Repository:** https://github.com/KiprasGud/Cassini-2026

## Problem
On 22 August 2026 a storm cut power to more than 268,000 customers in Lithuania (cost ≈ €17 M) and took about
800 of ~6,000 mobile base stations off the grid. Their backup batteries last 2–12 hours. When they run out, people
in that area cannot call 112, receive cell-broadcast alerts or reach anyone — often elderly residents of forested
rural areas, exactly where lines fall first. Each mobile operator sees only its own network; the grid operator
sees only its lines. **Nobody can say which communities will go silent next, or where the next generator should
go.** Operators are spending €39 M on resilience against a regulator (RRT) target for mid-2028.

## Solution
A forecasting and dispatch tool for civil protection (PAGD, municipalities) and the regulator (RRT):
1. **Grid failure forecast** — every ~1 km of power line is scored from forest exposure, terrain, soil wetness and
   storm gusts (Copernicus).
2. **Time-to-silence** — mast battery countdowns are simulated (300 Monte Carlo runs) and combined across
   operators: a village loses 112 only when *every* mast covering it is off air (EU 112 calls use any network).
3. **Dispatch** — generators and comms kits go first where most people are about to go silent, on roads that
   Sentinel-1 shows are still open, with **Galileo OSNMA**-authenticated crew positions (GNSS spoofing is
   documented daily near Kaliningrad and Belarus).
4. **Last-mile warning** — villages about to go silent get a **Galileo EWSS** message naming the nearest help
   point; EWSS is broadcast from satellites, so it works when masts are dead.

Demo: the 22 Aug 2026 storm replayed over Varėna district — a timeline slider shows villages turning red as
batteries die, a ranked list of who goes silent first, and a crew dispatch plan.

## EU space data and services used
| Programme | Asset | Use |
|---|---|---|
| Copernicus | Sentinel-1 IW GRD, 21 & 27 Aug 2026 (orbit 153) | storm damage and blocked roads (change detection) |
| Copernicus | Copernicus DEM GLO-30 | terrain exposure |
| Copernicus | GHSL population grid (Copernicus EMS) | people per village |
| Copernicus | ERA5 / ERA5-Land; CLMS Tree Cover Density | storm gusts, soil wetness; forest along lines (where downloaded) |
| Galileo | OSNMA (operational since 24 July 2025) | authenticated crew positions — integration via OSNMAlib built; trust flags in the demo are simulated until a recorded Galileo log is processed |
| Galileo | EWSS + CAMF message format | satellite warning when masts are down — simulated (service not yet operational) |

APIs/tools: Copernicus Data Space Ecosystem (Copernicus Browser, catalogue OData API, Sentinel Hub), CDS API,
OSNMAlib, OpenStreetMap/osmnx, GeoPandas, Leaflet. _Hardware (if lent): Teltonika router as a village resilience node._

## Users, market and business model
- **Who pays first:** mobile operators (resilience audits against the RRT 2028 target), ESO (automatic outage
  compensation > 72 h, €5–6 M after one storm). **Who mandates:** RRT. **Who operates:** PAGD and municipalities
  (€6 M evacuation-preparedness funding to 56 municipalities in 2026).
- **Revenue:** (1) resilience audits per operator or municipality; (2) Storm-Ops SaaS — national licence plus
  municipal seats; (3) Village Resilience Kits with Teltonika (router + battery + satellite backup) with a
  monitoring fee. Prices are hypotheses to validate; year 1 is a grant-funded pilot (EEA/Norway civil-protection
  programme, ESA BIC Lithuania).
- **Why us / moat:** cross-operator view nobody else has an incentive to build; regulator-backed data sharing;
  early integration of Galileo OSNMA and EWSS.
- **Scale:** the same storm → grid → telecom failure chain exists in Latvia, Estonia, Finland, Poland and Sweden.

## What is real and what is simulated (we label every layer in the app)
Real: Sentinel-1 change, DEM, population, OSM grid/roads/settlements.
Partial: power lines and mast sites (OSM / crowdsourced) — exact data belongs to operators and ESO.
Simulated: battery autonomy (from the published 2–12 h range), OSNMA crew trust flags (until a recorded
Galileo log is processed with OSNMAlib) and EWSS delivery.
**Pilot ask:** one storm-exposed municipality + RRT-facilitated access to operator mast data.
