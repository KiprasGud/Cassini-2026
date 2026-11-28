# Validation — how far to trust the headline numbers (WP06)

## Line-risk slopes fitted on PAGD incidents (PLAN_V2 E6, 28 Nov 2026)

**Target.** PAGD's open incident log (data.gov.lt 2793, CC BY 4.0) has 611 "Gamtiniai pavojai" (natural
hazard) call-outs on 22 Aug 2026 and 278 on 23 Aug, each tagged with its municipality
(`python download/get_pagd.py` writes `data/processed/pagd_storm_by_municipality.csv`). This is the best open
per-municipality storm-damage signal; ESO's own split per municipality would replace it when available
(`data/raw/eso_outages/*.csv`, read by `validation/pagd_check.py`).

**Method** (`python -m blackout.calibrate fit`). Inputs are the national run's per-segment covariates (forest,
ERA5 gust − 20, soil z, elevation z, ESO age and forest-list flags) for the 53 non-city municipalities. City
municipalities are left out because their call-outs are mostly trees on cars and roofs. The model is
incidents_m ~ Poisson(k · Σ_s w_s · exp(β·x_s)), where w = length/1 km × voltage factor. Slopes are constrained
to β ≥ 0 and pulled towards the earlier judgement values with a ridge penalty of 1. Validation is 5-fold
cross-validation **by municipality**, comparing these fitted slopes with the judgement slopes (each with its
own fitted scale k).

| | judgement slopes | fitted slopes |
|---|---|---|
| forest | 3.0 | **1.122** |
| gust (per m/s above 20) | 0.20 | **0.143** |
| soil, elevation, ESO age, ESO forest list | 0.6, 0.25, 0.3, 0.5 | **0** (no detectable effect) |
| CV Poisson deviance (53 municipalities) | 630.5 | **504.7** |
| CV Spearman with PAGD incidents | 0.11 | **0.23** |

The fitted slopes beat the judgement slopes out of sample, so they are the model defaults
(`model.RISK_SLOPES`, `validation/line_risk_fit.json`). The intercept was then reset so that the national peak
share of masts off air stays at the LRT figure: **−5.46 gives 12.6 %** of 1,122 OSM masts (target 13 % ± 2 %).

**After the refit** (`python validation/pagd_check.py`, all 60 municipalities, `validation/pagd_check.csv`):
- Spearman correlation of expected failed line segments with PAGD natural incidents: 0.34.
- The same for the peak number of people without 112: 0.20.
- Poisson deviance: 784 for incidents ~ expected failures, against 961 for incidents ~ population.

**Limits.** PAGD call-outs are a proxy for line damage (all natural-hazard call-outs, not only trees on lines),
and 53 municipalities and one storm are few data points. Soil and terrain may matter but cannot be resolved from
this data. No second storm has been backtested yet: the July 2024 storm needs national ESO outage numbers per
municipality.

## Village outage backtest status (#90)

`python -m validation.backtest` reads explicit sourced village-level **mobile silence** observations from
`validation/observed_mobile_outages.csv` and compares them with `web/data/villages.geojson`'s
`p_silent_24h`. Required columns are `village_id,observed_silence,evidence_type,source_url`;
`observed_silence` must be 0 or 1 and `evidence_type` must be `mobile_silence`. Optional `observed_rank`
permits a Spearman comparison (smaller rank means more severe). Unreported villages are not negatives, and
a power outage alone is not evidence of a mobile outage. A different source file, villages file or threshold
can be selected with `--observations`, `--villages`, and `--threshold`.

No suitable sourced observations are included yet. The command reports that fact and calculates no metrics;
the 22 August event has **not** been backtested. Do not interpret the synthetic unit test as observed accuracy.

Status: M1 (plan-effect audit + sanity tests). Reproduce everything with
`python -m blackout.calibrate` (≈30 s; set `CASSINI_RAW=<path>/data/raw` when running from a worktree).
Raw table: [`validation/plan_audit.csv`](../validation/plan_audit.csv). Contract output:
`data/processed/calibration.json`.

All numbers below are **model output (INFERRED)** on the Varėna district run: 126 OSM masts (operator
unknown, 5 km coverage each, PARTIAL), 324 settlements / 19,824 people (GHSL, REAL), OSM power lines
(PARTIAL), **uniform simulated gust 28 m/s (ERA5 not yet downloaded)**, simulated batteries 2–12 h,
Sentinel-1 road blockage (REAL imagery, inferred blockage), 300 Monte Carlo runs. None of it is
validated against observed outages yet (that is M2).

## 1. Recommended honest headline

> In our Varėna model run, about **1,200 people** (range 870–1,800) are expected to be without 112 at the
> peak, ~14 h after storm onset. Eight fire-station crews delivering 24 generators to the masts our model
> picks would cut that peak to **about 100** (range 15–600) **provided the generators are kept fuelled**,
> avoiding about **18,000 people-hours without 112** in the first 36 h. Without a refuel round, 12-hour
> tanks run dry right at the peak and most of the peak benefit is lost.

Do **not** use "1,235 → 15" on its own: it assumes generators never run out of fuel and never fail,
and that crews drive out 1 h after storm onset, during the gust front.

## 2. Range table (peak expected people without 112, hours 0–36)

No-plan peak is 1,235 in every row (same storm simulation); only the plan side changes. The dispatch is
re-optimised for each variant (fewer generators or slower roads change which masts are chosen).

| Variant | Peak with plan | People-hours avoided (0–36 h) | People kept connected | Masts served (late) | Arrivals |
|---|---:|---:|---:|---:|---|
| **As shipped** (fuel ∞, 3 gens/crew, mobilise 1 h, no failures) | **15** | 19,770 | 1,354 | 24 (0) | 1.7–4.6 h |
| Fuel 24 h, no refuel | 600 | 14,647 | 709 | 24 (0) | 1.7–4.6 h |
| Fuel 12 h, no refuel | 1,126 | 3,727 | 174 | 24 (0) | 1.7–4.6 h |
| Fuel 8 h, no refuel | 1,229 | 560 | 17 | 24 (0) | 1.7–4.6 h |
| 1 generator per crew | 228 | 16,085 | 1,094 | 8 (0) | 1.7–2.4 h |
| 2 crews per depot | 1 | 20,003 | 1,369 | 33 (0) | 1.5–3.1 h |
| Mobilise 2 h | 27 | 19,593 | 1,328 | 24 (1) | 2.7–5.2 h |
| Mobilise 4 h (after the gust front) | 71 | 19,578 | 1,285 | 24 (7) | 4.5–7.3 h |
| Travel time ×1.5 (debris) | 22 | 19,615 | 1,343 | 24 (0) | 1.8–5.1 h |
| Generator failure 20 % | 85 | 18,451 | 1,269 | 24 (0) | 1.7–4.6 h |
| Generator failure 50 % | 327 | 14,218 | 989 | 24 (0) | 1.7–4.6 h |
| **Realistic + refuel round** (mob 2 h, ×1.5, fail 20 %) | **101** | **18,104** | **1,239** | 24 (1) | 2.8–6.2 h |
| Realistic, fuel 24 h, no refuel, fail 10 % | 563 | 14,700 | 715 | 24 (1) | 2.8–6.2 h |
| Realistic, fuel 12 h, no refuel, fail 20 % | 1,048 | 4,453 | 197 | 24 (1) | 2.8–6.2 h |
| Conservative: 1 gen/crew, fuel 12 h, fail 20 % | 1,131 | 3,244 | 137 | 8 (0) | 2.8–3.8 h |
| Conservative: 1 gen/crew, fuel 8 h, fail 50 % | 1,229 | 34 | 4 | 8 (0) | 2.8–3.8 h |

Differences below ~12 people are rounding noise: the no-plan series is computed from probabilities
rounded to 0.01 (unrounded no-plan peak 1,229; see bug B1).

**Model inputs behind the no-plan peak** (risk intercept, the only calibrated parameter):

| Intercept | Peak share of masts off air | Peak people without 112 (no plan) |
|---:|---:|---:|
| −6.0 | 9.0 % | 871 |
| **−5.5** (used) | **12.7 %** | **1,235** |
| −5.0 | 17.2 % | 1,796 |

Calibration target: ~13 % of masts off air at peak (~800 of ~6,000 base stations nationally, as cited in
`docs/MODEL.md` from LRT reporting). **Source URL still to be added and checked (M2).** The intercept
is fitted to a national share, not to Varėna; the district could be hit harder or softer than average.

## 3. What drives the plan effect (in order of impact)

1. **Fuel / refuelling.** Crews connect generators 2–6 h after onset; the no-plan peak is at
   T+13–14 h. Any tank shorter than ~12–15 h without a refuel visit runs out right at the peak. A crew
   that circles its three masts (loop < 5 h) can refuel them, which makes fuel non-binding. **The pitch
   must say "with refuelling".**
2. **Generator reliability.** Effect scales roughly linearly: 20 % failures → peak 85, 50 % → 327.
3. **Generators per crew.** 1 instead of 3 serves 8 masts instead of 24; peak 228. The plan value
   concentrates in the first few masts (villages lose 112 only when *every* covering mast is down, so
   one rescued mast often saves a whole cluster).
4. **Mobilisation and travel** matter little at the peak (arrivals still well before T+13 h); mobilising
   after the gust front (4 h) makes 7 of 24 arrivals late but the peak only rises to 71.

## 4. Independent checks of the shipped implementation (`model.apply_plan`, `plan_effect`)

Run by `python -m blackout.calibrate` (section "Checks"):

| Check | Result |
|---|---|
| Time index: `T[searchsorted(T, hours)] == hours` | exact |
| Each mast has at most one off-air interval per simulation | yes (max 1) |
| My re-implementation (fuel ∞, no failure) equals `model.apply_plan` bit for bit | yes |
| Per-simulation arrival vs median deadline: share of (served mast, sim) outages prevented | 1.00 as shipped, 0.99 at mob 2 h, 0.72 at mob 4 h |
| Village series vs brute-force (population × P(all covering masts down)) | max diff 12 people (rounding, B1) |
| Out-of-sample: same plan scored on 300 fresh storm outcomes | 1,290 → 23 (in-sample 1,235 → 15): small optimism |
| Population weighting: Σ pop × P(silent) per hour | correct; 2,540 people (13 %) in villages with no mast within 5 km are **not counted** as "without 112" (they have no baseline coverage) |

Verdict: the arithmetic is correct. The 1,235 → 15 headline is driven by its **assumptions** (infinite
fuel, perfect generators, early mobilisation), not by a coding error.

## 5. Other caveats a judge may raise

- 58 of 126 masts have no mapped line within 3 km and get a synthetic feeder with 3 × the median
  segment risk (`model.simulate`); their grid loss is a placeholder.
- All masts are treated as interchangeable for 112 (EU roaming for emergency calls) with a uniform 5 km
  radius; real coverage and operator data (OpenCelliD) would reduce redundancy and likely raise the
  no-plan peak.
- Road blockage comes from the Sentinel-1 image of 27 Aug (5 days after the storm) but is used for
  routing at T+1–6 h: that is hindsight. In a live forecast the routing would use the model inference.
- Crew C2 carries the scripted OSNMA "FAILED — possible spoofing" flag but its 3 deliveries still count
  in the plan effect.
- Gust is a uniform 28 m/s placeholder, so the gust slope (0.20) is not exercised; the spatial risk
  pattern comes from forest exposure, terrain and onset time only.

## 6. Sanity tests (`tests/test_calibrate.py`, 15 tests, < 2 s)

Fixture `tests/fixtures/wp06/scenario.json` (8 kB): 40 real masts, their 81 feeder segments' covariates
and 30 villages, sampled from the real state by `python -m validation.make_fixture`.
- p_fail strictly increases with forest share and with gust; HV < MV.
- Peak share of masts off air rises with the intercept and is within 5–30 % for intercepts −6.0, −5.5, −5.0.
- `simulate` is deterministic with the fixed seed.
- Plan audit: infinite-fuel variant equals `model.apply_plan`; failed generators change nothing; less
  fuel never means less silence (zero fuel = no plan); the plan never increases silence.
