# WP03 — Masts, operators and coverage

**Context.** The core claim: a village loses 112 only when *every* mast covering it — of any operator — is
off air (EU 112 calls use any network). Today masts come from OSM with `operator: unknown` and a fixed 5 km
radius, so the cross-operator story is invisible and some OSM "masts" may be TV/radio towers.

**You own:** `download/get_cells.py`, `blackout/masts.py` (new), `data/raw/cells/**`, `tests/test_masts.py`,
`tests/fixtures/wp03/**`, `docs/MASTS.md`, `docs/handoff/WP03.md`.
**Read only:** `config.py`, `blackout/sources.py` (`masts()`, `_masts_from_opencellid()` show the current
logic you will supersede), `data/raw/osm/masts.gpkg`, `data/raw/dem/copernicus_dem_area.tif`.

## Contract C03
`load_masts() -> GeoDataFrame[mast_id, operator, coverage_m, n_cells, source, geometry] | None` (EPSG:3346,
no `battery_h`), `coverage_matrix(villages, masts) -> bool ndarray | None`.

## M1 (Sat 20:00)
1. OpenCelliD (needs `OPENCELLID_TOKEN` in `.env`): download MCC 246 file; if `get_cells.py`'s guessed URL
   fails, document the working manual route. Never commit the token.
2. Cluster cells per network code within 250 m into sites; operator from MNC (verify 01/02/03 =
   Telia/Bitė/Tele2 with a source URL); coverage from median cell `range`, clipped 1.5–10 km.
3. Merge with OSM masts: OSM mast within 300 m of a cell site → `source: merged`; OSM-only masts kept as
   `operator: unknown`, `source: osm`, and filter non-mobile towers (`tower:type` broadcast etc.).
4. `note("masts", "PARTIAL", ...)` with counts per operator. Tests on a 20-row fake cell CSV.

## M2 (Tue 12:00)
- `coverage_matrix`: radius rule refined by DEM line-of-sight (mast height 40 m, phone 1.5 m, sample the
  profile every 100 m). Document the method and its limits.
- `docs/MASTS.md`: counts per operator, share of villages covered by ≥ 2 operators (the redundancy number for the pitch).

## M3 — compare with RRT published coverage maps if available; per-operator validation table.

**Acceptance:** masts in the map have real operators; the redundancy statistic is in `docs/MASTS.md`;
OpenCelliD credited (CC BY-SA) in the hand-off note for WP09/WP00.
