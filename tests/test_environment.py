"""WP02 tests: synthetic new-CDS NetCDF / LHMT / TCD fixtures only, no network."""
import importlib.util
import shutil
import sys
import zipfile
from pathlib import Path

import geopandas as gpd
import numpy as np
import pytest
import xarray as xr
from shapely.geometry import LineString

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import config  # noqa: E402
from blackout import environment as env  # noqa: E402
from blackout.sources import PROVENANCE  # noqa: E402

FIX = ROOT / "tests" / "fixtures" / "wp02"


@pytest.fixture
def era5_dir(tmp_path, monkeypatch):
    for f in ("era5_wind.nc", "era5land_soil.nc", "lhmt_obs.json"):
        shutil.copy(FIX / f, tmp_path / f)
    monkeypatch.setattr(env, "ERA5_DIR", tmp_path)
    monkeypatch.setattr(env, "CLMS_DIR", tmp_path / "clms")
    monkeypatch.setattr(config, "STORM_START_UTC", "2026-08-22T12:00:00")
    PROVENANCE.clear()
    return tmp_path


def segs_lonlat(points, half=0.01):
    lines = [LineString([(lon - half, lat), (lon + half, lat)]) for lon, lat in points]
    return gpd.GeoDataFrame({"seg_id": range(len(lines))}, geometry=lines,
                            crs="EPSG:4326").to_crs(config.METRIC_CRS)


def test_fixture_is_new_cds_layout():
    with xr.open_dataset(FIX / "era5_wind.nc") as ds:
        assert set(ds["fg10"].dims) == {"valid_time", "latitude", "longitude"}
        assert ds.sizes["latitude"] == 3 and ds.sizes["longitude"] == 3
        assert "expver" in ds.coords and "number" in ds.coords


def test_missing_inputs_return_none(tmp_path, monkeypatch):
    monkeypatch.setattr(env, "ERA5_DIR", tmp_path)
    monkeypatch.setattr(env, "CLMS_DIR", tmp_path)
    seg = segs_lonlat([(24.5, 54.25)])
    assert env.storm_forcing(seg) is None
    assert env.storm_onset_utc() is None
    assert env.forest_fraction(seg) is None
    assert env.forest_raster() is None


def test_storm_forcing_peak_onset_soil(era5_dir):
    seg = segs_lonlat([(24.5, 54.25), (24.0, 54.5), (24.25, 54.0)])
    f = env.storm_forcing(seg)
    assert set(f) == {"gust_ms", "onset_h", "soil_z", "source"}
    # fixture: cell (i, j) peaks at 22+2j-i m/s, at 12+j h UTC on 22 Aug; T+0 = 12 UTC
    np.testing.assert_allclose(f["gust_ms"], [25.0, 22.0, 22.0], atol=1e-4)
    np.testing.assert_allclose(f["onset_h"], [2.0, 0.0, 1.0])
    assert f["soil_z"].shape == (3,) and np.all(np.abs(f["soil_z"]) <= 1)
    assert "ERA5-Land" in f["source"]
    assert PROVENANCE["wind"]["status"] == "REAL"
    assert PROVENANCE["soil"]["status"] == "REAL"


def test_soil_missing_gives_zero_and_simulated(era5_dir):
    (era5_dir / "era5land_soil.nc").unlink()
    f = env.storm_forcing(segs_lonlat([(24.5, 54.25)]))
    assert f["soil_z"].tolist() == [0.0]
    assert PROVENANCE["soil"]["status"] == "SIMULATED"


def test_onset_from_era5_first_hour_over_20(era5_dir):
    assert env.storm_onset_utc() == "2026-08-22T12:00:00"
    assert PROVENANCE["storm_onset"]["status"] == "REAL"
    assert "ERA5" in PROVENANCE["storm_onset"]["source"]


def test_onset_falls_back_to_lhmt_stations(era5_dir):
    (era5_dir / "era5_wind.nc").unlink()
    # station gust peaks at 18 m/s (never 20) -> 15 m/s threshold first reached at 10 UTC
    assert env.storm_onset_utc() == "2026-08-22T10:00:00"
    assert "LHMT" in PROVENANCE["storm_onset"]["source"]
    assert ">= 15" in PROVENANCE["storm_onset"]["detail"]


def test_lhmt_parser_handles_missing_gust(era5_dir):
    df = env.lhmt_observations()
    assert set(df.station) == {"test-ams", "nogust-ams"}
    assert df[df.station == "nogust-ams"].gust_ms.isna().all()


def test_first_exceedance_no_hit_returns_peak():
    t = ["2026-08-22T00:00", "2026-08-22T01:00", "2026-08-22T02:00"]
    when, thr = env.first_exceedance(t, [3, 9, 5])
    assert thr is None and str(when) == "2026-08-22 01:00:00"


def test_cds_zip_with_two_steptypes(era5_dir):
    # what CDS returns when fg10 (stepType max) and u10/v10 (instant) are requested together
    z = era5_dir / "era5_wind.nc"
    z.unlink()
    with zipfile.ZipFile(z, "w") as zf:
        zf.write(FIX / "era5_wind.nc", "data_stream-oper_stepType-max.nc")
        zf.write(FIX / "era5_wind_uv.nc", "data_stream-oper_stepType-instant.nc")
    f = env.storm_forcing(segs_lonlat([(24.5, 54.25)]))
    np.testing.assert_allclose(f["gust_ms"], [25.0], atol=1e-4)


def test_old_cds_layout_time_dim(era5_dir):
    with xr.open_dataset(FIX / "era5_wind.nc") as d:
        old = d.load().rename({"valid_time": "time"}).drop_vars(["expver", "number"])
    (era5_dir / "era5_wind.nc").unlink()
    old.to_netcdf(era5_dir / "era5_wind.nc")
    assert env.storm_onset_utc() == "2026-08-22T12:00:00"


def test_forest_from_tcd(era5_dir):
    (era5_dir / "clms").mkdir()
    shutil.copy(FIX / "tcd_area.tif", era5_dir / "clms" / "tcd_area.tif")
    seg = gpd.GeoDataFrame(geometry=[LineString([(501200, 6009000), (501800, 6009000)]),
                                     LineString([(500200, 6009000), (500800, 6009000)])],
                           crs=config.METRIC_CRS)
    np.testing.assert_allclose(env.forest_fraction(seg), [0.8, 0.0])
    mask, tr, crs = env.forest_raster()
    assert mask.shape == (20, 20) and mask.sum() == 200 and str(crs) == "EPSG:3346"
    from blackout.s1_change import _forest_mask
    np.testing.assert_array_equal(_forest_mask(mask.shape, tr, crs), mask)


def _load_get_era5():
    spec = importlib.util.spec_from_file_location("get_era5", ROOT / "download" / "get_era5.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_get_era5_dry_run_validates_without_credentials(monkeypatch, tmp_path, capsys):
    monkeypatch.setenv("CDSAPI_RC", str(tmp_path / "none.cdsapirc"))
    monkeypatch.delenv("CDSAPI_KEY", raising=False)
    g = _load_get_era5()
    reqs = g.build_requests()
    assert [r[1] for r in reqs] == ["era5_wind.nc", "era5_wind_uv.nc", "era5land_soil.nc"]
    assert reqs[0][2]["variable"] == ["10m_wind_gust_since_previous_post_processing"]
    assert g.validate(reqs) == []
    assert g.dry_run() == 0
    out = capsys.readouterr().out
    assert "MISSING" in out and "request OK" in out
    import datetime as dt
    assert any("latency" in e for e in g.validate(reqs, today=dt.date(2026, 8, 24)))


def test_stations_near_filters_bbox():
    g = _load_get_era5()
    st = [{"code": "in", "coordinates": {"latitude": 54.25, "longitude": 24.55}},
          {"code": "far", "coordinates": {"latitude": 56.2, "longitude": 22.7}}]
    assert [s["code"] for s in g.stations_near(st)] == ["in"]
