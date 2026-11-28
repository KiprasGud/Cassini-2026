# Getting the data

## Experimental isolated area profiles

Set `CASSINI_PROFILE` to a JSON file before starting the pipeline or download scripts. All three
data paths become `data/areas/<id>/raw`, `processed` and `web/data`; the default demo remains untouched.
The profile requires an identifier, study-area name and OSM query, WGS84 bbox, storm name/start, three
Sentinel-1 date windows and relative orbit, and ERA5 year/month/days. For example, this is a **schema
illustration only**, not a verified district, storm or satellite acquisition:

```json
{"id":"example", "area_name":"Example", "area_osm_query":"Example, Lithuania",
 "bbox":[23.0,54.0,24.0,55.0], "storm_name":"Example storm", "storm_start_utc":"2025-08-22T09:00:00Z",
 "s1_early":["2025-08-14","2025-08-14"], "s1_pre":["2025-08-20","2025-08-20"],
 "s1_post":["2025-08-26","2025-08-26"], "s1_relative_orbit":153,
 "era5_year":"2025", "era5_month":"08", "era5_days":["21","22"]}
```

PowerShell: `$env:CASSINI_PROFILE = 'C:\path\to\profile.json'`, then run the desired download and
pipeline commands. Remove the variable to return to the default: `Remove-Item Env:CASSINI_PROFILE`.
The EPSG:3346 metric CRS and several assumptions are Lithuania-specific. A second-district run has **not**
yet been performed; verify inputs, satellite dates/orbit and calibration rather than treating this schema
or a fallback-generated output as evidence of generalisation.

For containers, run `docker compose up --build web` for the web demo, or
`docker compose --profile pipeline run --rm pipeline` to run the pipeline with local `data/` and
`web/data/` mounted. The optional node service uses `docker compose --profile node up node` and requires
`NODE_KEYS_JSON` containing per-node secrets; see [NODE.md](NODE.md). Supply the same raw inputs as a
local pipeline run. The image does not include credentials or ignored raw data.

Everything lands in `data/raw/` (gitignored — each teammate downloads their own). Keys go in `.env`
(copy `.env.example`), never in code or chat. Priority: 🔴 essential · 🟡 improves · ⚪ pilot only.

Optional operational inputs belong in `data/raw/osm/` (or the corresponding profile's raw directory).
`depot_inventory.json` contains `{"source":"https://...", "depots":[{"name":"station name",
"crews":2, "generators":3, "connectors":["type-x"]}]}`. Names must match loaded depots; omitted
depots use simulated fallback capacity. `backhaul_links.json` contains `{"source":"https://...",
"links":[{"child":"mast-id", "parent":"hub-mast-id"}]}`; IDs must match loaded masts and links
must be acyclic. These examples illustrate the schema, not actual inventories or topology. Supplied
records are labelled INFERRED until independently verified; missing backhaul links are unknown.

| | Data | How | Output |
|---|---|---|---|
| 🔴 | OSM power, masts, roads, villages, facilities, forest | `python download/get_osm.py` | `data/raw/osm/` |
| 🔴 | Sentinel-1 pre/post | set dates in `config.py`, then `python download/get_s1.py` | `data/raw/s1/pre.tif`, `post.tif` |
| 🔴 | OpenCelliD cells (MCC 246) | `python download/get_cells.py` or manual download | `data/raw/cells/246.csv.gz` |
| 🔴 | Galileo recording | GnssLogger app → `python osnma/run_osnma.py --gnsslogger FILE` | `data/processed/osnma_status.json` |
| 🟡 | Copernicus DEM | `python download/get_dem.py` | `data/raw/dem/*.tif` |
| 🟡 | ERA5 gusts + soil | `.cdsapirc` + `python download/get_era5.py` | `data/raw/era5/*.nc` |
| 🟡 | Tree Cover Density | manual, CLMS (below) | `data/raw/clms/*.tif` |
| 🟡 | GHSL population | manual (below) | `data/raw/ghsl/*.tif` |
| 🟡 | ESO 10 kV lines, feeders, old lines, forest danger spots | `python download/get_grid.py --bbox` (public ArcGIS, no account) | `data/raw/grid/eso_*.gpkg` |
| 🟡 | ESO outages per municipality, 22 Aug 2026 | file supplied by ESO to the team | `data/raw/eso_outages/` |
| 🟡 | National fire stations (OSM + PAGD names) | `python download/get_fire_stations.py` | `data/raw/fire/fire_stations.gpkg` |
| ⚪ | Operator mast/battery data, RRT coverage | ask RRT mentors | — |

## Step by step

**Sentinel-1 dates.** Open https://browser.dataspace.copernicus.eu, zoom to the study area, choose
Sentinel-1 IW GRD, look at 15–21 Aug 2026 and 23–29 Aug 2026. Pick one pass before and one after with the
same orbit direction. Put the date windows and direction into `config.py` (`S1_PRE`, `S1_POST`,
`S1_ORBIT_DIRECTION`). Needs `CDSE_CLIENT_ID` / `CDSE_CLIENT_SECRET` in `.env` — create an OAuth client at
https://shapps.dataspace.copernicus.eu/dashboard/ → User settings → OAuth clients.

**ERA5.** Accept the licence (Download tab, bottom) on
https://cds.climate.copernicus.eu/datasets/reanalysis-era5-single-levels and
https://cds.climate.copernicus.eu/datasets/reanalysis-era5-land. Create `%USERPROFILE%\.cdsapirc`:
```
url: https://cds.climate.copernicus.eu/api
key: <key from https://cds.climate.copernicus.eu/profile>
```
Requests are queued; check https://cds.climate.copernicus.eu/requests.

**Tree Cover Density (CLMS).** https://land.copernicus.eu/en/dataset-catalog → search "Tree Cover Density",
latest year, 10 m → Download → area Lithuania (or draw the box) → GeoTIFF. Same for "Forest Type". The link
comes by e-mail; put the .tif files in `data/raw/clms/`.

**GHSL population.** https://human-settlement.emergency.copernicus.eu/download.php?ds=pop → epoch 2025,
100 m, WGS84 if offered → click the tile over southern Lithuania → unzip the .tif into `data/raw/ghsl/`.

**OpenCelliD.** Put `OPENCELLID_TOKEN` in `.env` and run `python download/get_cells.py`. If it fails, log in
at https://opencellid.org → Downloads → MCC 246 → save as `data/raw/cells/246.csv.gz`.
Network codes assumed: 01 Telia, 02 Bitė, 03 Tele2 (verify).

**Galileo (OSNMA).**
1. Android phone, install GnssLogger:
   https://play.google.com/store/apps/details?id=com.google.android.apps.location.gps.gnsslogger
2. Developer options → enable "Force full GNSS measurements". In GnssLogger settings enable Raw and
   **Navigation messages**, log to file.
3. Record ≥30 min outdoors, open sky, standing still. Copy the .txt to `data/raw/gnss/`.
4. `pip install -r osnma/OSNMA/requirements.txt` (after the first run clones OSNMAlib), then
   `python osnma/run_osnma.py --gnsslogger data/raw/gnss/<file>.txt` (add `--chipset mediatek` for
   MediaTek phones). Test the setup first with `python osnma/run_osnma.py --sample`.
   The official public key (ID 2, valid from 2025-12-10) and Merkle tree come with OSNMAlib; a GSC account
   is only needed if you want to fetch them yourself.

Then re-run `python run_pipeline.py`. The provenance table on the map turns from SIMULATED to REAL as data
arrives.

## Weather forecast for operations (no account)
```
python download/get_forecast.py      # 7 days, every area profile + data/raw/forecast (district)
python run_forecast.py --all         # fetch + model for all 60 municipalities -> web/data/forecast/<run>/
python run_pipeline.py --scenario forecast   # district only -> web/data/scenarios/today/
```
Sources:
- Open-Meteo forecast API (`api.open-meteo.com/v1/forecast`, "best_match" models)
- Open-Meteo ensemble API (`ensemble-api.open-meteo.com/v1/ensemble`, `ecmwf_ifs025`, 51 members)

Both are CC BY 4.0; credit "Weather data by Open-Meteo.com". A full fetch is about 400 grid points; the free tier
allows about 600 location-calls a minute, so the script waits and retries on HTTP 429. Operations, scheduling and
logs: [OPERATIONS.md](OPERATIONS.md).

## National run (all 60 municipalities)
1. `python download/get_osm.py --pbf`: Geofabrik `lithuania-latest.osm.pbf` (extract of 2026-11-28 01:50 UTC,
   ODbL) to `data/raw/osm_lt/` (layers, `municipalities.gpkg`, `eldership.gpkg`, road network parquet).
2. `python download/get_grid.py` (ESO 10 kV, about 10 min; ESO permitted use and publication, credit "ESO")
   and `python download/get_fire_stations.py`.
3. National rasters with the `lt` profile (`<AREAS_ROOT>/lt/profile.json`, bbox 20.9,53.85,26.9,56.5):
   `get_era5.py --openmeteo` (14 x 27 ERA5 cells), `get_dem.py` (28 GLO-30 tiles, about 0.9 GB) and the GHSL tile
   `GHS_POP_E2025_GLOBE_R2023A_4326_3ss_V1_0_R4_C21` (JRC) unzipped into `<AREAS_ROOT>/lt/raw/ghsl/`.
4. `python download/prepare_areas.py`, then `python run_pipeline.py --scope national` (or `run_national.py`).

On Windows with a deep checkout, set `CASSINI_AREAS_ROOT=C:\cassini\areas` first (260-character path limit).
None of the national inputs are committed. The outputs in `web/data/` are: national.json,
municipalities.geojson, fire_stations.geojson and m/<slug>/.

## ESO data (permission granted 28 Nov 2026)
ESO (AB Energijos skirstymo operatorius) allowed the team to use and publish data derived from its public
ArcGIS services and the outage figures it supplied. Credit it as "Elektros tinklas: ESO" wherever ESO-derived
data is shown. Raw files stay in gitignored `data/raw/grid/` and `data/raw/eso_outages/` because of size. By
team decision (28 Nov) every municipality's map shows the same layers, segment-level line risk included; the
security note in PLAN_V2 §6 still applies before any wider publication. Credentials for non-public
layers go in `.env` (`ESO_USERNAME`, `ESO_PASSWORD`, `ESO_TOKEN`). Never use `TIVIS_laikinas` or
`Sutrikimai_test`.
