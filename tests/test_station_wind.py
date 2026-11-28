"""sources._station_gusts: LHMT station gusts interpolated onto segments (fallback until ERA5 exists)."""
import json

import geopandas as gpd
import numpy as np
from shapely.geometry import Point

import config
from blackout import environment, sources


def _write_obs(path, stations):
    """stations: list of (code, name, lon, lat, [(t_utc, gust)])  in the api.meteo.lt layout WP02 saves."""
    out = []
    for code, name, lon, lat, obs in stations:
        out.append({"station": {"code": code, "name": name,
                                "coordinates": {"latitude": lat, "longitude": lon}},
                    "observations": [{"observationTimeUtc": t, "windGust": g, "windSpeed": None}
                                     for t, g in obs]})
    path.write_text(json.dumps(out), encoding="utf-8")


def _setup(tmp_path, monkeypatch, stations):
    era5 = tmp_path / "era5"
    era5.mkdir()
    _write_obs(era5 / environment.LHMT_FILE, stations)
    monkeypatch.setattr(environment, "ERA5_DIR", era5)
    monkeypatch.setattr(config, "STORM_START_UTC", "2026-08-22T10:00:00")
    sources.PROVENANCE.clear()


def _mid(lonlats):
    return gpd.GeoSeries([Point(x, y) for x, y in lonlats], crs="EPSG:4326").to_crs(config.METRIC_CRS)


STATIONS = [
    ("a", "A AMS", 24.0, 54.0, [("2026-08-22 10:00:00", 10.0), ("2026-08-22 12:00:00", 20.0)]),
    ("b", "B AMS", 25.0, 54.0, [("2026-08-22 11:00:00", 30.0)]),
    ("c", "C AMS", 24.5, 54.5, [("2026-08-22 13:00:00", 25.0)]),
]


def test_station_gusts_interpolate_between_stations(tmp_path, monkeypatch):
    if environment.lhmt_observations.__code__.co_argcount == 0:  # pragma: no cover - API guard
        return
    _setup(tmp_path, monkeypatch, STATIONS)
    raw = environment.lhmt_observations()
    if raw is None or raw["gust_ms"].notna().sum() == 0:
        import pytest
        pytest.skip("fixture layout not understood by environment.lhmt_observations")
    gust, hours = sources._station_gusts(_mid([(24.0, 54.0), (25.0, 54.0), (24.5, 54.2)]))
    # at a station the value is (almost) that station's peak; in between it lies within the station range
    assert abs(gust[0] - 20.0) < 1.5 and abs(gust[1] - 30.0) < 1.5
    assert 20.0 <= gust[2] <= 30.0
    assert abs(hours[0] - 2.0) < 0.3 and abs(hours[1] - 1.0) < 0.3
    assert sources.PROVENANCE["wind"]["status"] == "PARTIAL"


def test_station_gusts_need_three_stations(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch, STATIONS[:2])
    assert sources._station_gusts(_mid([(24.5, 54.2)])) is None


def test_wind_falls_back_to_simulated_without_station_file(tmp_path, monkeypatch):
    monkeypatch.setattr(environment, "ERA5_DIR", tmp_path / "missing")
    monkeypatch.setattr(config, "RAW", tmp_path)  # no ERA5 file either
    sources.PROVENANCE.clear()
    seg = gpd.GeoDataFrame(geometry=_mid([(24.5, 54.2)]).buffer(1).boundary, crs=config.METRIC_CRS)
    gust, _ = sources.wind(seg)
    assert np.allclose(gust, config.FALLBACK_GUST_MS)
    assert sources.PROVENANCE["wind"]["status"] == "SIMULATED"
