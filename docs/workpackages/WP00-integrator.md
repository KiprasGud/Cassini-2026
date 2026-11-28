# WP00 — Integrator & QA

**Context.** 112 Blackout Forecaster: forecasts which Lithuanian villages lose mobile coverage (and 112) after
storm power outages, dispatches generator crews, warns via Galileo EWSS. Ten other work packages build
modules in parallel against `docs/CONTRACTS.md`; you are the only one who wires them together.

**You own:** `run_pipeline.py`, `config.py`, `blackout/sources.py`, `blackout/model.py`, `blackout/dispatch.py`,
`blackout/alerts.py`, `requirements.txt`, `README.md`, `AGENTS.md`, `CLAUDE.md`, `docs/PLAN.md`,
`docs/CONTRACTS.md`, `docs/MODEL.md`, `docs/DATA.md`, `docs/TEAM_TODO.md`, `docs/handoff/README.md`,
`.github/**`, `tests/test_pipeline.py`, `tests/conftest.py`, `tests/fixtures/wp00/**`, `web/data/**`,
`data/raw/osm/**`, `data/raw/dem/**`, `data/raw/ghsl/**`.

## M1 (Sat 28 Nov, by 20:00)
1. 09:00 commit the current working tree as baseline, tag `baseline-v1`, push. Announce: "branch from baseline-v1".
2. Add `.github/workflows/ci.yml`: Python 3.12, `pip install -r requirements.txt`, `pytest -q`.
3. `tests/test_pipeline.py`: smoke test that `run_pipeline.main()` runs on a tiny fixture area (create
   `tests/fixtures/wp00/` with ~5 villages, ~3 masts, a few segments, a 20-node road graph) and writes
   `meta.json` with the C09 keys.
4. `scripts`-free ownership check: in CI, fail a PR if it changes files outside the owner list in
   `docs/PLAN.md §2` for the WP named in the branch (`wp/<xx>-*`).
5. Merge windows 13:30 and 20:00: for each PR read `docs/handoff/WPxx.md`, wire the module behind
   "use it if it returns non-None", re-run `python run_pipeline.py`, commit `web/data/`, update the status
   table in `docs/TEAM_TODO.md` (WP, merged?, layer status REAL/PARTIAL/SIMULATED).

## Wiring guide (what each WP will hand you)
| WP | Wire into | Fallback |
|---|---|---|
| WP01 | nothing — `dispatch.osnma_crew_status` already reads `osnma_status.json`; also export `osnma_track.geojson` to web | simulated flags |
| WP02 | `storm_forcing()` replaces `sources.wind/soil_wetness`; `forest_fraction()` replaces `sources.forest_exposure`; `storm_onset_utc()` → `config.STORM_START_UTC` | current functions |
| WP03 | `load_masts()` replaces `sources.masts()` before `_finish_masts`; `coverage_matrix()` replaces radius rule in `model.village_silence` | current |
| WP04 | `grid.feeders()` replaces `model.map_masts_to_feeders` lists where non-empty | k-nearest |
| WP05 | same function names; just re-run | — |
| WP06 | apply keys of `data/processed/calibration.json` over `config` at startup | config values |
| WP07 | add `camf_hex = ewss.encode_camf(alert)` to each alert | no field |
| WP08 | masts within 300 m of a node take `battery_h` from node `battery_pct`; export `nodes.json` to web | simulated battery |

## M2 (Tue 1 Dec 12:00) — all contracts wired; fuel limit + calibration applied; tag `demoday-v1`.
## M3 (Sat 5 Dec) — config profiles for a second district (`config_<district>.py` or CLI flag), Dockerfile, release notes.

**Acceptance:** CI green on `main`; `python run_pipeline.py` < 2 min; every layer in `meta.json.provenance`
has an honest status; README "what is real" table matches `meta.json`.
