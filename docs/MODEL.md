# Model and assumptions

## 1. Line failure risk (per ~1 km segment)
```
z = RISK_INTERCEPT (−5.46) + B_FOREST·forest + B_GUST·(gust − 20 m/s) + B_SOIL·soil_wetness + B_ELEV·elevation_z
    [+ age·age_old + eso_forest·eso_forest_flag where ESO data is present]
    fitted slopes: B_FOREST 1.122, B_GUST 0.143, B_SOIL 0, B_ELEV 0, age 0, eso_forest 0
p_km = sigmoid(z) × voltage_factor
p_fail = 1 − (1 − p_km) ** (length_m / SEGMENT_M)
```
- `forest`: share of the 30 m corridor that is forest (CLMS Tree Cover Density; OSM forest as fallback).
- `gust`: ERA5 peak 10 m gust at the segment; the hour of the peak is the failure onset.
- `voltage_factor`: LV/MV 1.0, MV 0.9, HV 0.25, EHV 0.1 — transmission corridors are wide and cleared;
  **UG 0.02** for `power=cable` / `location=underground`. Underground cable risk excludes the forest and
  Sentinel-1 tree-damage terms. Lines tagged in volts below 1 kV are LV/MV. Lines with no voltage tag take the
  class of a tagged line within 30 m (a second circuit), otherwise MV; they are flagged `class_inferred`.
- Length: the per-km probability is combined over the segment length (`1 − (1 − p_km)^(L/1 km)`), so
  splitting a line differently does not change its risk.
- **ESO 10 kV network (plan v2 B4).** With `data/raw/grid/` (`download/get_grid.py`), ESO's 53,000 km of
  10 kV line replaces OSM medium voltage (OSM keeps 110–330 kV, 0.4 kV and cables). Each segment carries
  its feeder ID (`LINIJOS_ID`); `age_old` = overhead line > 20 years (ESO `senos_OL`), `eso_flag` = on ESO's
  lines-through-forest list (`linijos_miskams`). A mast depends on **every segment of the ESO feeder** of its
  nearest 10 kV segment: a fault anywhere on a radial feeder trips its breaker (sectionalisers are ignored, so
  this overstates the dependence on long feeders). In Varėna 88 of 91 masts get an ESO feeder.
- The logit terms are exported per segment (`c_forest`, `c_gust`, `c_soil`, `c_elev`, `c_age`, `c_eso`) for the
  map popup, with `p_fail_p10`/`p_fail_p90`: the 10th/90th percentile over storm-severity draws (§3).
- Slopes were fitted on PAGD storm incidents (docs/VALIDATION.md; `model.set_slopes`, calibration.json
  `RISK_SLOPES` or `B_*` override them). The intercept is calibrated so the national peak expected share of
  masts off air is ~13 %, matching the 22 Aug 2026 figure (~800 of ~6,000 base stations,
  [LRT](https://www.lrt.lt/en/news-in-english/19/3035169/lithuania-s-storm-exposed-a-weak-link-how-resilient-is-the-mobile-network)),
  a national proxy, not district validation. The national run with Sentinel-1 everywhere gives 13.8 %.
  Refit after any input change (`python -m blackout.calibrate fit`). **Next: backtest per municipality on ESO
  outage records.**
- Post-storm correction: if Sentinel-1 shows > 3 dB change near > 30 % of an overhead segment, the per-km
  risk is raised to at least 0.8 before applying the length formula.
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
  no single draw is treated as known; `battery_h` in the export is the median over runs. A verified live
  node on battery sets an estimated value for the nearest mast within 100 m. Restoration: lognormal, median 20 h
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
- When simulations are available, mast value estimates vulnerable people whose silence can be avoided,
  accounting for previously assigned masts and overlapping coverage. Otherwise value is shared between
  covering masts. This is a greedy approximation, not an optimal vehicle-routing solution.
- Crews start at fire stations at T+2 h: the national list (`download/get_fire_stations.py`) within 30 km of
  the area, else OSM fire stations of the area. Crews per station by kind (assumption): state PGT 2,
  municipal UK 1, other 1 (`CREWS_BY_KIND`); a depot inventory file overrides them. Unnamed stations are shown
  as "Fire station (OSM, unnamed) – <nearest village>".
- Greedy assignment by value ÷ arrival time, bonus for arriving before the mast's median battery deadline;
  only the 40 most valuable masts with value > 1 person are candidates; up to 3 jobs per crew; 30 min set-up;
  travel times ×1.5 for debris on roads that are not fully blocked. Known depot inventory and connector
  compatibility can constrain assignments. Return trips are recorded.
- **Road blockage by kind (plan v2 D).** `forecast`: trees falling on forest roads (`blackout/roads.py`,
  WP11), a per-edge `p_block`; routing multiplies the edge's travel time by min(1/(1−p_block), 5), its
  expected delay, and the tree is cleared after a median of 4 h (`ROAD_CLEAR_MEDIAN_H`, assumption). Without
  WP11, forest roads within 150 m of high-risk lines get p_block 0.5 (SIMULATED). `s1_candidate`: forest
  roads with Sentinel-1 change (below), shown dashed as "needs field check" and slowed ×1.5, not removed.
  `s1_confirmed`, `reported`, `manual`: removed from the graph (none produced automatically yet).
- Routing on OSM drivable roads (osmnx travel times) with the blockages above.
  With Sentinel-1, a road is a candidate when > 30 % of its sample points have a forest VV drop within 1 pixel
  (3×3; a fallen tree lies beside the road, not on it) and ≥ 50 % are within 1 pixel of forest. Not
  field-validated; at 20 m pixels this is an indication, not a road-by-road observation. The post image is
  from 27 Aug, five days after the storm: using it for a dispatch at T+2 h is hindsight, so read it as the
  "post-event update" mode of the tool, not as a forecast input. Without imagery, a random 50 % of forest
  roads next to high-risk lines is blocked and labelled SIMULATED. Counts are distinct roads (a two-way road
  is two graph edges).
  Only non-residential roads inside the municipality count as "passing the filter": WP05's validation
  (docs/S1_VALIDATION.md) found that 40 of the 45 unfiltered hits were town streets in Alytus/Druskininkai.
  All candidates are exported as `s1_candidate` with a field-check label and a `reason` (outside study area,
  residential street); their routing time is multiplied by an assumed 1.5. None are confirmed closures.
- Galileo OSNMA (WP01): `osnma/run_osnma.py --sample` runs a real OSNMAlib cryptographic verification of
  OSNMAlib's bundled Septentrio recording (12 Dec 2025, 11 satellites authenticated, TTFAF 90 s). That is a
  real Galileo signal but **not a crew device**, so the crew flags are PARTIAL; they become REAL only with a
  crew phone GnssLogger recording. Crew C2 shows a hard-coded "FAILED - simulated spoofing (demo scenario)"
  with its own SIMULATED provenance row (`osnma_spoof_demo`).

### Detours and roads on the way (dispatch.detour_info, crossed_blocks)
Routing uses expected travel time: a forecast blockage multiplies an edge's time by min(1/(1−p_block), 5) and hard
kinds are removed. After each crew assignment the planner also computes the naive fastest path on the unblocked
graph. If it differs from the chosen path and uses roads that are hard-closed or forecast blocked with
p_block ≥ 0.2 (`DETOUR_MIN_P`), the leg records `avoided_blocks`, `avoided_p_max`, `avoided_ids` and `detour_min`
(extra minutes on unblocked times), and `detours.geojson` stores the naive path. Likely blocks that stay on the
chosen route (no faster way round) are listed in `crossed_ids`: their expected delay is already in the arrival time;
on the map they turn "passed" when the first crew reaches them. "Avoided" means the plan expects a delay there, not
that the road is certainly closed. Storm of 22 Aug 2026, Varėna: 1 leg avoids 1 likely block (+1.4 min), 5 likely
blocks are crossed.

### Forecast scenario (operations: run_forecast.py)
`download/get_forecast.py` fetches a 7-day hourly forecast (Open-Meteo "best_match": 10 m gusts, top-layer soil
moisture) on one 0.25° grid over Lithuania. It also fetches the 51-member ECMWF IFS ensemble (gusts, 0.5° sub-grid).

**Storm window, per area:** onset is the first forecast hour whose area-max gust is ≥ 20 m/s. That is the same
rule as `environment.storm_onset_utc`. If the deterministic run has no onset, the window uses the first hour in
which ≥ 10 % of ensemble members reach 20 m/s. The model gets onset − 6 h … onset + 41 h (48 hourly steps) in the ERA5 file
layout, with T+0 at the onset.

**Status:**

| Status | Rule |
|---|---|
| warning | deterministic onset within 48 h of issue and `p_storm` ≥ 0.5 (or no ensemble) |
| watch | an onset later than that, or `p_storm_any` ≥ 0.1 |
| calm | otherwise |

`p_storm` is the share of ensemble members reaching 20 m/s in the window. `p_storm_any` is the same share
anywhere in the 7 days. These are shares of forecast members, not calibrated probabilities. `issued_utc` is the hour
the forecast was fetched, not the weather model's initialisation time.

**7-day weather** (`forecast_meta.json → daily`, copied to `national.json` rows): per Europe/Vilnius day the area-max
gust and the area-mean wind, rain total and temperature range (Open-Meteo `wind_speed_10m`, `precipitation`,
`temperature_2m`). Days with fewer than 24 forecast hours are marked `partial`.

**Browser "Forecast now"** (`web/assets/weather.js`): the same grid, thresholds and status rules, computed in the
browser from Open-Meteo. The area is the municipality's bounding box (Python uses the area profile's box), so a status
can differ near a threshold. It updates status and weather only; the blackout model is not run in the browser.

**What the model uses:**
- Wind, soil and onset are labelled INFERRED.
- Sentinel-1 is not used, because there is no image of the future.
- Batteries, crews and masts keep the assumptions in §3–§4 unless an operator enters depot inventories.

**Operator inputs** (`serve.py`): `inventory.json` replaces the per-depot crews and generators
(`dispatch.depot_inventory`, provenance "operator-entered inventory"). `CASSINI_MOBILISE_H` and `CASSINI_PLAN_FUEL_H`
override the calibrated values (provenance `operator_input`).

**Example:** the forecast issued 28 Nov 2026 19 UTC had no warning, 15 watch (the coast and the north-west,
ensemble onset Mon 30 Nov) and 45 calm municipalities. The sum of municipality peaks without signal was 1,074.

## 4b. Plan effect
The forecast is re-run with the dispatch plan applied (`calibrate.apply_plan_realistic`, WP06): a served
mast is on air from the crew's arrival (`arrive_h`, 30 min set-up included) — generator until the grid
returns, grid after — **unless its generator fails (20 % per mast and run)**. Refuelling is off by default;
when enabled (`PLAN_REFUEL`), scheduled visits include travel to a depot and back to the mast and use crew
time after deliveries. Fuel availability is assumed. Tank runtime defaults to 12 h and can instead be
calculated from supplied tank size and consumption. Generators delivered by a crew whose OSNMA
check FAILED are not counted. An early crew prevents the outage; a late one shortens it. The village rule
(silent only when *every* covering mast is off air) is unchanged, so the plan can only lower P(no 112); the
pipeline checks this per village and hour and stops if it is violated. All plan parameters are
assumptions (config.py, overridable by `data/processed/calibration.json`); `meta.plan_assumptions` records
them and `meta.plan_range` the min–max peak over WP06's variants.
- `expected_people_without_112_plan`: Σ population × P(no 112) per hour, with the plan.
- `people_hours_avoided_0_36`: trapezoidal integral over hours 0–36 of (no plan − plan), 1 h step.
- `people_kept_connected` (headline): Σ population × [P(silent at any time 0–36 h, no plan) −
  P(same, with plan)] — expected people whose village never loses 112 thanks to the plan.
Modelled (INFERRED), not observed; it inherits every assumption above (simulated batteries and wind).

## 5. EWSS warning
Villages with P(24 h) ≥ 50 % get a CAMF-like warning (LT/EN) naming the nearest community hall / fire
station. Simulated — EWSS is not operational, and fields are not bit-encoded to the CAMF spec yet.
