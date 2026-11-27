"""Sentinel-1 before/after change detection (post-storm correction).

Log-ratio of VV backscatter (post / pre) smoothed over 3x3 pixels; |change| > 3 dB is flagged.
Used to (a) confirm damage along line segments and (b) mark forest roads as likely blocked.
Requires data/raw/s1/pre.tif and post.tif from download/get_s1.py.
"""
from __future__ import annotations

import numpy as np
import geopandas as gpd

import config
from blackout.sources import note, _sample_points_along

THRESH_DB = 3.0


def change_raster():
    pre, post = config.RAW / "s1" / "pre.tif", config.RAW / "s1" / "post.tif"
    if not (pre.exists() and post.exists()):
        return None
    import rasterio
    from scipy.ndimage import uniform_filter
    with rasterio.open(pre) as a, rasterio.open(post) as b:
        if a.shape != b.shape or a.transform != b.transform:
            raise SystemExit("pre.tif and post.tif must share the same grid - export both with "
                             "identical map view and resolution")
        vv0, vv1 = a.read(1).astype(float), b.read(1).astype(float)
        # get_s1.py writes a dataMask band 3; Copernicus Browser exports are single band
        mask = (a.read(3) > 0) & (b.read(3) > 0) if a.count >= 3 and b.count >= 3 \
            else (vv0 > 0) & (vv1 > 0) & np.isfinite(vv0) & np.isfinite(vv1)
        transform, crs = a.transform, a.crs
    eps = 1e-6
    ratio = 10 * np.log10((uniform_filter(vv1, 3) + eps) / (uniform_filter(vv0, 3) + eps))
    ratio[~mask] = 0
    changed = np.abs(ratio) > THRESH_DB
    note("s1_change", "REAL", "Copernicus Sentinel-1 IW GRD pre/post log-ratio",
         f"{changed.mean() * 100:.1f}% of pixels changed > {THRESH_DB} dB")
    return changed, transform, crs


def fraction_changed(gdf: gpd.GeoDataFrame, ch) -> np.ndarray:
    import rasterio.transform as rt
    changed, transform, crs = ch
    pts, owner = _sample_points_along(gdf, step=40)
    local = pts.to_crs(crs)
    rows, cols = rt.rowcol(transform, local.x.values, local.y.values)
    rows, cols = np.asarray(rows), np.asarray(cols)
    ok = (rows >= 0) & (rows < changed.shape[0]) & (cols >= 0) & (cols < changed.shape[1])
    val = np.zeros(len(pts))
    val[ok] = changed[rows[ok], cols[ok]]
    return np.bincount(owner, weights=val, minlength=len(gdf)) / np.maximum(
        np.bincount(owner, minlength=len(gdf)), 1)


def changed_points(ch, step_px: int = 5, limit: int = 4000) -> gpd.GeoDataFrame:
    """Sparse point sample of changed pixels for the web map."""
    import rasterio.transform as rt
    changed, transform, crs = ch
    sub = changed[::step_px, ::step_px]
    r, c = np.nonzero(sub)
    if len(r) > limit:
        keep = np.random.default_rng(0).choice(len(r), limit, replace=False)
        r, c = r[keep], c[keep]
    xs, ys = rt.xy(transform, r * step_px, c * step_px)
    return gpd.GeoDataFrame(geometry=gpd.points_from_xy(xs, ys), crs=crs)
