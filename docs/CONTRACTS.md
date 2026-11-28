# Contracts between work packages

Every work package (WP) builds against these interfaces, not against each other's code. If you need a
contract changed, say so in your hand-off note; **only WP00 edits this file**. Contract version: **v1
(2026-11-28)**.

## 0. Shared conventions
| Item | Rule |
|---|---|
| Internal CRS | `config.METRIC_CRS` = `EPSG:3346` (LKS94, metres). All GeoDataFrames passed between modules use it. |
| Export CRS | `EPSG:4326`, only in `web/data/` (written by WP00). |
| Study area | `config.BBOX` (lon/lat box) and `data/raw/osm/area.gpkg` (municipality polygon). |
| Time axis | Hours after `config.STORM_START_UTC` (T+0). Simulation grid `T = 0..HORIZON_H step STEP_H`; web series are hourly 0..36 (37 values). |
| Randomness | Use `blackout.sources.rng(offset)` with a WP-specific offset (WPxx → offset `xx*100`). |
| Provenance | `blackout.sources.note(layer, status, source, detail)`; status ∈ REAL, PARTIAL, INFERRED, SIMULATED. |
| Missing inputs | Return `None` (or the documented fallback) — never raise because optional data is absent. |
| Outputs on disk | `data/processed/<wp-name>_*.{json,geojson,gpkg,tif}`; never write to `web/data/` (WP00 does). |

## 1. Core objects (owned by WP00, read by everyone)
**Line segments** `seg` — `blackout.sources.power_segments()`
`GeoDataFrame[seg_id:int, vclass:str ∈ {LV/MV, MV, MV?, HV, EHV, proxy}, geometry:LineString]`, ~1 km each.

**Masts** — `blackout.sources.masts()` (until WP03 lands)
`GeoDataFrame[mast_id:str "M###", operator:str, coverage_m:float, n_cells:int, battery_h:float, geometry:Point]`
Optional `backhaul_parent` names another `mast_id`; a missing value means the dependency is unknown, not absent.

**Villages** — `blackout.sources.villages()`
`GeoDataFrame[village_id:str "V###", name:str, place:str, population:int, geometry:Point]` (inside municipality)

**Simulation output** — `blackout.model.simulate(...) -> (T, down, masts)` where
`down: bool ndarray (n_masts, N_SIMULATIONS, len(T))` = mast off air.

## 2. Contracts per work package

### C01 — Galileo OSNMA (WP01)
Files written by `python osnma/run_osnma.py ...`:
- `data/processed/osnma_status.json`
  `{input:str, subframes:int, authenticated:bool, max_authenticated_satellites:int, ttfaf_s:int|null,
    osnmalib_final_state:str, status_log:str}` ← already read by `blackout/dispatch.py`; keep these keys.
- `data/processed/osnma_track.geojson` (new, optional) — Points EPSG:4326 with properties
  `{t_utc:str ISO8601, osnma:str ∈ AUTHENTICATED|UNAUTHENTICATED|FAILED, n_auth_sats:int, source:str}`.

### C02 — Environment: storm forcing + land cover (WP02)
Module `blackout/environment.py`:
```python
def storm_forcing(seg) -> dict | None
    # {"gust_ms": ndarray(len(seg)), "onset_h": ndarray(len(seg)) hours after T+0,
    #  "soil_z": ndarray(len(seg)) in -1..1, "source": str}
def forest_fraction(seg) -> ndarray | None   # 0..1 share of the 30 m corridor that is forest
def forest_raster() -> tuple[ndarray(bool), Affine, CRS] | None   # forest mask for WP05 (optional)
def storm_onset_utc() -> str | None          # best estimate of real onset, ISO8601, with source in note()
```

### C03 — Masts and coverage (WP03)
Module `blackout/masts.py`:
```python
def load_masts() -> GeoDataFrame | None
    # columns: mast_id "M###", operator str (Telia|Bitė|Tele2|unknown), coverage_m float,
    #          n_cells int, source str (opencellid|osm|merged), geometry Point EPSG:3346
    # MUST NOT set battery_h (WP00 does).
def coverage_matrix(villages, masts) -> ndarray(bool) (n_villages, n_masts) | None
    # True if the mast serves the village (may use DEM line-of-sight); None -> WP00 uses radius rule.
```

### C04 — Grid topology (WP04)
Module `blackout/grid.py`:
```python
def feeders(masts, seg) -> list[list[int]]
    # for each mast row: positional indices into seg of every segment whose failure de-energises the mast
    # (path from its substation). Empty list = unknown (WP00 falls back to k-nearest).
def substations() -> GeoDataFrame | None    # Point, columns sub_id, voltage
```

### C05 — Sentinel-1 change (WP05)
Module `blackout/s1_change.py` — keep these signatures stable:
```python
change_raster() -> (changed:bool ndarray, transform, crs, forest:bool ndarray) | None
fraction_changed(gdf, ch, grid=None) -> ndarray
road_fractions(gdf, ch) -> (adjacent_change:ndarray, near_forest:ndarray)
changed_points(ch, step_px=1, limit=4000) -> GeoDataFrame
render_pngs(out_dir, bbox) -> {"pre","post","dates","bounds"} | None
```
New optional: `validation_report() -> dict` written to `data/processed/s1_validation.json`.

### C06 — Calibration and validation (WP06)
Writes `data/processed/calibration.json`:
```json
{"version": 1, "params": {"RISK_INTERCEPT": -5.5, "B_FOREST": 3.0, "B_GUST": 0.20,
  "B_SOIL": 0.6, "B_ELEV": 0.25, "RESTORE_MEDIAN_H": 20.0, "FUEL_H": 36},
 "metrics": {"...": 0}, "evidence": [{"claim": "...", "url": "..."}]}
```
Only keys present are applied by WP00. Validation data lives in `validation/` (CSV with sources).

### C07 — EWSS / CAMF (WP07)
Module `blackout/ewss.py`:
```python
def encode_camf(alert: dict) -> str      # hex string of the CAMF message bits
def decode_camf(hex_str: str) -> dict    # inverse; round-trip must preserve the encodable fields
FIELDS: list[dict]                       # name, bit length, meaning, spec reference
```
`alert` = one item of `web/data/alerts.json`:
`{status, format, sender, hazard, severity, onset_utc, area:{village, village_id, radius_km}, probability,
instruction_lt, instruction_en}` (+ optional `lon`, `lat` added by WP00).

### C08 — Village resilience node (WP08)
- Node → server: `POST /node` JSON `{node_id, lon, lat, mains:bool, battery_pct:0..100, ts_utc, osnma?:str}`
- Server writes `data/processed/nodes.json` = list of the latest message per node.
- Optional CLI `python -m node.sim --nodes 5` emits fake messages labelled `"simulated": true`.

### C09 — Web map (WP09)
Reads only `web/data/*`. Must tolerate any optional key being absent. Current files and keys:
| File | Key fields |
|---|---|
| `meta.json` | area, bbox, storm, storm_start_utc, simulations, hours, expected_people_without_112[37], expected_people_without_112_plan[37]?, peak_people_without_112{no_plan,plan}?, people_hours_avoided_0_36?, people_kept_connected?, headline_intervals?, blocked_roads_by_kind{kind:n}?, detours{legs, blocks_avoided, crossed, min_p_block}?, scenario{kind:'forecast', issued_utc, start_utc, storm_in_forecast, onset_utc, onset_lead_h, ensemble_onset_utc, status (calm|watch|warning), p_storm, p_storm_any, ensemble, peak_gust_ms, peak_gust_utc, forecast_peak_gust_ms, hours, forecast_days, source, daily[{date, gust_max, wind_mean, precip_mm, t_min, t_max, hours, partial}]?}? (forecast runs only), national ("national.json" when a national run exists)?, villages, masts (inside the area), masts_modelled?, masts_at_risk?, expected_masts_down[37]?, crews[], s1_images{pre,post,dates,bounds}?, provenance{layer:{status,source,detail}} |
| `villages.geojson` | village_id, name, place, population, n_masts_covering, baseline_no_coverage, p_silent_12h, p_silent_24h, median_silent_start_h, expected_silent_h, vulnerability, priority, p_series (JSON text, 37), p_series_plan?, p_silent_24h_plan? |
| `masts.geojson` | mast_id, operator, coverage_m, battery_h, p_grid_loss, p_silent_any, deadline_h, feeder_mapped, p_down_series (JSON text), p_down_series_plan? |
| `lines.geojson` | seg_id, vclass (LV/MV, MV, HV, EHV, UG = underground cable, proxy), p_fail, forest, gust, onset_h; v2 (optional): class_inferred, voltage, p_fail_p10, p_fail_p90 (storm-severity band), c_forest, c_gust, c_soil, c_elev (logit contributions), later age_old, eso_flag, feeder_id |
| `routes.geojson` | crew, depot, seq, mast_id, operator, depart_h, arrive_h, deadline_h, on_time, people_value, osnma, avoided_blocks?, avoided_p_max?, avoided_ids? (comma-separated block_id), detour_min?, crossed_ids? (likely blocks still on the route) |
| `detours.geojson` (optional) | the naive fastest path a crew did not take because it crosses likely blocked roads: crew, mast_id, avoided_blocks, avoided_p_max, avoided_ids, detour_min |
| `depots.geojson` | name (never the bare "fire_station"); v2: kind (PGT state / UK municipal / other), municipality, source (osm, osm+pagd, geocoded, simulated), crews |
| `blocked_roads.geojson` | v2: block_id? ("<node>-<node>", links routes/detours), kind (forecast, s1_candidate, s1_confirmed, reported, manual), p_block (forecast only), cleared_by_h, blocked (true = removed from routing) |
| `s1_change.geojson`, `alerts.json`, `s1_pre.png`, `s1_post.png` | see files |
| `national.json` (optional, national run) | scope, detail_area, hours, municipalities_run, municipalities_total, population, masts, expected_people_without_112[37], expected_people_without_112_plan[37], peak_people_without_112{no_plan,plan}, people_kept_connected, expected_masts_down[37], peak_mast_share, provenance_by_layer{layer:{status:n}}, municipalities[{slug, name, status, detail, population, villages, masts, masts_at_risk, peak_people_without_112, people_kept_connected, expected_people_without_112[37], expected_people_without_112_plan[37], expected_masts_down[37], peak_mast_share, blocked_roads_by_kind, crews, provenance_status}] |
| `municipalities.geojson` (optional) | slug, name, peak_no_plan, peak_plan, population, peak_mast_share, detail (simplified polygons) |
| `fire_stations.geojson` (optional) | name, kind, municipality, source, crews (every station in Lithuania) |
| `m/<slug>/*` (optional) | the full file set above for one municipality (`#m=<slug>` in the page URL); `web/data/` itself is Varėna |
| `forecast/latest.json`, `forecast/index.json` (optional, local; `run_forecast.py`) | latest: {run, issued_utc, path ("forecast/<run>/"), status_counts{warning,watch,calm}, municipalities_run, peak_people_without_signal, first{slug, name, forecast_status, onset_utc, first_loss_utc, first_loss_village, p_storm}, generated_utc}; index: {runs: [latest-shaped entries, newest first, at most 20]}. The page opens the latest run by default (`#src=live`) |
| `forecast/<run>/national.json` | as `national.json` with scope "forecast", run, issued_utc, status_counts, and per municipality: forecast_status, p_storm, p_storm_any, onset_utc, onset_from (forecast/ensemble), start_utc, forecast_peak_gust_ms, peak_gust_utc, daily[]? (as meta.scenario.daily), first_loss_h, first_loss_utc, first_loss_village, villages_likely_cut_off; status "ok", "not_run" (calm, not run; older runs say "calm") or "failed". Each municipality has its own T+0 (its storm onset). `forecast/<run>/municipalities.geojson` adds forecast_status, p_storm, onset_utc, first_loss_utc; `forecast/<run>/m/<slug>/*` is the full file set. Run ids are `YYYYMMDDTHHZ`, or `YYYYMMDDTHHZ-<n>` for a second run in the same hour. `forecast/index.json` has runs[] and last_attempt{utc, error}? (error = the last refresh failed; the live run is older). Hash `m=lt` = All Lithuania (no municipality loaded) |
| `plans/<id>/*` (optional, local; `serve.py`) | an operator re-plan: the full file set plus `plan.json` {id, origin (data folder it was made from), slug, scenario, created_utc, inputs{depots[{name, crews, generators}], mobilise_h, fuel_h}, state} and `inventory.json`. Page: `#src=plan&op=<id>` |
| `api/*` (only with `serve.py`) | GET api/status {server:'mobile-signal-ops', version, job, latest, plans[], areas_root}; POST api/plan {base, depots, mobilise_h?, fuel_h?} -> job; POST api/refresh -> job; GET api/jobs/<id> {state, log_tail, base}. Static hosting has no api/: the page hides the resources editor |
| future (WP00 adds when ready) | `osnma_track.geojson` (C01), `nodes.json` (C08), `alerts.json[*].camf_hex` (C07) |

`headline_intervals` is optional. Its `peak_no_plan`, `peak_plan`, `people_hours_avoided_0_36`, and
`people_kept_connected` objects have `p10`, `p50`, `p90` values across individual Monte Carlo runs.
They are conditional on fixed input parameters, not intervals for parameter uncertainty; peak percentiles
are per-run maxima, not the maximum of the ensemble-mean time series.

### C10 — Business documents (WP10)
Markdown only, in `docs/` files it owns and `pitch/`. Numbers must cite a URL or `web/data/meta.json`.
