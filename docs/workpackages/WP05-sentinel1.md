# WP05 — Sentinel-1 change detection (windthrow and blocked roads)

**Context.** Sentinel-1 VV backscatter before (21 Aug 2026, S1D) and after (27 Aug 2026, S1C) the storm,
relative orbit 153 descending, is committed in `data/raw/s1/pre.tif`, `post.tif` (Copernicus Browser export,
~70 m pixels, single band, same grid). `blackout/s1_change.py` flags forest pixels whose VV drops > 3 dB and
marks forest roads with adjacent change as blocked (193 roads in the current run). 70 m is coarse and there
is no validation — a judge can call the blocked roads noise.

**You own:** `blackout/s1_change.py`, `download/get_s1.py`, `data/raw/s1/**`, `tests/test_s1.py`,
`tests/fixtures/wp05/**`, `docs/S1_VALIDATION.md`, `docs/handoff/WP05.md`.
**Read only:** `config.py`, `blackout/sources.py`, `data/raw/osm/forest.gpkg`, `data/raw/osm/roads.graphml`.
Keep every function signature in contract C05 unchanged.

## M1 (Sat 20:00)
1. Higher resolution: export pre/post again at ~20 m over **only the municipality** (≤ 2500 px per side:
   either Copernicus Browser "Analytical → CUSTOM resolution" or `download/get_s1.py` with CDSE OAuth
   credentials). Same orbit/dates; confirm identical grids. Keep files < 25 MB each.
2. Add a third acquisition from the same orbit before the storm (e.g. 15 Aug 2026) and flag only pixels that
   are stable pre1↔pre2 but drop pre2→post — this removes much of the natural variability.
3. `validation_report()` → `data/processed/s1_validation.json`: changed-pixel counts, share in forest,
   false-positive estimate on non-storm pairs (pre1↔pre2).
4. Tests on a synthetic 50×50 raster pair.

## M2 (Tue 12:00)
- Visual validation: 20 random "blocked" roads checked against optical Sentinel-2 L2A (cloud-free scene after
  27 Aug if one exists) — record outcomes in `docs/S1_VALIDATION.md` with scene IDs.
- Tune threshold/neighbourhood so precision on that sample is reported honestly.

## M3 — `get_s1.py --latest` fetches the newest pass after any date for operational use.

**Acceptance:** documented resolution, dates, orbit, threshold and measured false-positive rate; pipeline
runs unchanged.
