# WP04 — Grid topology (which line failures de-energise which mast)

**Context.** Today a mast depends on its 5 nearest distribution segments within 3 km
(`blackout/model.py: map_masts_to_feeders`), and segments fail independently. Real outages propagate along
feeders from substations: a tree on the line 8 km upstream kills the mast too. A judge from ESO will ask.

**You own:** `blackout/grid.py` (new), `tests/test_grid.py`, `tests/fixtures/wp04/**`, `docs/GRID.md`,
`docs/handoff/WP04.md`.
**Read only:** `config.py`, `blackout/sources.py` (`power_segments()` gives `seg`), `blackout/model.py`,
`data/raw/osm/power.gpkg` (has `power=substation` polygons/points, `line`, `minor_line`, `voltage`).

## Contract C04
`feeders(masts, seg) -> list[list[int]]` (positional indices into `seg`; empty list = unknown),
`substations() -> GeoDataFrame | None`.

## M1 (Sat 20:00)
1. Build a `networkx` graph from `seg` (snap endpoints within 20 m). Identify substations from OSM;
   treat HV/EHV as always energised sources feeding MV via substations.
2. For each mast: nearest MV/LV segment (≤ 3 km), then the shortest path through the MV graph to the nearest
   substation; return all segment indices on that path. If no path, return `[]`.
3. Tests on a toy grid (1 substation, branching feeder, 3 masts) with known expected paths.

## M2 (Tue 12:00)
- Rural LV gaps: where a mast has no MV segment within 3 km, infer a straight "virtual feeder" to the
  nearest substation following roads (OSM roads graph in `data/raw/osm/roads.graphml`), mark it `inferred`.
- `docs/GRID.md`: share of masts with a mapped path, mean feeder length, examples on a map image.

## M3 — importer stub for an ESO-provided feeder table (CSV schema documented) for the pilot.

**Acceptance:** `feeders()` returns non-empty paths for ≥ 60 % of masts on Varėna data; tests pass;
hand-off note gives WP00 the one-line swap in `run_pipeline.py`.
