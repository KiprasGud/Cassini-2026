# Environment forcing (WP02): storm gusts, soil, onset, forest

Module: `blackout/environment.py` (contract C02). Downloader: `download/get_era5.py`.

## Sources
| Layer | Source | Access | Status when present |
|---|---|---|---|
| Gust field | Copernicus ERA5 hourly single levels, `10m_wind_gust_since_previous_post_processing` → NetCDF variable `fg10` (GRIB `10fg`, paramId 49, stepType `max`) — https://cds.climate.copernicus.eu/datasets/reanalysis-era5-single-levels | CDS account + licence + `.cdsapirc` | REAL |
| Soil wetness | Copernicus ERA5-Land `volumetric_soil_water_layer_1` → `swvl1` — https://cds.climate.copernicus.eu/datasets/reanalysis-era5-land | same | REAL |
| Station gusts (onset evidence) | LHMT (Lithuanian Hydrometeorological Service) open API, hourly AMS observations incl. `windGust` — https://api.meteo.lt/ (endpoint `/v1/stations/{code}/observations/{YYYY-MM-DD}`) | **no account**; CC BY-SA 4.0, credit "LHMT"; ≤180 req/min; last 10 years of station data | REAL (point observations) |
| Tree cover | Copernicus CLMS Tree Cover Density (`data/raw/clms/tcd_area.tif`), M2 | EU Login | REAL |

### New-CDS NetCDF layout (what the loader expects)
Dims `valid_time, latitude, longitude`; scalar coords `number`, `expver` (dropped on load). Since the
new CDS converter splits variables by GRIB `stepType`, a request mixing `fg10` (max) with `u10/v10`
(instant) comes back as **a zip of several .nc files even with `download_format: unarchived`**
(ECMWF: "GRIB to netCDF conversion on new CDS and ADS systems", https://confluence.ecmwf.int/x/uhDeGg).
`get_era5.py` therefore requests `fg10` alone (`era5_wind.nc`, plain NetCDF) and `u10/v10` separately
(`era5_wind_uv.nc`); the loader still accepts the zip form and the old-CDS `time` dimension.
Accepted gust names: `fg10`, `i10fg` (instantaneous gust), `gust`, `p10fg`.

## Method
- `storm_forcing(seg)`: nearest ERA5 cell to each segment midpoint; `gust_ms` = max over 21–23 Aug;
  `onset_h` = hour of that peak minus `config.STORM_START_UTC`, clipped to 0..HORIZON_H;
  `soil_z` = spatial z-score of mean `swvl1` across segments, clipped to −1..1 (0 + SIMULATED note if
  ERA5-Land missing). Returns None without `era5_wind.nc`.
- `storm_onset_utc()`: first hour the **district-max** ERA5 gust (cells inside `config.BBOX`) is
  ≥ 20 m/s; if never reached, first hour ≥ 15 m/s (and the note says so); else time of the peak.
  Without ERA5 it uses the LHMT stations inside `config.BBOX` the same way.
- `forest_fraction(seg)` / `forest_raster()`: mean TCD/100 along the line (points every 100 m);
  mask TCD ≥ 30 %. None without the raster. Sentinel-1 change detection and validation prefer the
  CLMS raster reprojected to the S1 grid; without it they use the available OSM forest polygons.
  Change detections are inferred from satellite observations, not verified field damage.

## Storm onset evidence (22 Aug 2026) — real observations, fetched 2026-11-28
`python download/get_era5.py --lhmt` → `data/raw/era5/lhmt_obs.json` (13 stations within BBOX ± 0.5°;
only 4 report `windGust`). Hourly values from https://api.meteo.lt/v1/stations/<code>/observations/2026-08-22 :

| Station (lon, lat) | max gust | at (UTC) | first ≥ 15 m/s | first ≥ 20 m/s |
|---|---|---|---|---|
| Varėnos AMS (24.552, 54.248) — inside study area | 18.3 m/s | 11:00 | 10:00 | never |
| Lazdijų AMS (23.511, 54.232) | 24.3 m/s | 12:00 | 09:00 | 09:00 |
| Kauno AMS (23.836, 54.884) | 25.9 m/s | 14:00 | 10:00 | 11:00 |
| Vilniaus AMS (25.107, 54.626) | 21.2 m/s | 14:00 | 10:00 | 11:00 |

Varėna AMS hourly gust on 22 Aug: 11.6 (06 UTC) … 12.9 (09) → 17.0 (10) → 18.3 (11) → 15.5 (12)
→ 16.3 → 17.7 (14) → 16.4 → 13.2 (16) → ≤ 11.9 after 17 UTC.

**Suggested `config.STORM_START_UTC = "2026-08-22T10:00:00"`** (station-based; current value 12:00).
Re-run `python -m blackout.environment` once ERA5 is downloaded; ERA5 takes precedence.

Caveats: AMS `windGust` is the hourly max gust at one point; ERA5 `fg10` is a grid-cell
parameterised gust (≈31 km cells) and will differ. The model's current fallback gust
(`config.FALLBACK_GUST_MS = 28`) is well above what Varėna AMS measured (18.3 m/s), so
`RISK_INTERCEPT` / `B_GUST` must be recalibrated (WP06) when real gusts are switched on.

Press reports to cross-check timing (not used as numbers here):
- https://abcnews.com/International/wireStory/powerful-storm-hits-baltic-countries-killing-2-leaving-135879854
- https://www.accuweather.com/en/severe-weather/deadly-storm-leaves-half-a-million-without-power-in-poland-baltics/1926845
