# WP02 — Environment: ERA5 storm forcing, Copernicus forest, real storm onset

**Context.** Line-failure risk depends on forest along lines, storm gusts, soil wetness and terrain. Today
wind is SIMULATED (uniform 28 m/s, invented west→east front), soil unused, onset time assumed
(`2026-08-22T12:00Z`), forest from OSM. This WP makes the storm real Copernicus data.

**You own:** `download/get_era5.py`, `download/get_landcover.py` (new), `blackout/environment.py` (new),
`data/raw/era5/**`, `data/raw/clms/**`, `tests/test_environment.py`, `tests/fixtures/wp02/**`,
`docs/ENVIRONMENT.md`, `docs/handoff/WP02.md`.
**Read only:** `config.py`, `blackout/sources.py` (see how `wind()`, `soil_wetness()`, `forest_exposure()` work
today — you replace them via C02, you do not edit them).

## Contract C02 (implement exactly)
`storm_forcing(seg) -> {"gust_ms","onset_h","soil_z","source"} | None`, `forest_fraction(seg) -> ndarray | None`,
`forest_raster() -> (bool ndarray, Affine, CRS) | None`, `storm_onset_utc() -> str | None`.

## M1 (Sat 20:00)
1. Make `download/get_era5.py` work (CDS account; licence accepted on both dataset pages; `%USERPROFILE%\.cdsapirc`).
   Variables: `10m_wind_gust_since_previous_post_processing` (+ u/v), ERA5-Land `volumetric_soil_water_layer_1`,
   21–23 Aug 2026, area = `config.BBOX` + 0.5°. NetCDF names in new CDS: `fg10`, `valid_time`.
2. `storm_forcing`: peak gust per segment (nearest grid cell), onset = hour of peak relative to T+0,
   soil anomaly z-score clipped to ±1. `note("wind", "REAL", "Copernicus ERA5 ...")`.
3. `storm_onset_utc`: time the district-max gust first exceeds 20 m/s; cross-check with LHMT/LRT reports
   and put the URLs in `docs/ENVIRONMENT.md`.
4. Tests with a 3×3-cell synthetic NetCDF fixture.

## M2 (Tue 12:00)
- `download/get_landcover.py`: Copernicus CLMS High Resolution Layer Tree Cover Density (latest year, 10 m;
  land.copernicus.eu, EU Login) cropped to `config.BBOX` → `data/raw/clms/tcd_area.tif` (< 25 MB, commit it).
  Fallback if CLMS is unreachable: ESA WorldCover 10 m tree class (public AWS bucket), labelled PARTIAL.
- `forest_fraction` = mean tree cover/100 along the 30 m corridor; `forest_raster` = TCD ≥ 30 % on any grid.

## M3 — ice/snow-load variant (ERA5 2 m temperature + precipitation) for winter storms.

**Acceptance:** with your module, the pipeline's provenance shows `wind: REAL`, `forest: REAL`; docs list
sources and the onset time evidence.
