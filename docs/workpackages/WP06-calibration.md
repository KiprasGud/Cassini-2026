# WP06 — Calibration and validation (make the numbers defensible)

**Context.** The model's line-risk slopes are judgement calls; only the intercept (−5.5) is calibrated, so
that ~13 % of masts are off air at peak, matching the national figure for the 22 Aug 2026 storm (~800 of
~6,000 base stations, LRT). The dispatch "plan effect" currently claims peak people without 112 drops from
1,235 to 15 — almost certainly over-optimistic (fuel assumed 36 h, every served mast fully restored).
Judges will attack exactly these numbers.

**You own:** `blackout/calibrate.py` (new), `validation/**` (new), `tests/test_calibrate.py`,
`tests/fixtures/wp06/**`, `docs/VALIDATION.md`, `docs/handoff/WP06.md`.
**Read only:** everything else (`config.py`, `blackout/model.py`, `run_pipeline.py`, `web/data/*`).
You may *import* and call model functions; you may not edit them.

## Contract C06
Write `data/processed/calibration.json` (schema in CONTRACTS.md). WP00 applies keys present.

## M1 (Sat 20:00)
1. Plan-effect audit: reproduce the 1,235 → 15 result, list the assumptions that drive it (fuel, set-up
   time, crews per depot, generator covers whole mast), and run variants (fuel 12/24/36 h, 1 vs 2 crews,
   50 % generator failure). Report a **range** in `docs/VALIDATION.md` and propose defaults in calibration.json.
2. Sanity tests (`tests/test_calibrate.py`): monotonicity (more forest/gust → higher p_fail), peak share of
   masts off air within 5–30 % for the intercept range, deterministic with fixed seed.

## M2 (Tue 12:00)
- `validation/events.csv`: villages/areas reported without mobile signal or power after 22 Aug 2026 (LRT,
  15min, Delfi, ESO, municipality posts) with URL and date. Compare against model ranking (hit rate in the
  top-N villages). Be explicit when evidence is thin.
- Sensitivity table: ±50 % on each slope, battery range, restoration median → effect on peak.

## M3 — calibration on a second storm/district if WP00 sets one up; one-page "model card".

**Acceptance:** every headline number in the pitch has a range and a source in `docs/VALIDATION.md`.
