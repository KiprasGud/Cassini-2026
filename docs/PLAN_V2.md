# Plan v2: national map, open grid data, fire stations, blocked roads, better line-failure forecast

Status: **draft, 28 Nov 2026.** Written after reading `run_pipeline.py`, `blackout/{model,dispatch,sources}.py`,
`docs/MODEL.md`, `docs/S1_VALIDATION.md` and the current `web/data/`. This plan adds to `docs/PLAN.md`; it
does not replace it. File ownership and the hand-off rules in `AGENTS.md` still apply.

## 0. What we were asked for
1. **Cover all of Lithuania on the map, not only Varėna district.** Varėna stays the detailed showcase
   (Sentinel-1 change, dispatch, EWSS). The other 59 municipalities get the same forecast with fewer layers.
2. **Open power-line data for Lithuania**, beyond what OSM has in one district.
3. **Fire stations on the map**, for all of Lithuania. Today there are 8, two of them unnamed.
4. **Blocked roads on the map.** Today `web/data/blocked_roads.geojson` is empty.
5. **A better forecast of power-line failures.** This is the most important of the five.

## 1. What the code does today (facts behind the plan)
| Area | Today | Problem |
|---|---|---|
| Study area | `config.BBOX` = Varėna box; villages clipped to `area.gpkg` | One municipality. The map is blank outside it. |
| Power lines | OSM `power=line/minor_line/cable`, 1,007 km, 1,242 segments | `power=cable` (underground) is classed **MV** and given overhead-line tree risk. That is a bug. Lines with no `voltage` tag become `MV?`. |
| Line risk | `z = −4.75 + 3.0·forest + 0.20·(gust−20) + 0.6·soil + 0.25·elev_z` | The slopes are judgement, not fitted. ERA5 peak gust across the district is **23.4–24.1 m/s**, so the gust term varies by only ~0.14 in z. In practice the forecast is "share of forest along the line". Failures are drawn independently per segment, with no storm-cell correlation. The intercept is fitted to a *national* 13 % mast outage share using *one* district. |
| Fire stations | OSM `amenity=fire_station` inside the box: 8 depots, 2 named only "fire_station" | Not national. No station type (state PGT or municipal UK) and no crew count. |
| Blocked roads | Sentinel-1 forest VV drop > 3 dB next to forest roads, then filtered to non-residential roads inside the municipality | The filter leaves **0 roads** (12 before it, `docs/S1_VALIDATION.md`). The S1 image is also post-event (27 Aug), so it cannot be a forecast input. With no forecast-mode blockage model, the map shows nothing. |
| Web | One set of files in `web/data/`, ~1 MB without the S1 PNGs | At national scale, roughly 20k villages, 6k masts and 35k+ segments make `villages.geojson` alone ~15–20 MB. |

## 2. Workstreams

### A. National coverage (Varėna detailed, rest of Lithuania standard)
Goal: run one model for every municipality. Show a national choropleth at low zoom and village detail on zoom-in.

1. **Config** (WP00): add `config.SCOPE ∈ {"district", "national"}`, `LT_BBOX = (20.9, 53.85, 26.9, 56.5)`,
   and `DETAIL_AREA = "Varėnos rajono savivaldybė"`. Keep the district mode so tests and the current demo
   still work.
2. **OSM for all of Lithuania** (WP00, `download/get_osm.py`): Overpass is too slow at national scale. Read
   the Geofabrik `lithuania-latest.osm.pbf` with `pyrosm`/`osmium` (one download, no account), and write the
   same layers plus `municipalities.gpkg` (admin_level=5, 60 municipalities) and `eldership.gpkg`
   (admin_level=8, seniūnijos). Pin the extract date in `docs/DATA.md`.
3. **Inputs per layer:**
   - ERA5/ERA5-Land via Open-Meteo for the whole country, about 260 cells at 0.25° (WP02).
   - GHSL population for the country (WP00, crop < 25 MB, or keep it outside git and document it).
   - Copernicus DEM for the country (WP00, outside git).
   - OpenCelliD for MCC 246 nationally (WP03). This is the only way to get roughly 6,000 masts with operators.
     OSM masts are the fallback.
   - Sentinel-1 for **Varėna only** (WP05). Elsewhere the `s1_change` row says "not used outside Varėna".
4. **Scale the model** (WP00, `model.py`):
   - Replace the dense village×mast distance matrix in `village_silence` with a `cKDTree` radius query.
     At 20k×6k the dense matrix is about 1.9 GB.
   - Keep `down[mast, run, t]` as bool: 6k × 300 × 97 is about 175 MB, which is acceptable.
   - Run dispatch **per municipality**: crews from that municipality's stations plus stations within 30 km of
     its border, on a road graph cropped to the municipality plus 10 km. One national Dijkstra per crew does
     not scale.
5. **Calibration** (WP06): refit `RISK_INTERCEPT` on the national run against about 800 of 6,000 base stations
   off air (LRT), and check it against ESO's per-municipality outage numbers (see E6). This removes today's
   mismatch between a one-district model and a national target.
6. **Web export** (WP00 writes, WP09 renders; new contract C09 v2):
   - `web/data/national.json`: per municipality, peak expected people without 112, P(no 112) series, number
     of masts at risk, and population.
   - `web/data/municipalities.geojson`: simplified polygons for the choropleth.
   - `web/data/m/<municipality_slug>/{villages,masts,lines,routes,depots,blocked_roads}.geojson`, loaded when
     the user zooms in or picks a municipality.
   - `meta.json` gains `scope`, `detail_area`, and per-municipality provenance overrides (for example
     `s1_change` REAL only in Varėna).
7. **UI** (WP09): show the municipality choropleth below zoom 9 and village/mast detail above it; add a
   municipality picker and a URL-hash key `m=<slug>` (`urlstate.js`); show "Varėna = detailed demo" as a badge.
   The page must still work when `national.json` is absent (district mode).

Acceptance: `python run_pipeline.py --scope national` finishes in under 15 min on a laptop, and
`pytest` still passes in district mode. The map loads in under 3 s at national zoom with the first
payload under 3 MB. Varėna numbers in national mode match district mode to within Monte Carlo noise.

### B. Open power-line data (better grid inputs)
Sources are listed in §3. The plan is the same whatever we find:
1. **Measure OSM first** (WP04): km of `power=line` by voltage, `minor_line`, and `cable`, per municipality,
   saved to `data/processed/grid_coverage.csv`. That shows where OSM is thin and where we need the road
   proxy.
2. **Fix the cable bug** (WP00, `sources._voltage_class`): `power=cable` → new class `UG` with
   `VOLTAGE_FACTOR["UG"] ≈ 0.02` (underground: trees cannot fall on it). Do the same when `location=underground`.
   This moves the Varėna numbers, so refit the intercept (WP06).
3. **Transmission (110/330 kV):** use Litgrid/ENTSO-E data if it is open, otherwise OSM, which is good for
   HV. Mark it as low-risk but as a *source* node for the feeder graph (WP04 already treats HV junctions as
   sources).
4. **Distribution (10 kV, ESO):** this is the big win. ESO's public ArcGIS services (§3) hold about 53,000 km of
   10 kV lines with a feeder ID, compared with 1,007 km in OSM for the whole of Varėna.
   - Add `download/get_grid.py` (WP04): page through `Uzdarytos_linijos_` 0/1, `senos_OL/3` and
     `linijos_miskams` 0/1 → `data/raw/grid/eso_*.gpkg` (EPSG:3346 already).
   - `sources.power_segments()` prefers ESO over OSM for MV. It keeps OSM for HV/EHV and for 0.4 kV
     `minor_line`. Provenance `power_lines`: REAL (ESO 10 kV) + PARTIAL (OSM other voltages).
   - `grid.feeders()` uses `LINIJOS_ID`: a mast fed from feeder F loses power when *any* segment of F
     fails, which is the right dependency structure. This replaces the k-nearest guess for most masts.
   - **Licence:** none is stated on the services. **Update 28 Nov: ESO gave the team permission to use and
     publish ESO-derived data** (credit "ESO, AB Energijos skirstymo operatorius"). Raw downloads still stay in
     gitignored `data/raw/grid/` (size). By team decision (28 Nov) every municipality shows the same layers,
     segment-level line risk included (Varėna remains the default, detailed view); see §6 before wider release. The
     `ESO_DB_Public` WMS stays available as an optional overlay. ESO credentials, if a layer needs them, go
     in `.env` (`ESO_USERNAME`, `ESO_PASSWORD`, `ESO_TOKEN`), never in git.
   - **Do not trace lines from WMS raster tiles and call them REAL.**
5. **Substations:** OSM `power=substation` nationally, plus 110/10 kV transformer stations from Litgrid/ESO if
   available. These give WP04 more feeder roots, so more masts get a topological feeder (41 of 91 today).
6. **Fill gaps** (WP04): where a municipality has less than X km of MV per 100 km² (threshold set from step
   1), add road-following proxy feeders for that municipality only, and label them `proxy` per segment, not
   per run.

### C. Fire stations for all of Lithuania
1. **Data** (WP00, `download/get_fire_stations.py`): there is no official PAGD list with coordinates (§3).
   - Start from OSM `amenity=fire_station` for all of Lithuania (125 objects, 97 named).
   - Take the list of PAGD unit names from the PAGD incidents dataset (data.gov.lt 2793, CC BY 4.0), and
     match them to OSM by name and municipality.
   - Geocode unit names with no OSM match through Nominatim (rate-limited, generic User-Agent). Label them
     `geocoded`, and list every geocoded station in `docs/DATA.md` for a human check.
   - Add the missing stations to OSM later; it is good publicity for the project.
   Output: `data/raw/fire/fire_stations.gpkg` with `name, kind ∈ {PGT (state), UK (municipal), other},
   municipality, source ∈ {osm, pagd, osm+pagd}, crews`.
2. **Names:** never export the bare string "fire_station". Use the PAGD name when matched, otherwise
   "Fire station (OSM, unnamed) – <nearest village>".
3. **Crews:** `config.CREWS_PER_DEPOT` becomes a per-kind default (for example PGT 2, UK 1). It is an
   assumption, labelled in `plan_assumptions`.
4. **Map** (WP09): icons by kind, a clustered layer at national zoom, and a popup with source and crews.
   Provenance row `depots`: REAL for OSM+PAGD-matched stations, PARTIAL when there are geocoded ones.

Acceptance: every municipality has at least one station, and no exported name is "fire_station".

### D. Blocked roads (forecast, observed and manual)
Today the map shows no blocked roads because the only source is a post-event satellite rule that ends at 0.
We need three clearly labelled kinds:

1. **Forecast blockage (new, INFERRED):** this is the main fix. Model trees falling on roads the same way as
   trees falling on lines. For every drivable road edge in forest:
   `p_block = sigmoid(b0 + b_f·forest_edge_share + b_g·(gust−20) + b_h·canopy_height_ratio + b_s·soil)`,
   where `canopy_height_ratio` = tree height ÷ distance from the road edge (trees that can reach the road).
   Stand height `H` comes from the VMT forest cadastre, falling back to the Meta 1 m canopy height (§3).
   Draw blockages **inside the Monte Carlo**, correlated with the line failures that share the same storm
   draw (see E4). Each run gets its own blocked set, and dispatch uses the *expected* travel time, or the
   P90 for a pessimistic plan. Clearance time: lognormal, median ~4 h for a forest road (assumption,
   PAGD to confirm).
   Export `blocked_roads.geojson` with `p_block`, `kind="forecast"`, `cleared_by_h`. Draw it on the map
   with opacity set by probability and hide roads with `p_block < 0.2` by default.
   New module `blackout/roads.py`, a new work package (WP11), or WP05 if it has spare capacity.
2. **Observed by Sentinel-1 (post-event, existing):** keep it, but show the 12 pre-filter hits as
   `kind="s1_candidate"` (dashed, "needs field check"). Do not drop them silently. Re-check the
   residential/area filter with WP05. Field-validated roads become `kind="s1_confirmed"`.
3. **Reported (live mode):** add an adapter for `restrictions.eismoinfo.lt` (Via Lietuva JSON, no key, §3)
   → `kind="reported"`, REAL. It covers state roads only and has no history, so it gives nothing for 22 Aug.
   Use it in a "now" mode and say so. Also let dispatchers click a road in the
   UI to mark it blocked (`kind="manual"`). It is stored in the URL hash and in
   `data/processed/manual_blocks.json` for the next run.
4. **Dispatch** (WP00): remove edges where `kind ∈ {reported, manual, s1_confirmed}`; for forecast edges,
   multiply travel time by `1/(1−p_block)`, capped, or sample them per run.

Acceptance: for the 22 Aug storm in Varėna, the forecast layer shows a plausible number of forest roads
(tens, not thousands). Every feature has a `kind`, and the legend explains each kind.

### E. Power-line failure forecast v2 (priority)
The line-risk model is where the product is won or lost. Each step below is testable on its own.

1. **Fix inputs that are wrong today** (WP00):
   - Underground cable risk (B2).
   - `MV?` lines with no voltage tag: infer the class from line geometry (pole spacing, parallel to a known
     line) or from `minor_line`, instead of a flat 0.8.
   - The length factor currently clips at 0.2–1.5; make it exactly linear in exposure length.
2. **Better tree exposure** (WP02):
   - Replace "forest share in a 30 m corridor" with **trees that can reach the conductor**: share of stand
     polygons within reach whose height `H` (VMT cadastre, §3) is greater than their distance to the line.
     Use the Meta 1 m canopy height outside state-cadastre forest. Add species (`VMR`, spruce fails first
     in wind) and age (`AMZ`).
   - Clearance by voltage class: **10 kV has only 3 m by law** (ESO, §3), so almost any adult stand within
     ~25 m can reach it. HV is wider; confirm from Litgrid protection-zone rules.
   - Add line age (`senos_OL`: overhead line > 20 years) as a covariate.
   - Use ESO's `linijos_miskams` "lines through forest" danger spots as an informative prior: segments
     ESO itself flags get a higher baseline.
   - Add **forest edge exposure**: line segments along a forest edge facing the storm direction fail more
     than lines deep inside forest. Use CLMS Tree Cover Density 10 m, which WP02 already plans.
3. **Better wind** (WP02): ERA5 at 0.25° smooths a convective storm almost flat (23.4–24.1 m/s across
   Varėna).
   - Use **CERRA** (Copernicus regional reanalysis, 5.5 km) or LHMT station gusts blended with ERA5 for the
     spatial pattern.
   - Add a **wind-direction term**: exposure is higher when the wind is perpendicular to the line and when
     it blows toward the forest edge.
   - Add **duration above 20 m/s**, not only the peak.
4. **Correlated storm outcomes** (WP00, `model.simulate`): segments now fail independently, which
   understates the spread (a stronger or weaker storm hits everything at once). Per run, draw a storm-
   severity offset `ε_run ~ N(0, σ)` added to z, plus a spatially smooth field (for example on a 10 km grid)
   for storm cells. Use the same draw for road blockage (D1). The result is wider, honest uncertainty
   bands, which the UI can show as P10/P90 bands.
5. **Restoration that depends on the load** (WP06): today restoration is a lognormal with a 20 h median,
   independent of how much is broken. Make the restoration time grow with the number of failed segments in a
   municipality ÷ ESO crew capacity (assumption, document it). This links the size of the damage to the
   duration, which is what happened in August.
6. **Fit the coefficients instead of setting them by judgement** (WP06):
   - **Labels and targets:**
     - (a) **PAGD "Gamtiniai pavojai" incidents per municipality on 22 Aug 2026** (data.gov.lt 2793, 611
       that day; open, CC BY 4.0). This is the best open per-municipality damage proxy. Fit a Poisson
       model of incidents against the summed line and road risk per municipality. Repeat for the July 2024
       storm as an out-of-sample backtest.
     - (b) National totals: ESO 268,000 customers off at peak (out of ~1.9 million), LRT ~800 of 6,000
       masts off air.
     - (c) Restoration curve: 268k → 17k on 31 Aug → ~2.5k on 5 Sep (for E5).
     - (d) Sentinel-1-confirmed windthrow within 30 m of a line in Varėna. It is post-event, so use it for
       training only.
     - (e) Ask ESO for a per-municipality outage split; it would replace (a) as the main target.
   - **Method:** a constrained logistic regression (signs fixed: more forest, more wind and wetter soil mean
     more risk) with municipality-level likelihood; 5-fold cross-validation by municipality, not by segment.
   - **Report:** in `docs/VALIDATION.md`, Brier score and reliability diagram vs the current judgement
     model, and the backtest on at least one other storm (for example a 2024/2025 autumn storm) if ESO
     numbers exist for it.
7. **Explain the forecast in the UI** (WP09): for each segment show the four contributions (trees, wind,
   soil, terrain) as a small bar in the popup, plus `p_fail` and its P10–P90 band. Colour lines by `p_fail`
   at every zoom. Optionally add a "top 20 riskiest feeders" list for ESO.
8. **Document it** (WP00): `docs/MODEL.md §1` rewritten with the fitted coefficients, their source, the
   cross-validation result and the remaining judgement calls.

Acceptance for E: the fitted model beats the current one on the Brier score at municipality level in
cross-validation. National mast-off-air peak is 13 % ± 2 %. Every coefficient in `docs/MODEL.md` has a
source or is marked as an assumption.

## 3. Open data sources found (checked 28 Nov 2026)
Feature counts in **bold** were re-checked with `returnCountOnly` queries on 28 Nov.

| Need | Source | Access | Licence | Use |
|---|---|---|---|---|
| ESO 10 kV network, whole country | ESO public ArcGIS Online: `https://services6.arcgis.com/QCymEZHwkXArKZie/arcgis/rest/services/Uzdarytos_linijos_/FeatureServer/0` (**87,063** features; layers 0+1 ≈ 185k segments, ≈ 53,000 km), with feeder ID `LINIJOS_ID` | ArcGIS REST `query`, `f=geojson`, 2,000 per page, EPSG:3346, no account | **None stated.** Treat as publicly accessible, not open data. Credit ESO and ask before redistributing. | Real MV lines and real feeder IDs → mast→feeder mapping (B4) |
| ESO overhead lines > 20 years old | `…/senos_OL/FeatureServer/3` (**59,275** segments, ≈ 80,000 km); `ASSETTYPE` 881/902/932 are undocumented (probably voltage) | same | same | Age covariate in line risk (E1) |
| **ESO "lines through forest" danger spots** | `…/linijos_miskams/FeatureServer/0` (31.5k polygons) and `/1` (**12,481** overhead segments), each with a municipality | same | same | **Training labels / prior** for tree-on-line risk (E6) |
| ESO lines planned for undergrounding | `…/Kabeliuojamos_linijos` | same | same | Scenario "after undergrounding" |
| Full ESO 0.4/10/35 kV + cables + substations | `https://www.geoportal.lt/mapproxy/rest/services/ESO_DB_Public/MapServer` (data.gov.lt 3455) | `export`/`identify` only; `query` disabled | catalogue entry | Basemap overlay in the UI only. Do not digitise it. |
| 110/330 kV | No open Litgrid layer. Use OSM; totals for checking it: 4,966 km of 110 kV and 1,672 km of 330 kV overhead line ([Litgrid](https://www.litgrid.eu/index.php/protection-zones/129)) | — | — | Completeness check for OSM HV (B3) |
| OSM, whole country | `https://download.geofabrik.de/europe/lithuania-latest.osm.pbf` | direct file, no account | ODbL | Replaces Overpass (A2) |
| Fire stations | OSM `amenity=fire_station`: 125 in Lithuania, 97 named. **No official PAGD list with coordinates found.** | Overpass / PBF | ODbL | Depots (C) |
| PAGD incidents (per municipality, unit, cause, time) | [data.gov.lt/datasets/2793](https://data.gov.lt/datasets/2793/), API `https://get.data.gov.lt/datasets/gov/pagd/ivykiu_suvestine/Ivykis` (772k records, up to 26 Oct 2026); 22 Aug 2026: 1,096 incidents, 611 "Gamtiniai pavojai" (natural hazards) | REST, no account | CC BY 4.0 | **Per-municipality storm-impact target** (E6); PAGD unit names to name and check stations (C) |
| Road restrictions (state roads) | `https://restrictions.eismoinfo.lt/` (Via Lietuva, data.gov.lt 1250): JSON, WGS84 polylines, ~305 current events | no key; live only, no history | catalogue entry | `kind="reported"` blocked roads (D3) |
| Copernicus EMS | EMSR926 (22 Aug 2026) lists Lithuania, but all 4 AOIs are in Latvia | public API | — | Not usable for LT roads; cite it in the pitch as a gap we fill |
| **Forest stands with tree height** | VMT cadastre `https://www.geoportal.lt/mapproxy/rest/services/vmt_mkd/MapServer/1`: **1,722,196** stand polygons with species `VMR`, age `AMZ` and height `H` (m) | ArcGIS `query`, 1,000 per page, no account | licence not confirmed (data.gov.lt 3755, 3777–3779) | Tree height vs distance to line or road (E2, D1) |
| Forest boundaries, roads | GRPK, [data.gov.lt/datasets/1302](https://data.gov.lt/datasets/1302/) (`MiskasRiba`, `Kelias`) | SHP/GDB/API | CC BY 4.0 | Forest edges (E2) |
| Canopy height 1 m | Meta/WRI `https://dataforgood-fb-data.s3.amazonaws.com/forests/v1/alsgedi_global_v6_float/` (`tiles.geojson` index) | public S3 | CC BY 4.0 | Canopy height fallback outside state forests |
| Copernicus HRL Tree Cover Density / Leaf Type | CLMS | free EU Login | Copernicus | Keeps the Copernicus requirement (WP02 already plans it) |

**Calibration targets for the 22 Aug 2026 storm** (for E5/E6):
- ESO peak: **268,000 customers** without power on Saturday evening, worst in the Kaunas region; "thousands of
  line sections" damaged ([LRT](https://www.lrt.lt/naujienos/lietuvoje/2/3030011/lietuva-nusiaube-audra-elektros-neturi-183-tukst-gyventoju-atstatymas-gali-uztrukti)).
- PAGD reports that day by county: Kaunas 465, Vilnius 237, Utena 217, Alytus 191 (45 were trees on power lines).
- Restoration tail: 17,000 still off on 31 Aug, all faults to be cleared by 3 Sep ([LRT](https://www.lrt.lt/naujienos/verslas/4/3038035/eso-vadovas-elektros-atstatymo-termina-reikejo-nukelti-del-zalos-masto-ir-pazeidimu-tipu)), ~2,500 still off on 5 Sep.
- Second storm for backtesting, July 2024: ~165,000 off at peak, 106,000 a day later, 22,000 on 1 Aug, 900 on 5 Aug
  ([Baltic Times](https://www.baltictimes.com/nearly_165_000_consumers_without_power_in_lithuania_due_to_wind__rain), [LRT EN](https://www.lrt.lt/en/news-in-english/19/2333305/one-week-after-storm-900-households-in-lithuania-remain-without-power-eso)).
- Context: ESO has ~1.9 million customers. The legal clearance along 10 kV lines is only 3 m, which ESO cites
  as the main cause of tree damage. This should be written into the corridor parameter in E2.
- **Not found:** a split of ESO outages by municipality, ESO outage history, or SAIDI/SAIFI by cause. The ESO live
  fault map has undocumented JSON endpoints, live only. Ask the ESO/RRT mentors.

## 4. Order of work against the deadlines
Feature freeze is **Sun 29 Nov 11:00**; Demo Day is **Wed 2 Dec**. National scale does not fit before the freeze.

| When | Do | Why |
|---|---|---|
| **Before freeze (today → Sun 10:30 merge)** | B2 cable fix + refit intercept; C1–C2 national fire stations shown on map (Varėna dispatch uses the local subset); D1 forecast blockage for Varėna (simple version: forest roads × gust × VMT stand height, no MC correlation yet); D2 show S1 candidates dashed; E1 input fixes; E7 popup contributions; ESO 10 kV lines for Varėna only, used locally (not committed) to test B4 | Small, local and visible; fixes empty layers in the demo |
| **M2, Mon 30 Nov – Tue 1 Dec** | A1–A7 national run + choropleth; B1/B3–B5 grid data (ESO feeders nationally); E2 VMT heights + `linijos_miskams`; E3 wind direction + CERRA/stations; E4 correlated MC; E6a PAGD-incident fit | "Whole of Lithuania" story for Demo Day |
| **M3, Thu 3 – Sat 5 Dec** | E5 restoration capacity; E6 fitted coefficients + backtest; D3 live closures + manual blocking | Pilot-grade credibility with ESO/PAGD |

## 5. Who owns what
| Work | Owner | New or changed files |
|---|---|---|
| National config, OSM PBF loader, cable fix, scaling, export C09 v2 | WP00 | `config.py`, `download/get_osm.py`, `blackout/sources.py`, `blackout/model.py`, `run_pipeline.py`, `docs/CONTRACTS.md`, `docs/MODEL.md` |
| Fire-station dataset | WP00 | `download/get_fire_stations.py`, `data/raw/fire/` |
| Grid data + coverage audit + gap fill | WP04 | `blackout/grid.py`, `download/get_grid.py` (new, assign to WP04), `docs/GRID.md` |
| Canopy height, wind direction, CERRA | WP02 | `blackout/environment.py`, `download/get_era5.py`, `download/get_landcover.py` |
| Road blockage model | **WP11 (new)** | `blackout/roads.py`, `tests/test_roads.py`, `docs/ROADS.md` |
| Fitted coefficients, restoration, backtest | WP06 | `blackout/calibrate.py`, `validation/**`, `docs/VALIDATION.md` |
| National masts | WP03 | `download/get_cells.py`, `blackout/masts.py` |
| Choropleth, municipality picker, blocked-road kinds, line popups | WP09 | `web/index.html`, `web/assets/**` |

`docs/PLAN.md §2` needs the WP11 row and the new `download/get_grid.py` / `get_fire_stations.py` owners
before anyone branches.

## 6. Risks and open questions
- **Security sensitivity:** an exact national map of grid weak points and mast dependencies is sensitive
  (`docs/PLAN.md` §7, rule §8.8). Publish village- and municipality-level results; keep the segment-level
  line layer for Varėna only on the public demo, or behind a flag.
- **Repo size:** national rasters do not fit the < 25 MB commit rule. Keep them in `data/raw/` uncommitted and
  commit only `web/data/` outputs and the Varėna crops.
- **Honesty of labels:** forecast blockage is INFERRED, S1 candidates are INFERRED with "unvalidated", and
  only official feeds or field checks are REAL. A national choropleth must show which municipalities have
  thin grid data (B1).
- **Calibration targets:** PAGD incidents per municipality (open) give enough to fit the slopes roughly.
  ESO's per-municipality outages would be much better; ask ESO at mentoring, the critical path for E6.
- **ESO data licence:** ESO permitted use and publication (28 Nov, see B4). Some layers (`TIVIS_laikinas`,
  `Sutrikimai_test`) look internal; don't use those two. ESO's per-municipality outage split for 22 Aug is
  the main calibration target for E6 (WP06, `data/raw/eso_outages/`).
