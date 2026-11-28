# Model and assumptions

## 1. Line failure risk (per ~1 km segment)
```
z = RISK_INTERCEPT (−7.6, see below) + 3.0·forest + 0.20·(gust − 20 m/s) + 0.6·soil_wetness + 0.25·elevation_z
    [+ 0.3·age_old + 0.5·eso_forest_flag where ESO data is present]
p_fail = min(0.95, sigmoid(z) × voltage_factor × length_m / 1000)
```
- `forest`: share of the 30 m corridor that is forest (CLMS Tree Cover Density; OSM forest as fallback).
- `gust`: ERA5 peak 10 m gust at the segment; the hour of the peak is the failure onset.
- `voltage_factor`: LV/MV 1.0, MV 0.9, HV 0.25, EHV 0.1 — transmission corridors are wide and cleared;
  **UG 0.02** for `power=cable` / `location=underground` (trees cannot fall on a buried cable; plan v2 B2 —
  before this, 18 km of cable in Varėna got overhead-line tree risk). Lines tagged in volts below 1 kV
  (0.4 kV, 230 V) are LV/MV. Lines with no voltage tag take the class of a tagged line within 30 m (a
  second circuit), otherwise MV; they are flagged `class_inferred`.
- `length_factor` is exactly linear in segment length (it was clipped to 0.2–1.5).
- **ESO 10 kV network (plan v2 B4).** With `data/raw/grid/` (`download/get_grid.py`), ESO's 53,000 km of
  10 kV line replaces OSM medium voltage (OSM keeps 110–330 kV, 0.4 kV and cables). Each segment carries
  its feeder ID (`LINIJOS_ID`); `age_old` = overhead line > 20 years (ESO `senos_OL`), `eso_flag` = on ESO's
  lines-through-forest list (`linijos_miskams`). Both add to the logit (0.3, 0.5: judgement, informative
  priors). A mast depends on **every segment of the ESO feeder** of its nearest 10 kV segment: a fault
  anywhere on a radial feeder trips its breaker (sectionalisers are ignored, so this overstates the
  dependence on long feeders). In Varėna 88 of 91 masts get an ESO feeder (was 41 on an OSM path).
- Because a feeder now has tens of segments instead of 5, the intercept moved from −3.85 (OSM, k-nearest)
  to about −7.6 for the same ~13 % peak share of masts off air; the national run sets the final value
  (§1b).
- The four logit terms are exported per segment (`c_forest`, `c_gust`, `c_soil`, `c_elev`) for the map
  popup, with `p_fail_p10`/`p_fail_p90`: the 10th/90th percentile of the segment's probability over
  storm-severity draws (§3).
- Slopes are set by judgement (assumption, to be fitted by WP06, PLAN_V2 E6); the intercept is calibrated so
  the peak expected share of masts off air is ~13 %, matching the 22 Aug 2026 national figure (~800 of ~6,000
  base stations, [LRT](https://www.lrt.lt/en/news-in-english/19/3035169/lithuania-s-storm-exposed-a-weak-link-how-resilient-is-the-mobile-network)).
  Refit 28 Nov after plan v2 (cable class, 0.4 kV tags, correlated storm draws): −4.75 → 7.2 %, −4.0 → 12.0 %,
  **−3.85 → 13.1 %**, −3.75 → 13.9 %. Before plan v2, −4.75 gave ≈13 %
  (`python -m blackout.calibrate`). It was −4.1 on the LHMT station field and −5.5 on a simulated 28 m/s. **Next: backtest per municipality on ESO outage records.**
- Post-storm correction: if Sentinel-1 shows > 3 dB change along > 30 % of a segment, p_fail ≥ 0.8.
  Change is **forest-masked VV drops only**: log-ratio(post/pre, 3×3 mean) < −3 dB on a rasterized OSM
  forest pixel. Windthrow removes canopy volume scattering, so VV falls; in late August harvested fields
  change ~12× more often than forest (unmasked |Δ| > 3 dB: 1.7 % of non-forest vs 0.14 % of forest pixels in
  the district) and rises inside forest are rare (~0.01 %, mostly wetness). Pre 21 Aug / post 27 Aug, same
  orbit. Imagery is Sentinel-1 RTC (terrain-corrected gamma0) from Microsoft Planetary Computer averaged to 20 m over
  the municipality; a third pass (15 Aug) masks pixels that already changed between two pre-storm dates.

## 2. Masts
- Sites (`blackout/masts.py`, WP03): OpenCelliD cells per operator clustered within 250 m; coverage radius
  = median cell range (1.5–10 km). Without OpenCelliD (current demo): OSM masts with non-mobile towers
  removed (lighting, broadcast/TV/radio, observation, foreign): **91 of 126** OSM candidates, operator
  unknown, fixed 5 km radius. Last fallback: a synthetic 3-operator layout.
- Feeder: where the OSM grid connects a substation to the mast, the segments on that path (`blackout/grid.py`,
  WP04; 41 of 91 masts). Otherwise its 5 nearest distribution segments within 3 km of their midpoints.
  Masts with no mapped segment at all get a **synthetic feeder**: loss probability 3 × the district median
  segment risk, district-median onset, independent of any other mast (no spatial correlation).
- Optional `backhaul_parent` values in the mast table can express a directed mast-to-hub dependency.
  A child is off air while its parent is off air; dependencies cascade and cycles or unknown parents are
  rejected. Generator plans are applied to local outages before propagating hub outages. Links are labelled
  `INFERRED` and are not populated by the current data loaders; missing links do not imply known connectivity.
- Village coverage applies a radius limit and, where DEM samples are available, a geometric line-of-sight
  screen at 100 m intervals (40 m default mast height, 1.5 m receiver). Missing DEM paths fall back to the
  radius rule and are noted as `INFERRED`. Diffraction, clutter, equipment and actual radio coverage are not
  modelled; this must not be presented as a verified service map.
- Battery autonomy: unknown per mast (SIMULATED) — drawn per mast **and per run** from uniform 2–12 h, so
  no single draw is treated as known; `battery_h` in the export is the median over runs. A live village
  node (WP08) on battery fixes the value for masts it sits under. Restoration: lognormal, median 20 h
  (assumption), independent per segment, no repair-crew capacity.
- Not covered: **villages with no mapped mast within 5 km** (98 villages, ~2,650 people) are *unknown*, not
  safe — they are excluded from "people without 112" and reported separately
  (`meta.people_without_mapped_coverage`).

## 3. Monte Carlo (300 runs, 0–48 h, 30 min steps)
Storm outcomes are correlated (plan v2 E4): each run draws a storm-severity factor shared by every segment
(`STORM_FAILURE_CORRELATION` = 0.3) and an independent factor per 10 km storm cell
(`STORM_SPATIAL_CORRELATION` = 0.2, `STORM_CELL_M`). The latent-normal construction keeps each segment's
marginal failure probability; a strong-storm run hits many segments at once, so the spread across runs is
wider and more honest than with independent draws. Both values are **assumptions**, not measured storm
correlations; WP06 `calibration.json` can override them. Correlation lowers the chance that *some* segment of
a multi-segment feeder fails, so the intercept was refit with it on (§1).

`meta.headline_intervals` reports P10/P50/P90 across runs for per-run peaks, person-hours avoided and people
kept connected. These are conditional simulation percentiles with fixed parameters, not confidence intervals
for parameter uncertainty. A per-run peak percentile is not the same statistic as the peak of the mean curve.

For each run: segments fail with p_fail at their onset hour (+0–1 h); a mast loses grid when any feeder
segment fails; it goes off air at `loss + battery` and comes back at restoration.
A **village is without 112** when *every* mast covering it — any operator — is off air
(EU 112 calls can use any available network).

Outputs per village: P(no 112) per hour, P(within 12 h / 24 h), median start hour, expected hours without
112 (over the whole 0–48 h horizon). Priority = population × vulnerability (×2 near care homes/hospitals) ×
P(24 h) ÷ start hour. Storm onset T+0 = 22 Aug 2026 09:00 UTC, the first hour the district-maximum ERA5 gust reached 20 m/s
(LHMT's Varėna station first reached 15 m/s at 10:00). Gusts are **Copernicus ERA5** hourly 10 m gusts (fg10) and soil
wetness **ERA5-Land** layer-1 moisture (spatial z-score, mean 21–23 Aug), both on the 0.25° grid, retrieved
without a CDS account through the Open-Meteo archive API (`python download/get_era5.py --openmeteo`; a CDS
download gives the same files). Peak gust per segment 23.4–24.5 m/s. Without ERA5 files the model falls back
to gusts interpolated from the four LHMT stations (PARTIAL), then to a uniform simulated 28 m/s.

Population per village: every Copernicus GHSL 2025 cell inside the municipality is assigned to its single
nearest village point (≤ 3 km; farther cells are not counted, ~30 people), so neighbours never share people.
GHSL takes precedence over OSM `population` tags (older census, e.g. Varėna town 9,240); a tag, then a
typical size per place type, is used only where GHSL gives nothing. Model total ≈ 19.8k (≈ 20k real).
Varėna town gets ~4.6k because the GHSL 2025 grid itself holds only ~5k people within 3 km of the town
point (the rest of the municipality's people sit in surrounding villages); no neighbouring settlement takes
the town's cells (only Girežeris lies within 3.6 km).

## 4. Dispatch
- Value of a mast = people who depend on it, shared between the masts covering them.
- Crews start at fire stations at T+2 h: the national list (`download/get_fire_stations.py`) within 30 km of
  the area, else OSM fire stations of the area. Crews per station by kind (assumption): state PGT 2,
  municipal UK 1, other 1 (`CREWS_BY_KIND`). Unnamed stations are shown as "Fire station (OSM, unnamed) –
  <nearest village>".
- Crews start (after the gust front, WP06); greedy assignment by value ÷
  arrival time, bonus for arriving before the mast's median battery deadline; only the 40 most valuable
  masts with value > 1 person are candidates; up to 3 jobs per crew; 30 min set-up; travel times ×1.5 for
  debris on roads that are not fully blocked.
- **Road blockage by kind (plan v2 D).** `forecast`: trees falling on forest roads (`blackout/roads.py`,
  WP11), a per-edge `p_block`; routing multiplies the edge's travel time by min(1/(1−p_block), 5), its
  expected delay, and the tree is cleared after a median of 4 h (`ROAD_CLEAR_MEDIAN_H`, assumption). Without
  WP11, forest roads within 150 m of high-risk lines get p_block 0.5 (SIMULATED). `s1_candidate`: all forest
  roads with Sentinel-1 change (below), shown dashed as "needs field check" and **not** used for routing.
  `s1_confirmed`, `reported`, `manual`: removed from the graph (none produced automatically yet).
- Routing on OSM drivable roads (osmnx travel times) with the blockages above.
  With Sentinel-1 a road is blocked when > 30 % of its sample points have a forest VV drop within 1 pixel
  (3×3; a fallen tree lies beside the road, not on it) and ≥ 50 % are within 1 pixel of forest. Not
  field-validated; at 20 m pixels this is an indication, not a road-by-road observation. The post image is
  from 27 Aug, five days after the storm: using it for a dispatch at T+2 h is hindsight, so read it as the
  "post-event update" mode of the tool, not as a forecast input. Without imagery, a random 50 % of forest
  roads next to high-risk lines is blocked and labelled SIMULATED. Counts are distinct roads (a two-way road
  is two graph edges).
  Only non-residential roads inside the municipality count: WP05's validation (docs/S1_VALIDATION.md) found
  that 40 of the 45 unfiltered hits were town streets in Alytus/Druskininkai, where a ~70 m pixel mixes
  buildings, gardens and trees. With that filter the 20 m imagery leaves 0 roads (12 flagged before it); since
  plan v2 all 12 are exported as `s1_candidate` with `in_area`/`residential` flags instead of being dropped.
- Galileo OSNMA (WP01): `osnma/run_osnma.py --sample` runs a real OSNMAlib cryptographic verification of
  OSNMAlib's bundled Septentrio recording (12 Dec 2025, 11 satellites authenticated, TTFAF 90 s). That is a
  real Galileo signal but **not a crew device**, so the crew flags are PARTIAL; they become REAL only with a
  crew phone GnssLogger recording. Crew C2 shows a hard-coded "FAILED - simulated spoofing (demo scenario)"
  with its own SIMULATED provenance row (`osnma_spoof_demo`).

## 4b. Plan effect
The forecast is re-run with the dispatch plan applied (`calibrate.apply_plan_realistic`, WP06): a served
mast is on air from the crew's arrival (`arrive_h`, 30 min set-up included) — generator until the grid
returns, grid after — **unless its generator fails (20 % per mast and run)**. Crews are assumed to circle
their masts and refuel them (`PLAN_REFUEL`); without refuelling a 12 h tank runs dry right at the T+13–14 h
peak and most of the effect is lost (see `docs/VALIDATION.md`). Generators delivered by a crew whose OSNMA
check FAILED are not counted. An early crew prevents the outage; a late one shortens it. The village rule
(silent only when *every* covering mast is off air) is unchanged, so the plan can only lower P(no 112); the
pipeline checks this per village and hour and stops if it is violated. All plan parameters are
assumptions (config.py, overridable by `data/processed/calibration.json`); `meta.plan_assumptions` records
them and `meta.plan_range` the min–max peak over WP06's variants.
- `expected_people_without_112_plan`: Σ population × P(no 112) per hour, with the plan.
- `people_hours_avoided_0_36`: Σ over hours 0–36 of (no plan − plan), 1 h step.
- `people_kept_connected` (headline): Σ population × [P(silent at any time 0–36 h, no plan) −
  P(same, with plan)] — expected people whose village never loses 112 thanks to the plan.
Modelled (INFERRED), not observed; it inherits every assumption above (simulated batteries and wind).

## 5. EWSS warning
Villages with P(24 h) ≥ 50 % get a CAMF-like warning (LT/EN) naming the nearest community hall / fire
station. Simulated — EWSS is not operational, and fields are not bit-encoded to the CAMF spec yet.
