# Implementation plan — 112 Blackout Forecaster

**Goal:** win the Kaunas edition of the 12th CASSINI Hackathon (Taikai submission Sun 29 Nov 14:30, closes 15:00), win the EU
Demo Day (Wed 2 Dec), then be pilot-ready for one Lithuanian municipality.

**How the work is organised:** 10 parallel work packages (WP01–WP10) plus one integrator (WP00). Each WP
owns its files exclusively, builds against `docs/CONTRACTS.md`, and talks to others only through hand-off
notes. Agents never need to know what the other agents are doing. Start with `AGENTS.md`.

## 1. Where we are (baseline, 28 Nov 2026 01:30)
Working end-to-end on real Varėna data (`python run_pipeline.py` → `web/index.html`):

| Layer | Status | Weakness |
|---|---|---|
| Power lines (OSM, 1,007 km) | PARTIAL | rural low-voltage lines missing; no feeder topology |
| Forest (OSM polygons) | PARTIAL | not Copernicus; replace with CLMS Tree Cover Density |
| Storm wind / soil | **SIMULATED** | uniform 28 m/s, invented W→E front, onset time assumed |
| DEM, GHSL population, study area | REAL | — |
| Sentinel-1 change 21 vs 27 Aug (orbit 153) | REAL | ~70 m browser export; forest-masked; not field-validated |
| Masts (126 from OSM) | PARTIAL | operator unknown → the cross-operator story is invisible |
| Battery autonomy | SIMULATED | uniform 2–12 h |
| Road blockage | INFERRED | from S1 at 70 m; unvalidated |
| Dispatch + plan effect | INFERRED | peak 1,235 → 15 people without 112 with the plan looks too good (fuel 36 h, every served mast fully fixed) |
| **Galileo OSNMA** | **SIMULATED** | OSNMAlib wrapper written but never run — **mandatory Galileo use is not yet real** |
| Galileo EWSS warnings | SIMULATED | CAMF-like JSON, not bit-encoded |
| Tests / CI | CI + pipeline smoke test on `wp/00-integrator` (28 Nov) | download scripts for ERA5, OpenCelliD and Sentinel Hub API never run end-to-end |

## 2. Work packages and file ownership

| WP | Name | Owns (exclusive) | Brief |
|---|---|---|---|
| WP00 | Integrator & QA | `run_pipeline.py`, `config.py`, `blackout/sources.py`, `blackout/model.py`, `blackout/dispatch.py`, `blackout/alerts.py`, `requirements.txt`, `README.md`, `docs/PLAN.md`, `docs/CONTRACTS.md`, `docs/MODEL.md`, `docs/DATA.md`, `docs/TEAM_TODO.md`, `AGENTS.md`, `CLAUDE.md`, `.github/**`, `tests/test_pipeline.py`, `tests/test_web_data.py`, `tests/ui_smoke.mjs`, `tests/conftest.py`, `web/data/**`, `data/raw/osm`, `data/raw/dem`, `data/raw/ghsl`, `data/raw/era5/lhmt_obs.json` (committed for WP02), `download/get_fire_stations.py`, `data/raw/fire/**` | [WP00](workpackages/WP00-integrator.md) |
| WP01 | Galileo OSNMA | `osnma/**`, `data/raw/gnss/**`, `tests/test_osnma.py`, `tests/fixtures/wp01/**`, `docs/OSNMA.md` | [WP01](workpackages/WP01-galileo-osnma.md) |
| WP02 | Environment (ERA5, CLMS forest, storm onset) | `download/get_era5.py`, `download/get_landcover.py`, `blackout/environment.py`, `download/get_vmt.py`, `data/raw/vmt/**`, `data/raw/era5/**`, `data/raw/clms/**`, `tests/test_environment.py`, `tests/fixtures/wp02/**`, `docs/ENVIRONMENT.md` | [WP02](workpackages/WP02-environment.md) |
| WP03 | Masts, operators, coverage | `download/get_cells.py`, `blackout/masts.py`, `data/raw/cells/**`, `tests/test_masts.py`, `tests/fixtures/wp03/**`, `docs/MASTS.md` | [WP03](workpackages/WP03-masts.md) |
| WP04 | Grid topology | `blackout/grid.py`, `download/get_grid.py`, `data/raw/grid/**`, `tests/test_grid.py`, `tests/fixtures/wp04/**`, `docs/GRID.md` | [WP04](workpackages/WP04-grid.md) |
| WP05 | Sentinel-1 change detection | `blackout/s1_change.py`, `download/get_s1.py`, `data/raw/s1/**`, `tests/test_s1.py`, `tests/fixtures/wp05/**`, `docs/S1_VALIDATION.md` | [WP05](workpackages/WP05-sentinel1.md) |
| WP06 | Calibration & validation | `blackout/calibrate.py`, `download/get_pagd.py`, `data/raw/pagd/**`, `data/raw/eso_outages/**`, `validation/**`, `tests/test_calibrate.py`, `tests/fixtures/wp06/**`, `docs/VALIDATION.md` | [WP06](workpackages/WP06-calibration.md) |
| WP07 | Galileo EWSS / CAMF | `blackout/ewss.py`, `tests/test_ewss.py`, `tests/fixtures/wp07/**`, `docs/EWSS.md` | [WP07](workpackages/WP07-ewss.md) |
| WP08 | Village resilience node (Teltonika) | `node/**`, `tests/test_node.py`, `docs/NODE.md` | [WP08](workpackages/WP08-node.md) |
| WP09 | Web map & report | `web/index.html`, `web/assets/**`, `web/report.html` (not `web/data`) | [WP09](workpackages/WP09-frontend.md) |
| WP10 | Business, pitch, submission | `docs/SUBMISSION.md`, `docs/PITCH.md`, `docs/BUSINESS.md`, `docs/RESEARCH.md`, `pitch/**` | [WP10](workpackages/WP10-business.md) |
| WP11 | Road blockage forecast | `blackout/roads.py`, `tests/test_roads.py`, `tests/fixtures/wp11/**`, `docs/ROADS.md` | [PLAN_V2 §D](PLAN_V2.md) |

Everyone also owns `docs/handoff/WPxx.md` for their own number. Anything not in this table belongs to WP00.

## 3. Dependencies (why parallel work is safe)
No WP needs another WP's code to finish its own milestones: every module has a documented fallback and its
own fixtures. Integration happens only in WP00. The table shows who **benefits** later, not who waits.

| Produces → | Consumed by (via WP00) |
|---|---|
| WP01 OSNMA status/track | dispatch trust flags, WP09 crew icons |
| WP02 storm forcing, forest | model line risk, WP05 forest mask, WP06 calibration |
| WP03 masts + coverage | model coverage, WP09 operator colours |
| WP04 feeders | model grid loss |
| WP05 change raster | blocked roads, damage confirmation, WP06 validation |
| WP06 calibration.json | model parameters |
| WP07 CAMF encoder | alerts.json `camf_hex`, WP09 alert panel |
| WP08 nodes.json | battery state for nodes' masts, WP09 node layer |
| WP09 web | demo |
| WP10 docs | submission, pitch |

## 4. Timeline

### Day 1 — Sat 28 Nov (hackathon) — Wave 1, milestone **M1 "real Galileo + real storm"**
| Time | What |
|---|---|
| 09:00 | WP00 commits the baseline (§1), tags `baseline-v1`. All WPs branch from it. |
| 09:00–13:30 | All WPs on M1 (see briefs). Mentoring 11:30–13:30: WP10 asks RRT/Teltonika the questions in its brief. |
| 13:30 | **Merge window 1** — WP00 merges PRs that pass tests; re-runs pipeline; pushes `web/data`. |
| 14:00–19:30 | M1 continues. |
| 20:00 | **Merge window 2** — WP00 integrates everything ready; posts the status table in `docs/TEAM_TODO.md`. |

### Day 2 — Sun 29 Nov (hackathon) — **feature freeze 11:00, submission 14:30**
| Time | What |
|---|---|
| 08:00–10:30 | Only fixes for M1 items; **merge window 3** at 10:30. |
| 11:00 | **Freeze.** WP00 tags `submission-v1`. Only WP10 (docs) and WP09 (visual fixes, via WP00) after this. |
| 11:00–13:30 | WP10: 2-page summary, video recording with WP09 driving the demo. |
| 14:30 | WP10 submits on Taikai (Kaunas tag, Challenge 2). 15:05 pitch. |

### Day 3 — Mon 30 Nov — Wave 2, milestone **M2 "Demo Day quality"** (only if Kaunas winner; otherwise pilot track)
All WPs on M2. Merge windows 13:00 and 19:00.

### Day 4 — Tue 1 Dec — integration and rehearsal
Merge window 12:00 → freeze 16:00 (`demoday-v1`). 3-minute pitch rehearsals (WP10 + WP09). Backup video.

### Day 5 — Wed 2 Dec — EU Demo Day (online, 3-min pitch + Q&A)

### Days 6–8 — Thu 3 – Sat 5 Dec — Wave 3, milestone **M3 "pilot-ready"**
Second district run (e.g. Ignalina or Šalčininkai) to prove it generalises, calibration report, CI, Docker,
one-page pilot proposal for RRT/PAGD. Merge windows daily 13:00.

## 5. Milestones by work package (summary — details in briefs)
| WP | M1 (Sat 20:00) | M2 (Tue 12:00) | M3 (Sat 5 Dec) |
|---|---|---|---|
| WP00 | baseline commit, CI with pytest, merges, real-data run | wire C01–C08, calibration applied | 2nd district, Docker, release |
| WP01 | real OSNMA result (`--sample` + phone log) | per-epoch track geojson, spoofing replay | live Galmon mode, crew app stub |
| WP02 | ERA5 gusts + onset time real | CLMS tree cover replaces OSM forest | soil + snow/ice-load extension |
| WP03 | masts with operators (OpenCelliD) | DEM line-of-sight coverage | operator coverage validation vs RRT maps |
| WP04 | substation→feeder graph from OSM | missing-LV inference, topology QA | ESO-format importer stub |
| WP05 | higher-res S1 (20 m) export + validation sample | multi-date baseline, false-positive rate | automatic latest-pass fetch |
| WP06 | sanity checks, plan-effect audit (fuel, 1,235→15) | backtest vs reported outages/news | sensitivity report, docs/VALIDATION.md |
| WP07 | CAMF field table + encoder/decoder | test vectors from GSC spec | multilingual templates, receiver demo |
| WP08 | node simulator + POST server | Teltonika device or Pi posting live | install guide, kit BOM + price |
| WP09 | UI polish for pitch, operator colours ready | report page (PDF), node + OSNMA layers | accessibility, LT language toggle |
| WP10 | 2-page summary, pitch script, mentor Q&A | Demo Day deck, market sizing | pilot proposal, grant application outline |

## 6. Merge process (WP00)
1. PR must: touch only owned files (WP00 rejects otherwise), pass `pytest`, include hand-off note.
2. WP00 merges in the window, wires the module per the hand-off note, runs `python run_pipeline.py`,
   commits regenerated `web/data/`, updates the status table in `docs/TEAM_TODO.md`.
3. If a PR breaks the pipeline it is reverted, not fixed by WP00; the owner gets the error in the PR.

## 7. Risks
| Risk | Mitigation |
|---|---|
| OSNMA fails on phone logs | `--sample` (OSNMAlib's real recording) still gives a real verification; say so honestly |
| Overpass/CDS/CDSE slow or down | data committed area-cropped; every module has fallbacks |
| Plan effect over-claims | WP06 audits it before Demo Day; show a range, not one number |
| "Too security-sensitive" rule (§8.8) | village-level outputs only; exact asset layers stay internal |
| Two agents edit the same file | ownership table + WP00 rejects PRs touching foreign files |
