"""Download ERA5 storm wind gusts and ERA5-Land soil moisture (Copernicus Climate Data Store).

Setup once:
  1. Accept the licence on both dataset pages (Download tab, bottom):
     https://cds.climate.copernicus.eu/datasets/reanalysis-era5-single-levels
     https://cds.climate.copernicus.eu/datasets/reanalysis-era5-land
  2. Create %USERPROFILE%\\.cdsapirc with:
       url: https://cds.climate.copernicus.eu/api
       key: <your key from https://cds.climate.copernicus.eu/profile>

Output: data/raw/era5/era5_wind.nc, data/raw/era5/era5land_soil.nc
Usage:  python download/get_era5.py      (requests are queued; can take a while)
"""
import sys
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import cdsapi
import config

OUT = config.RAW / "era5"
OUT.mkdir(parents=True, exist_ok=True)
W, S, E, N = config.BBOX
AREA = [N + 0.5, W - 0.5, S - 0.5, E + 0.5]  # N, W, S, E with margin
HOURS = [f"{h:02d}:00" for h in range(24)]


def main():
    c = cdsapi.Client()
    c.retrieve("reanalysis-era5-single-levels", {
        "product_type": ["reanalysis"],
        "variable": ["10m_wind_gust_since_previous_post_processing",
                     "10m_u_component_of_wind", "10m_v_component_of_wind"],
        "year": [config.ERA5_YEAR], "month": [config.ERA5_MONTH], "day": config.ERA5_DAYS,
        "time": HOURS, "area": AREA, "data_format": "netcdf", "download_format": "unarchived",
    }, str(OUT / "era5_wind.nc"))
    print("wind ok")
    c.retrieve("reanalysis-era5-land", {
        "variable": ["volumetric_soil_water_layer_1"],
        "year": [config.ERA5_YEAR], "month": [config.ERA5_MONTH], "day": config.ERA5_DAYS,
        "time": ["00:00", "12:00"], "area": AREA, "data_format": "netcdf",
        "download_format": "unarchived",
    }, str(OUT / "era5land_soil.nc"))
    print("soil ok")


if __name__ == "__main__":
    main()
