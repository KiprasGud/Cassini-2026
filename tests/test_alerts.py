"""WP00 simulated EWSS alerts on a tiny villages frame."""
import geopandas as gpd
import numpy as np
import pandas as pd
import pytest
from shapely.geometry import Point

import config
from blackout import alerts

CRS = config.METRIC_CRS


def _villages():
    return gpd.GeoDataFrame({
        "village_id": ["V1", "V2", "V3"], "name": ["Alpha", "Beta", "Gama"],
        "p_silent_12h": [0.7, 0.2, 0.1], "p_silent_24h": [0.9, 0.6, 0.4],
        "median_silent_start_h": [8.0, 14.0, 20.0], "priority": [5.0, 9.0, 1.0],
    }, geometry=[Point(0, 0), Point(10_000, 0), Point(20_000, 0)], crs=CRS)


def _facilities():
    return gpd.GeoDataFrame({"amenity": ["fire_station", "hospital", "community_centre"],
                             "name": ["Gaisrinė", "Ligoninė", "Bendruomenės namai"]},
                            geometry=[Point(1500, 0), Point(10_000, 0), Point(9000, 0)], crs=CRS)


def test_build_alerts_threshold_order_and_fields():
    a = alerts.build_alerts(_villages(), _facilities())
    assert [x["area"]["village_id"] for x in a] == ["V2", "V1"]       # >= 0.5 only, by priority
    for x in a:
        assert x["status"].startswith("SIMULATED")
        assert {"hazard", "severity", "onset_utc", "probability", "instruction_lt",
                "instruction_en", "sender", "format"} <= x.keys()
    v1 = a[1]
    assert v1["severity"] == "severe" and a[0]["severity"] == "moderate"
    assert v1["probability"] == 0.9
    assert pd.Timestamp(v1["onset_utc"]) == pd.Timestamp(config.STORM_START_UTC) + pd.Timedelta(hours=8)
    assert "Gaisrinė (1.5 km)" in v1["instruction_lt"] and "about 8 h" in v1["instruction_en"]
    # hospital is not a safe point: Beta's nearest safe point is the community centre 1 km away
    assert "Bendruomenės namai (1.0 km)" in a[0]["instruction_en"]


def test_build_alerts_none_hot():
    assert alerts.build_alerts(_villages(), _facilities(), threshold=0.95) == []


@pytest.mark.parametrize("fac", [None, gpd.GeoDataFrame({"name": ["x"]}, geometry=[Point(0, 0)], crs=CRS),
                                 gpd.GeoDataFrame({"amenity": ["hospital"], "name": ["x"]},
                                                  geometry=[Point(0, 0)], crs=CRS)])
def test_build_alerts_without_safe_points(fac):
    a = alerts.build_alerts(_villages(), fac)
    assert len(a) == 2
    assert all("nearest community hall / fire station." in x["instruction_en"] for x in a)


@pytest.mark.xfail(strict=True, reason="BUG: blackout/alerts.py:218,222 format the hour with f'{h:.0f}' "
                   "even when median_silent_start_h is NaN (handled for onset_utc), so the warning text "
                   "reads 'in about nan h'")
def test_build_alerts_unknown_start_hour_text():
    v = _villages().assign(median_silent_start_h=[np.nan, 14.0, 20.0])
    a = alerts.build_alerts(v, _facilities())
    v1 = next(x for x in a if x["area"]["village_id"] == "V1")
    assert pd.Timestamp(v1["onset_utc"]) == pd.Timestamp(config.STORM_START_UTC) + pd.Timedelta(hours=6)
    assert "nan" not in v1["instruction_en"] and "nan" not in v1["instruction_lt"]
