"""WP03 tests on synthetic fixtures in the real OpenCelliD / OSM formats (no network)."""
from pathlib import Path

import geopandas as gpd
import numpy as np
import pytest
from shapely.geometry import Point

import config
from blackout import masts as M
from blackout.sources import PROVENANCE

FX = Path(__file__).parent / "fixtures" / "wp03"
CELLS, CELLS_NH, OSM = FX / "246.csv.gz", FX / "246_noheader.csv.gz", FX / "masts.gpkg"
MISSING = FX / "does_not_exist.csv.gz"


def test_read_cells_header_and_noheader_filters_mcc_and_bbox():
    a, b = M.read_cells(CELLS), M.read_cells(CELLS_NH)
    assert len(a) == len(b) == 16          # 20 rows - mcc 247 - 3 outside bbox
    assert set(a.mcc) == {246}
    assert list(a.columns[:9]) == M.OCID_COLUMNS[:9]


def test_missing_cells_returns_none():
    assert M.read_cells(MISSING) is None


def test_garbage_file_returns_none(tmp_path):
    p = tmp_path / "246.csv.gz"
    p.write_bytes(b"<html>rate limit</html>")
    assert M.read_cells(p) is None


def test_cell_sites_cluster_operator_and_coverage():
    s = M.cell_sites(M.read_cells(CELLS))
    assert s["operator"].value_counts().to_dict() == {"Telia": 3, "Bitė": 2, "Tele2": 2}
    assert s["n_cells"].sum() == 15        # net 5 cell dropped
    cov = sorted(s["coverage_m"])
    assert cov[0] == 1500.0 and cov[-1] == 10000.0   # clipping both ends
    telia_a = s[(s.operator == "Telia") & (s.n_cells == 3)].iloc[0]
    assert telia_a.coverage_m == 5000.0    # median of 4000/5000/6000


def test_operator_mapping_is_itu():
    assert M.MNC_OPERATORS == {1: "Telia", 2: "Bitė", 3: "Tele2"}


def test_osm_filter_drops_broadcast_foreign_nonmobile():
    o, st = M.osm_masts(OSM)
    assert st == {"osm_total": 9, "osm_candidates": 8, "dropped_non_mobile_type": 1,
                  "dropped_broadcast": 3, "dropped_foreign": 1, "osm_kept": 3}
    assert sorted(o.operator) == ["Telia", "unknown", "unknown"]


def test_load_masts_merged_contract():
    m = M.load_masts(CELLS, OSM)
    assert list(m.columns) == ["mast_id", "operator", "coverage_m", "n_cells", "source", "geometry"]
    assert "battery_h" not in m
    assert m.crs.to_epsg() == 3346
    assert m.mast_id.tolist() == [f"M{i:03d}" for i in range(len(m))]
    assert len(m) == 9
    assert m.source.value_counts().to_dict() == {"merged": 3, "opencellid": 4, "osm": 2}
    assert set(m.operator) <= {"Telia", "Bitė", "Tele2", "unknown"}
    # the three operators of site A sit on the same OSM structure
    merged = m[m.source == "merged"]
    assert merged.geometry.apply(lambda p: (round(p.x), round(p.y))).nunique() == 1
    assert PROVENANCE["masts"]["status"] == "PARTIAL"
    assert "OpenCelliD" in PROVENANCE["masts"]["source"]


def test_load_masts_osm_fallback_and_none():
    m = M.load_masts(MISSING, OSM)
    assert len(m) == 3 and set(m.source) == {"osm"}
    assert (m.coverage_m == M.DEFAULT_COVERAGE_M).all() and (m.n_cells == 0).all()
    assert "missing" in PROVENANCE["masts"]["source"]
    assert M.load_masts(MISSING, FX / "nope.gpkg") is None


def test_coverage_matrix_radius():
    m = gpd.GeoDataFrame({"coverage_m": [1000.0, 5000.0]},
                         geometry=[Point(0, 0), Point(10000, 0)], crs=config.METRIC_CRS)
    v = gpd.GeoDataFrame(geometry=[Point(500, 0), Point(6000, 0), Point(30000, 0)], crs=config.METRIC_CRS)
    c = M.coverage_matrix(v, m)
    assert c.dtype == bool and c.shape == (3, 2)
    assert c.tolist() == [[True, False], [False, True], [False, False]]
    assert M.coverage_matrix(v, m.iloc[:0]) is None


def test_coverage_uses_dem_and_falls_back_for_missing_pixels(tmp_path, monkeypatch):
    import rasterio
    from rasterio.transform import from_origin
    dem_dir = tmp_path / "dem"
    dem_dir.mkdir()
    path = dem_dir / "copernicus_dem_area.tif"
    dem = np.zeros((12, 12), dtype="float32")
    dem[5, 6] = 100  # ridge blocks the direct line of sight
    with rasterio.open(path, "w", driver="GTiff", width=12, height=12, count=1,
                       dtype="float32", crs=config.METRIC_CRS,
                       transform=from_origin(500000, 6001200, 100, 100), nodata=-9999) as dst:
        dst.write(dem, 1)
    monkeypatch.setattr(config, "RAW", tmp_path)
    m = gpd.GeoDataFrame({"coverage_m": [2000]}, geometry=[Point(500150, 6000650)], crs=config.METRIC_CRS)
    v = gpd.GeoDataFrame(geometry=[Point(500950, 6000650), Point(500150, 6000250), Point(499950, 6000650)], crs=config.METRIC_CRS)
    assert M.coverage_matrix(v, m).ravel().tolist() == [False, True, True]
    assert PROVENANCE["coverage"]["status"] == "INFERRED"
    assert "fallback" in PROVENANCE["coverage"]["detail"]


def test_coverage_missing_dem_uses_radius(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "RAW", tmp_path)
    m = gpd.GeoDataFrame({"coverage_m": [1000]}, geometry=[Point(500000, 6000000)], crs=config.METRIC_CRS)
    v = gpd.GeoDataFrame(geometry=[Point(500500, 6000000), Point(502000, 6000000)], crs=config.METRIC_CRS)
    assert M.coverage_matrix(v, m).ravel().tolist() == [True, False]
    assert PROVENANCE["coverage"]["status"] == "INFERRED"


def test_cli_writes_geojson(tmp_path):
    out = tmp_path / "masts_sites.geojson"
    assert M.main(["--cells", str(CELLS), "--osm", str(OSM), "--out", str(out)]) == 0
    g = gpd.read_file(out)
    assert len(g) == 9 and g.crs.to_epsg() == 4326 and {"operator", "coverage_m", "n_cells"} <= set(g)
