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
    a = alerts.build_alerts(_villages(), _facilities(), threshold=0.5)
    assert [x["area"]["village_id"] for x in a] == ["V2", "V1"]       # >= 0.5 only, by priority
    for x in a:
        assert x["status"].startswith("SIMULATED")
        assert {"hazard", "severity", "onset_utc", "probability", "instruction_lt",
                "instruction_en", "sender", "format"} <= x.keys()
        assert x["languages"] == ["lt", "en", "pl", "ru"]
        assert x["instruction_pl"] and x["instruction_ru"] and "review" in x["translation_review"]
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
    a = alerts.build_alerts(_villages(), fac, threshold=0.5)
    assert len(a) == 2
    assert all("nearest community hall / fire station." in x["instruction_en"] for x in a)


# regression test (bug fixed on wp/00-integrator)
def test_build_alerts_unknown_start_hour_text():
    v = _villages().assign(median_silent_start_h=[np.nan, 14.0, 20.0])
    a = alerts.build_alerts(v, _facilities())
    v1 = next(x for x in a if x["area"]["village_id"] == "V1")
    assert pd.Timestamp(v1["onset_utc"]) == pd.Timestamp(config.STORM_START_UTC) + pd.Timedelta(hours=6)
    assert "nan" not in v1["instruction_en"] and "nan" not in v1["instruction_lt"]


def test_build_alerts_reachable_vs_unreachable_messages():
    v = _villages()
    masts = gpd.GeoDataFrame({"mast_id": ["M001", "M002"]},
                             geometry=[Point(0, 0), Point(10_000, 0)], crs=CRS)
    # V1 covered by M001 (reachable on time); V2 covered by M002 (late -> unreachable)
    covers = np.array([[True, False], [False, True], [False, False]])
    routes = pd.DataFrame([
        {"mast_id": "M001", "arrive_h": 3.5, "on_time": True},
        {"mast_id": "M002", "arrive_h": 9.0, "on_time": False},
    ])
    a = alerts.build_alerts(v, _facilities(), routes=routes, covers=covers, masts=masts)
    by_id = {x["area"]["village_id"]: x for x in a}

    # Reachable in time: Code Red + possibility of losing electricity + rescue/help team ETA
    v1 = by_id["V1"]
    assert v1["alert_type"] == "reachable_eta"
    assert v1["alert_code"] == "Code Red"
    assert v1["crew_eta_h"] == 3.5
    assert "Code Red" in v1["instruction_en"] and "possibility of losing electricity" in v1["instruction_en"]
    assert "~3.5 h" in v1["instruction_en"] and "~3.5 val." in v1["instruction_lt"]
    assert "Nearest help point" not in v1["instruction_en"]

    # Unreachable in time: Code Yellow + will lose electricity + closest help point
    v2 = by_id["V2"]
    assert v2["alert_type"] == "unreachable_help_point"
    assert v2["alert_code"] == "Code Yellow"
    assert v2["crew_eta_h"] is None
    assert "Code Yellow" in v2["instruction_en"] and "will be lost" in v2["instruction_en"]
    assert "Bendruomenės namai (1.0 km)" in v2["instruction_en"]
    assert "arrival time" not in v2["instruction_en"]
