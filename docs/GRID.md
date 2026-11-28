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

## 4. Known Limits
- OpenStreetMap `power=line/minor_line` omits many rural low-voltage spur lines and lacks feeder switching/recloser state (normally open tie switches are unknown without ESO data).
- When `web/data/lines.geojson` is used standalone (which filters `p_fail >= 0.02`), segments below 2% failure probability are omitted; full `src.power_segments()` in the pipeline includes all 1,242 segments.
