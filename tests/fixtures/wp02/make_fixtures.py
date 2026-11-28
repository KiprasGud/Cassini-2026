"""Regenerate the WP02 synthetic fixtures (tiny, new-CDS NetCDF layout). Values are SYNTHETIC.

  python tests/fixtures/wp02/make_fixtures.py
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd
import xarray as xr

HERE = Path(__file__).resolve().parent
LAT = np.array([54.50, 54.25, 54.00])       # descending, as CDS returns
LON = np.array([24.00, 24.25, 24.50])
TIMES = pd.date_range("2026-08-21T00:00", "2026-08-23T23:00", freq="h")


def _attrs(ds, var, long_name, units, step):
    ds[var].attrs.update({"long_name": long_name, "units": units, "GRIB_paramId": 49,
                          "GRIB_stepType": step, "GRIB_shortName": "10fg"})
    ds.attrs.update({"GRIB_centre": "ecmf", "Conventions": "CF-1.7",
                     "institution": "European Centre for Medium-Range Weather Forecasts",
                     "history": "SYNTHETIC test fixture (WP02)"})
    return ds


def wind():
    h = (TIMES - pd.Timestamp("2026-08-22T00:00")).total_seconds().values / 3600
    g = np.zeros((len(TIMES), 3, 3), dtype="float32")
    # storm front W->E: cell column j peaks at 12+j h on 22 Aug; peak 22+2j m/s; background 6 m/s
    for i in range(3):
        for j in range(3):
            peak = 22.0 + 2 * j - i
            g[:, i, j] = 6 + (peak - 6) * np.exp(-((h - (12 + j)) / 2.0) ** 2)
    ds = xr.Dataset({"fg10": (("valid_time", "latitude", "longitude"), g)},
                    coords={"number": 0, "valid_time": TIMES, "latitude": LAT, "longitude": LON,
                            "expver": ("valid_time", np.array(["0005"] * len(TIMES)))})
    return _attrs(ds, "fg10", "10 metre wind gust since previous post-processing", "m s**-1", "max")


def uv():
    u = np.full((len(TIMES), 3, 3), 10, dtype="float32")
    ds = xr.Dataset({"u10": (("valid_time", "latitude", "longitude"), u),
                     "v10": (("valid_time", "latitude", "longitude"), -u)},
                    coords={"number": 0, "valid_time": TIMES, "latitude": LAT, "longitude": LON})
    return ds


def soil():
    lat = np.array([54.3, 54.2, 54.1])
    lon = np.array([24.1, 24.2, 24.3])
    t = pd.DatetimeIndex([x for x in TIMES if x.hour in (0, 12)])
    base = np.array([[0.20, 0.25, 0.30], [0.22, 0.27, 0.32], [0.24, 0.29, 0.40]], dtype="float32")
    sw = np.repeat(base[None], len(t), axis=0)
    ds = xr.Dataset({"swvl1": (("valid_time", "latitude", "longitude"), sw)},
                    coords={"number": 0, "valid_time": t, "latitude": lat, "longitude": lon})
    ds["swvl1"].attrs.update({"long_name": "Volumetric soil water layer 1", "units": "m**3 m**-3"})
    return ds


def lhmt():
    """Same structure as https://api.meteo.lt/v1/stations/{code}/observations/{date}."""
    obs = []
    for t in TIMES:
        h = (t - pd.Timestamp("2026-08-22T00:00")).total_seconds() / 3600
        gust = round(4 + 14 * float(np.exp(-((h - 11) / 3.0) ** 2)), 1)
        obs.append({"observationTimeUtc": t.strftime("%Y-%m-%d %H:%M:%S"), "airTemperature": 18,
                    "feelsLikeTemperature": 18, "windSpeed": round(gust / 2, 1), "windGust": gust,
                    "windDirection": 250, "cloudCover": 88, "seaLevelPressure": 1005.0,
                    "relativeHumidity": 90, "precipitation": 0, "snowDepth": 0,
                    "conditionCode": "cloudy"})
    st = {"code": "test-ams", "name": "Test AMS", "coordinates": {"latitude": 54.25, "longitude": 24.5}}
    no_gust = {"station": {"code": "nogust-ams", "name": "NoGust AMS",
                           "coordinates": {"latitude": 54.1, "longitude": 24.1}},
               "observations": [{**o, "windGust": None} for o in obs[:3]]}
    return [{"station": st, "observations": obs}, no_gust]


def tcd():
    import rasterio
    from rasterio.transform import from_origin
    a = np.zeros((20, 20), dtype="uint8")
    a[:, 10:] = 80     # east half forested
    a[0, 0] = 255      # nodata/out-of-range cell
    with rasterio.open(HERE / "tcd_area.tif", "w", driver="GTiff", height=20, width=20, count=1,
                       dtype="uint8", crs="EPSG:3346", transform=from_origin(500000, 6010000, 100, 100),
                       nodata=255, compress="deflate") as dst:
        dst.write(a, 1)


if __name__ == "__main__":
    enc = {"zlib": True, "complevel": 4}
    w = wind()
    w.to_netcdf(HERE / "era5_wind.nc", encoding={"fg10": enc})
    uv().to_netcdf(HERE / "era5_wind_uv.nc")
    soil().to_netcdf(HERE / "era5land_soil.nc", encoding={"swvl1": enc})
    (HERE / "lhmt_obs.json").write_text(json.dumps(lhmt()), encoding="utf-8")
    tcd()
    print("fixtures written to", HERE)
