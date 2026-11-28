"""WP11 road blockage forecast on hand-made roads and forest."""
import numpy as np
import pandas as pd
import geopandas as gpd
from shapely.geometry import LineString, box

import config
from blackout import roads

CRS = config.METRIC_CRS


def _edges(ys, length=2000.0):
    idx = pd.MultiIndex.from_tuples([(i, i + 100, 0) for i in range(len(ys))], names=["u", "v", "key"])
    return gpd.GeoDataFrame(geometry=[LineString([(0, y), (length, y)]) for y in ys], index=idx, crs=CRS)


FOREST = gpd.GeoDataFrame(geometry=[box(0, 10, 2000, 500)], crs=CRS)  # forest edge at y = 10 m


def test_reach_share_depends_on_stand_height():
    e = _edges([0.0, -5.0, -100.0])
    s20 = roads.reach_share(e, FOREST, 20.0)
    assert s20[0] == 1.0 and s20[1] == 1.0 and s20[2] == 0.0
    s5 = roads.reach_share(e, FOREST, 5.0)
    assert s5[1] == 0.0  # 15 m from the forest edge: a 5 m tree cannot reach


def test_blockage_rises_with_gust_and_skips_open_roads():
    e = _edges([0.0, -100.0])
    calm = roads.road_blockage(e, FOREST, gust=None)
    assert list(calm.index) == [(0, 100, 0)]  # the open road is not returned
    seg = gpd.GeoDataFrame(geometry=[LineString([(0, 0), (2000, 0)])], crs=CRS)
    weak = roads.road_blockage(e, FOREST, seg, np.array([20.0]), np.array([0.0]))
    strong = roads.road_blockage(e, FOREST, seg, np.array([35.0]), np.array([0.0]))
    assert strong["p_block"].iloc[0] > weak["p_block"].iloc[0] if len(weak) else len(strong) == 1
    assert ((strong["p_block"] > 0) & (strong["p_block"] < 1)).all()
    assert (strong["cleared_by_h"] > 0).all()


def test_longer_forest_road_is_more_likely_blocked():
    seg = gpd.GeoDataFrame(geometry=[LineString([(0, 0), (2000, 0)])], crs=CRS)
    short = roads.road_blockage(_edges([0.0], 500.0), FOREST, seg, np.array([30.0]), np.array([0.0]))
    long = roads.road_blockage(_edges([0.0], 2000.0), FOREST, seg, np.array([30.0]), np.array([0.0]))
    assert long["p_block"].iloc[0] > short["p_block"].iloc[0]


def test_missing_inputs_return_none():
    assert roads.road_blockage(None, FOREST) is None
    assert roads.road_blockage(_edges([0.0]), None) is None
