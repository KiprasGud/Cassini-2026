# Getting the data

Everything lands in `data/raw/` (gitignored — each teammate downloads their own). Keys go in `.env`
(copy `.env.example`), never in code or chat. Priority: 🔴 essential · 🟡 improves · ⚪ pilot only.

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
| ⚪ | Operator mast/battery data, ESO feeders, RRT coverage | ask RRT mentors | — |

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
