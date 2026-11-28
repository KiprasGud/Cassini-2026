"""WP05 Sentinel-1 change detection on tiny synthetic rasters (generated in tmp, no network)."""
from __future__ import annotations

import numpy as np
import geopandas as gpd
import pytest
import rasterio
import rasterio.errors  # noqa: F401  (warning filter below)
from rasterio.transform import from_origin
from shapely.geometry import LineString, box

import config
from blackout import s1_change

# 50 x 50 px grid in EPSG:4326 near Varena, ~20 m pixels (like the planned re-export)
W0, N0, DX, DY, NPX = 24.50, 54.20, 0.0003, 0.0002, 50
TRANSFORM = from_origin(W0, N0, DX, DY)
FOREST_COLS = 25  # columns 0..24 are forest

DROP_F = (slice(8, 19), slice(6, 17))     # VV drop inside forest  -> flagged
RISE_F = (slice(26, 31), slice(8, 13))    # VV rise inside forest  -> not flagged
DROP_NF = (slice(8, 19), slice(32, 43))   # VV drop outside forest -> not flagged


def lonlat(row, col):
    return W0 + (col + 0.5) * DX, N0 - (row + 0.5) * DY


def write_tif(path, arr, transform=TRANSFORM, crs="EPSG:4326"):
    with rasterio.open(path, "w", driver="GTiff", width=arr.shape[1], height=arr.shape[0], count=1,
                       dtype="float32", crs=crs, transform=transform) as dst:
        dst.write(arr.astype("float32"), 1)


def base_pre():
    rng = np.random.default_rng(1)
    return 0.15 * (1 + 0.05 * rng.standard_normal((NPX, NPX)))


def base_post(pre):
    post = pre.copy()
    post[DROP_F] *= 0.25   # -6 dB
    post[RISE_F] *= 4.0    # +6 dB
    post[DROP_NF] *= 0.25
    # nodata (0) L-shaped border in post: concave corner at (41, 3) with 5 of 9 window pixels = 0
    post[42:, :] = 0
    post[:, :3] = 0
    return post


@pytest.fixture
def raw(tmp_path, monkeypatch):
    """Fake data/raw with s1/pre.tif, s1/post.tif and osm/forest.gpkg."""
    (tmp_path / "s1").mkdir()
    (tmp_path / "osm").mkdir()
    pre = base_pre()
    pre[20, 30] = np.nan  # isolated NaN must not break anything
    write_tif(tmp_path / "s1" / "pre.tif", pre)
    write_tif(tmp_path / "s1" / "post.tif", base_post(base_pre()))
    forest = box(W0, N0 - NPX * DY, W0 + FOREST_COLS * DX, N0)
    gpd.GeoDataFrame({"landuse": ["forest"]}, geometry=[forest], crs=4326).to_file(
        tmp_path / "osm" / "forest.gpkg")
    monkeypatch.setattr(config, "RAW", tmp_path)
    monkeypatch.setattr(config, "PROCESSED", tmp_path / "processed")
    return tmp_path


def roads_gdf(*lines):
    """Lines given as ((row, col), (row, col)) pixel coordinates -> EPSG:3346 GeoDataFrame."""
    geoms = [LineString([lonlat(*a), lonlat(*b)]) for a, b in lines]
    return gpd.GeoDataFrame(geometry=geoms, crs=4326).to_crs(config.METRIC_CRS)


def test_forest_mask_and_drop_only(raw):
    changed, transform, crs, forest = s1_change.change_raster()
    assert changed.shape == (NPX, NPX) and transform == TRANSFORM and crs.to_epsg() == 4326
    assert forest[1:40, 4:FOREST_COLS - 1].all() and not forest[:, FOREST_COLS + 1:].any()
    assert changed[10:17, 8:15].all()                   # forest drop interior flagged
    assert not changed[RISE_F].any()                    # rise ignored
    assert not changed[:, FOREST_COLS:].any()           # non-forest drop ignored
    assert changed.sum() < (DROP_F[0].stop - DROP_F[0].start + 2) * (DROP_F[1].stop - DROP_F[1].start + 2)


def test_nodata_edge_does_not_fake_drop(raw):
    # the fixture really triggers the old bug: naive 3x3 mean pulls the corner pixel below -3 dB
    from scipy.ndimage import uniform_filter
    pre = base_pre()
    post = base_post(pre)
    naive = 10 * np.log10((uniform_filter(post, 3) + 1e-6) / (uniform_filter(pre, 3) + 1e-6))
    assert naive[41, 3] < -3 and post[41, 3] > 0
    changed = s1_change.change_raster()[0]
    assert not changed[38:, :].any() and not changed[:, :5].any()
    ratio, ok, _, _ = s1_change._pair(raw / "s1" / "pre.tif", raw / "s1" / "post.tif")
    assert not ok[41, 3] and not ok[41, 10] and not ok[10, 3]   # touches nodata -> excluded
    assert ok[40, 10] and ok[10, 4]                             # one pixel further in -> kept
    assert not ok[19:22, 29:32].any() and ok[20, 33]            # isolated NaN eroded, no spread


def test_db_input_gives_same_result(raw):
    ref = s1_change.change_raster()[0]
    for name in ("pre", "post"):
        p = raw / "s1" / f"{name}.tif"
        with rasterio.open(p) as src:
            a = src.read(1).astype(float)
        db = np.where(a > 0, 10 * np.log10(np.where(a > 0, a, 1)), np.nan)
        write_tif(p, db)
    changed = s1_change.change_raster()[0]
    assert changed[10:17, 8:15].all() and (changed != ref).sum() <= 2  # float32 dB round-off


def test_grid_mismatch_raises(raw):
    write_tif(raw / "s1" / "post.tif", base_post(base_pre()), transform=from_origin(W0, N0, DX * 2, DY))
    with pytest.raises(SystemExit):
        s1_change.change_raster()


def test_pre_early_stability(raw):
    ref = s1_change.change_raster()[0]
    write_tif(raw / "s1" / s1_change.EARLY_NAME, base_pre())          # stable pre-storm pair
    assert np.array_equal(s1_change.change_raster()[0], ref)
    early = base_pre()
    early[DROP_F] *= 4.0                                              # drop area already unstable
    write_tif(raw / "s1" / s1_change.EARLY_NAME, early)
    changed = s1_change.change_raster()[0]
    assert not changed[10:17, 8:15].any() and changed.sum() < ref.sum()


@pytest.mark.parametrize("corrupt", [False, True])
def test_optional_early_bad_input_is_skipped(raw, corrupt):
    from blackout.sources import PROVENANCE
    early = raw / "s1" / s1_change.EARLY_NAME
    if corrupt:
        early.write_bytes(b"not a raster")
    else:
        write_tif(early, base_pre(), transform=from_origin(W0, N0, DX * 2, DY))
    with pytest.warns(RuntimeWarning, match="stability check skipped"):
        assert s1_change.change_raster() is not None
    assert "stability check skipped" in PROVENANCE["s1_change"]["detail"]


def test_road_fractions(raw):
    ch = s1_change.change_raster()
    roads = roads_gdf(((13, 4), (13, 18)),     # forest road through the drop patch
                      ((13, 30), (13, 44)),    # field road through the non-forest drop
                      ((36, 6), (36, 16)))     # forest road, no change
    adj, near_forest = s1_change.road_fractions(roads, ch)
    assert adj[0] > 0.6 and near_forest[0] == 1
    assert adj[1] == 0 and near_forest[1] == 0
    assert adj[2] == 0 and near_forest[2] == 1
    on = s1_change.fraction_changed(roads, ch)
    assert 0 < on[0] <= adj[0] and on[1] == 0 and on[2] == 0
    blocked = (adj > s1_change.ROAD_ADJ_MIN) & (near_forest >= s1_change.ROAD_FOREST_MIN)
    assert blocked.tolist() == [True, False, False]
    e0, e1 = s1_change.road_fractions(roads.iloc[:0], ch)
    assert len(e0) == 0 and len(e1) == 0


def test_changed_points_seeded(raw):
    ch = s1_change.change_raster()
    pts = s1_change.changed_points(ch)
    assert len(pts) == ch[0].sum() and pts.crs.to_epsg() == 4326
    a, b = s1_change.changed_points(ch, limit=5), s1_change.changed_points(ch, limit=5)
    assert len(a) == 5 and a.geometry.geom_equals(b.geometry).all()
    x, y = pts.geometry.x, pts.geometry.y
    assert x.between(W0, W0 + FOREST_COLS * DX).all() and y.between(N0 - NPX * DY, N0).all()


@pytest.mark.filterwarnings("ignore::rasterio.errors.NotGeoreferencedWarning")
def test_render_pngs_bounds_wgs84(raw, tmp_path):
    out = tmp_path / "web"
    out.mkdir()
    bbox = (24.502, 54.192, 24.513, 54.198)
    res = s1_change.render_pngs(out, bbox)
    assert res["bounds"] == [[54.192, 24.502], [54.198, 24.513]]  # [[south, west], [north, east]]
    (s, w), (n, e) = res["bounds"]
    assert -90 <= s < n <= 90 and -180 <= w < e <= 180
    assert res["dates"] == [config.S1_PRE[0], config.S1_POST[0]]
    for k in ("pre", "post"):
        with rasterio.open(out / res[k]) as png:
            assert png.count in (1, 2) and 10 < png.width <= 2500 and 10 < png.height <= 2500


def test_missing_files_return_none(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "RAW", tmp_path)
    assert s1_change.change_raster() is None
    assert s1_change.render_pngs(tmp_path, config.BBOX) is None
    assert s1_change.validation_report(write=False) is None


def test_validation_report_without_roads(raw):
    rep = s1_change.validation_report(write=True)
    assert rep["roads"] is None
    assert rep["pixels"]["changed_forest_3dB"] > 0
    assert rep["forest"]["3dB"]["drop_pct"] > rep["forest"]["3dB"]["rise_pct"] > 0
    assert rep["forest_clusters_3dB"]["drop"]["patches"] >= 1
    assert (config.PROCESSED / "s1_validation.json").exists()


def test_missing_forest_does_not_report_real_or_zero_change(raw, monkeypatch):
    (raw / "osm" / "forest.gpkg").unlink()
    notes = []
    monkeypatch.setattr(s1_change, "note", lambda *args: notes.append(args))
    with pytest.warns(RuntimeWarning, match="forest mask"):
        assert s1_change.change_raster() is None
    assert notes[-1][1] == "PARTIAL"
    with pytest.warns(RuntimeWarning, match="forest mask"):
        assert s1_change.validation_report(write=True) is None
    assert notes[-1][1] == "PARTIAL"
    assert not (config.PROCESSED / "s1_validation.json").exists()


# ----------------------------------------------------------------------------- download/get_s1.py
def _get_s1():
    import importlib.util
    p = config.ROOT / "download" / "get_s1.py"
    spec = importlib.util.spec_from_file_location("get_s1_under_test", p)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _browser_tiles(folder, arr, split_col=27):
    """Write `arr` as two Browser-like linear VV tiles (+ a VH decoy that must be ignored)."""
    folder.mkdir(parents=True)
    left = arr[:, :split_col]
    right = arr[:, split_col:]
    write_tif(folder / "2026_Sentinel-1_IW_VV+VH_VV_(Raw)_a.tiff", left)
    write_tif(folder / "2026_Sentinel-1_IW_VV+VH_VV_(Raw)_b.tiff", right,
              transform=from_origin(W0 + split_col * DX, N0, DX, DY))
    write_tif(folder / "2026_Sentinel-1_IW_VV+VH_VH_(Raw).tiff", np.full_like(arr, 9.0))


def test_pack_and_check_roundtrip(tmp_path, monkeypatch):
    g = _get_s1()
    pre = base_pre()
    post = base_post(pre)
    post = np.where(post > 0, post, np.nan)
    exp, out = tmp_path / "export", tmp_path / "raw" / "s1"
    _browser_tiles(exp / "pre", pre)
    _browser_tiles(exp / "post", post)
    _browser_tiles(exp / "early", pre)
    bounds = (W0, N0 - NPX * DY, W0 + NPX * DX, N0)
    written = g.pack(exp, out, bounds=bounds)
    assert sorted(p.name for p in written) == ["post.tif", "pre.tif", "pre_early.tif"]
    with rasterio.open(out / "pre.tif") as src:
        assert src.dtypes[0] == "int16" and src.tags()["S1_UNITS"] == "dB" and src.shape == (NPX, NPX)
    vv, valid, t, _ = s1_change._read_vv(out / "pre.tif")
    assert t == TRANSFORM and valid.all()
    assert np.allclose(10 * np.log10(vv), 10 * np.log10(pre), atol=0.006)   # 0.01 dB quantisation
    assert g.check(out)
    # packed files drive the same detection as the float originals
    (tmp_path / "raw" / "osm").mkdir()
    gpd.GeoDataFrame(geometry=[box(W0, N0 - NPX * DY, W0 + FOREST_COLS * DX, N0)], crs=4326).to_file(
        tmp_path / "raw" / "osm" / "forest.gpkg")
    monkeypatch.setattr(config, "RAW", tmp_path / "raw")
    changed = s1_change.change_raster()[0]
    assert changed[10:17, 8:15].all() and not changed[:, FOREST_COLS:].any()


def test_check_rejects_bad_exports(tmp_path, capsys):
    g = _get_s1()
    d = tmp_path / "s1"
    d.mkdir()
    assert not g.check(d)                                              # missing files
    write_tif(d / "pre.tif", base_pre())
    write_tif(d / "post.tif", base_pre(), transform=from_origin(W0 + DX, N0, DX, DY))
    assert not g.check(d)                                              # shifted grid
    assert "geotransform differs" in capsys.readouterr().out
    write_tif(d / "post.tif", np.clip(base_pre() * 4, 0, 1))           # stretched 0..1 display layer
    assert not g.check(d)
    assert "visualisation" in capsys.readouterr().out
    write_tif(d / "post.tif", base_pre())
    assert g.check(d)


def test_check_uses_municipality_coverage(raw, monkeypatch, capsys):
    g = _get_s1()
    # The image covers the municipality but only a small fraction of the wider BBOX.
    municipality = box(W0 + 5 * DX, N0 - 40 * DY, W0 + 40 * DX, N0 - 5 * DY)
    gpd.GeoDataFrame(geometry=[municipality], crs=4326).to_file(raw / "osm" / "area.gpkg")
    monkeypatch.setattr(config, "BBOX", (W0 - 1, N0 - 1, W0 + 1, N0 + 1))
    assert g.check(raw / "s1")
    output = capsys.readouterr().out
    assert "coverage_target=municipality" in output
    assert "covers only" not in output

    # A raster that misses part of the municipality must still be reported.
    for name in ("pre", "post"):
        write_tif(raw / "s1" / f"{name}.tif", base_pre()[:, :20])
    assert g.check(raw / "s1")
    assert "covers only" in capsys.readouterr().out


def test_check_coverage_falls_back_to_bbox(raw, monkeypatch, capsys):
    g = _get_s1()
    monkeypatch.setattr(config, "BBOX", (W0, N0 - NPX * DY, W0 + NPX * DX, N0))
    assert g.check(raw / "s1")
    output = capsys.readouterr().out
    assert "coverage_target=config.BBOX" in output
    assert "covers only" not in output
