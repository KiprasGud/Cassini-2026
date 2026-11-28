"""Unit tests for WP04 distribution grid topology and ESO CSV importer."""
from __future__ import annotations

import json
from pathlib import Path

import networkx as nx
import pytest
from shapely.geometry import LineString, Point

from blackout.grid import feeders, import_eso_feeder_csv, virtual_feeder_along_roads

FIXTURE_PATH = Path(__file__).resolve().parent / "fixtures" / "wp04" / "toy_grid.json"


class _SimpleTable:
    def __init__(self, rows):
        self._rows = rows
        self.geometry = [r["geometry"] for r in rows]
        if rows and "vclass" in rows[0]:
            self.vclass = [r["vclass"] for r in rows]

    def __len__(self):
        return len(self._rows)

    def __contains__(self, key):
        return bool(self._rows) and key in self._rows[0]

    def __getitem__(self, key):
        return getattr(self, key)


def test_toy_grid_branching_feeders_and_isolated_mast():
    data = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))
    seg = _SimpleTable(
        [{"vclass": s["vclass"], "geometry": LineString(s["coords"])} for s in data["segments"]]
    )
    masts = _SimpleTable([{"geometry": Point(m["coord"])} for m in data["masts"]])
    subs = _SimpleTable([{"geometry": Point(data["substation"]), "sub_id": "S000"}])

    paths = feeders(masts, seg, sub_gdf=subs)
    assert paths[0] == data["masts"][0]["expected_path"]  # [0, 1, 2] across 8.2 m snap gap
    assert paths[1] == data["masts"][1]["expected_path"]  # [0, 1, 3]
    assert paths[2] == []  # >3 km isolated mast returns empty fallback list


def test_hv_to_mv_junction_acts_as_source():
    seg = _SimpleTable(
        [
            {"vclass": "HV", "geometry": LineString([[0.0, 0.0], [1000.0, 0.0]])},
            {"vclass": "MV", "geometry": LineString([[1010.0, 0.0], [2000.0, 0.0]])},
            {"vclass": "LV/MV", "geometry": LineString([[2000.0, 0.0], [3000.0, 0.0]])},
        ]
    )
    masts = _SimpleTable([{"geometry": Point(3050.0, 0.0)}])
    paths = feeders(masts, seg, sub_gdf=_SimpleTable([]))
    assert paths == [[1, 2]]


def test_virtual_feeder_and_eso_csv_importer(tmp_path: Path):
    G = nx.Graph()
    G.add_node(1, x=0.0, y=0.0)
    G.add_node(2, x=1000.0, y=0.0)
    G.add_node(3, x=2000.0, y=0.0)
    G.add_edge(1, 2, length=1000.0)
    G.add_edge(2, 3, length=1000.0)
    vf = virtual_feeder_along_roads((2000.0, 0.0), (0.0, 0.0), G)
    assert vf["inferred"] is True
    assert vf["nodes"] == [1, 2, 3]
    assert vf["length_m"] == 2000.0

    csv_file = tmp_path / "eso_feeders.csv"
    csv_file.write_text(
        "mast_id,substation_id,feeder_id,seg_ids\nM001,SUB_VARENA,F04,12;13;18\n",
        encoding="utf-8",
    )
    parsed = import_eso_feeder_csv(csv_file)
    assert parsed["M001"] == {"substation_id": "SUB_VARENA", "feeder_id": "F04", "seg_ids": [12, 13, 18]}

    bad_csv = tmp_path / "bad.csv"
    bad_csv.write_text("mast_id,feeder_id\nM001,F04\n", encoding="utf-8")
    with pytest.raises(ValueError, match="ESO feeder CSV"):
        import_eso_feeder_csv(bad_csv)


# --------------------------------------------------------------------------- ESO 10 kV (PLAN_V2 B4)
def _eso_fixture(tmp_path):
    import geopandas as gpd
    import config
    crs = config.METRIC_CRS
    x0, y0 = 560000.0, 6000000.0
    lines = gpd.GeoDataFrame({"LINIJOS_ID": ["F1", "F1", "F2"]}, geometry=[
        LineString([(x0, y0), (x0 + 1000, y0)]), LineString([(x0 + 1000, y0), (x0 + 2000, y0)]),
        LineString([(x0, y0 + 5000), (x0 + 1000, y0 + 5000)])], crs=crs)
    old = gpd.GeoDataFrame(geometry=[LineString([(x0, y0), (x0 + 1000, y0)])], crs=crs)
    forest = gpd.GeoDataFrame(geometry=[LineString([(x0, y0 + 5000), (x0 + 1000, y0 + 5000)])], crs=crs)
    lines.to_file(tmp_path / "eso_10kv.gpkg", driver="GPKG")
    old.to_file(tmp_path / "eso_old_overhead.gpkg", driver="GPKG")
    forest.to_file(tmp_path / "eso_forest_lines.gpkg", driver="GPKG")
    return x0, y0


def test_eso_lines_flags_and_feeders(tmp_path, monkeypatch):
    import geopandas as gpd
    import config
    from blackout import grid
    x0, y0 = _eso_fixture(tmp_path)
    box = gpd.GeoSeries([Point(x0 - 9000, y0 - 9000), Point(x0 + 9000, y0 + 9000)], crs=config.METRIC_CRS).to_crs(4326)
    monkeypatch.setattr(config, "BBOX", (box.x.min(), box.y.min(), box.x.max(), box.y.max()))
    g = grid.eso_lines(tmp_path)
    assert list(g["feeder_id"]) == ["F1", "F1", "F2"]
    assert list(g["age_old"]) == [True, False, False]
    assert list(g["eso_flag"]) == [False, False, True]
    masts = gpd.GeoDataFrame({"mast_id": ["A", "B", "C"]}, geometry=[
        Point(x0 + 1900, y0 + 100), Point(x0 + 500, y0 + 5100), Point(x0 + 50000, y0)], crs=config.METRIC_CRS)
    f = grid.eso_feeders(masts, g)
    assert f == [[0, 1], [2], []]  # whole feeder F1; F2; too far


def test_eso_lines_missing_returns_none(tmp_path):
    from blackout import grid
    assert grid.eso_lines(tmp_path) is None
