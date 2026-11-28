# WP04 — Distribution Grid Topology (`blackout/grid.py`)

## 1. Purpose
In the baseline model (`blackout/model.py:map_masts_to_feeders`), each mast depends only on its 5 nearest distribution segments within 3 km. In real storm outages, a tree falling on an upstream medium-voltage trunk 8 km away from a mast still de-energizes every downstream mast on that feeder. `blackout/grid.py` builds a topological graph from substations/HV junctions down to each mast.

## 2. Algorithm (Contract C04)
1. **Graph construction:** Extract all distribution segments (`LV/MV`, `MV`, `MV?`, `proxy`). Snap segment endpoints within `20 m` (`SNAP_TOL_M`) into topological graph nodes weighted by segment length.
2. **Energized sources:** Treat OSM `power=substation` centroids (`substations()`) AND `HV`/`EHV` line junctions within `50 m` (`HV_JOIN_TOL_M`) as always-energized source nodes.
3. **Shortest feeder path:** For each mast within `3,000 m` (`config.MAST_FEED_MAX_M`) of a distribution segment, run multi-source Dijkstra from all energized sources to that mast's terminal segment and return the ordered list of positional `seg` indices. Unreachable masts return `[]` so WP00 falls back gracefully to `k`-nearest segments.
4. **Virtual feeder fallback (M2):** `virtual_feeder_along_roads()` traces the shortest drivable road path from a mast to the nearest substation when no mapped MV line lies within 3 km (`inferred: True`).

## 3. ESO Feeder CSV Schema (M3)
`import_eso_feeder_csv(path)` accepts operator-provided feeder mappings with columns:
`mast_id,substation_id,feeder_id,seg_ids` (where `seg_ids` is a semicolon-separated list of integer segment IDs, e.g. `12;13;18`).

## 3b. ESO 10 kV network (PLAN_V2 B4, 28 Nov 2026)
`download/get_grid.py` pages through ESO's public ArcGIS layers (EPSG:3346, 2,000 per page; ESO permitted use
and publication, credit "ESO") into gitignored `data/raw/grid/`:

| File | Layer | Features | km |
|---|---|---|---|
| `eso_10kv.gpkg` | `Uzdarytos_linijos_/0,1` (10 kV, feeder ID `LINIJOS_ID`) | 185,010 | 53,259 |
| `eso_old_overhead.gpkg` | `senos_OL/3` (overhead, > 20 years) | 59,275 | 80,080 |
| `eso_forest_lines.gpkg` | `linijos_miskams/1` (overhead lines through forest) | 12,481 | 20,523 |

For comparison, OSM maps about 13,000 km of power line in all of Lithuania (10,506 km `line`, 1,961 km
`minor_line`, 559 km `cable`).

- `eso_lines()` returns the 10 kV segments of the study area with `feeder_id`, `age_old` and `eso_flag`.
  The last two are set when the segment midpoint lies within 5 m of a `senos_OL` or `linijos_miskams` segment.
- `eso_feeders(masts, seg)` maps each mast to its nearest ESO segment within `MAST_FEED_MAX_M` and returns
  **every** segment on that feeder. A fault anywhere on a radial feeder trips its breaker; sectionalisers are
  not modelled. In Varėna this gives 88 of 91 masts a feeder, against 41 with the OSM topology.
- `nameasset` holds node-to-node names (`TR9-TR47`, `OLS_Mž226-…`). It does not say whether a segment is
  overhead or cable, so every ESO segment is class MV and its forest share sets its risk.
- `python -m blackout.grid --coverage` writes `data/processed/grid_coverage.csv`: km by OSM class and ESO
  10 kV per municipality, with km per 100 km². This shows where OSM alone would be too thin (B1).
- `ASSETTYPE` in `senos_OL` (881/902/932) is undocumented; ask ESO. The layers `TIVIS_laikinas` and
  `Sutrikimai_test` are never used.

## 4. Known Limits
- OpenStreetMap `power=line/minor_line` omits many rural low-voltage spur lines and lacks feeder switching/recloser state (normally open tie switches are unknown without ESO data).
- When `web/data/lines.geojson` is used standalone (which filters `p_fail >= 0.02`), segments below 2% failure probability are omitted; full `src.power_segments()` in the pipeline includes all 1,242 segments.
