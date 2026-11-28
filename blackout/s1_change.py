"""Sentinel-1 before/after change detection (post-storm correction).

Log-ratio of VV backscatter (post / pre) smoothed over 3x3 pixels; |change| > 3 dB is flagged.
Used to (a) confirm damage along line segments and (b) mark forest roads as likely blocked.
Requires data/raw/s1/pre.tif and post.tif from download/get_s1.py.

Forest mask: only VV *drops* (< -3 dB) on OSM forest pixels count as storm change. Windthrow removes
canopy volume scattering, so VV falls; late-August harvest on fields changes backscatter ~12x more
often than forest does and would otherwise dominate (see docs/MODEL.md).
"""
from __future__ import annotations

import numpy as np
import geopandas as gpd

import config
from blackout.sources import note, _sample_points_along, _osm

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
    forest = _forest_mask(ratio.shape, transform, crs) & mask
    changed = (ratio < -THRESH_DB) & forest
    note("s1_change", "REAL", "Copernicus Sentinel-1 IW GRD pre/post log-ratio, forest-masked",
         f"VV drop > {THRESH_DB} dB on OSM forest pixels: {changed.sum() / max(forest.sum(), 1) * 100:.2f}% "
         f"of forest pixels, {changed.mean() * 100:.3f}% of all pixels "
         f"(unmasked |change| > {THRESH_DB} dB: {(np.abs(ratio) > THRESH_DB).mean() * 100:.1f}%)")
    return changed, transform, crs, forest


def _forest_mask(shape, transform, crs) -> np.ndarray:
    """Rasterize OSM forest polygons onto the S1 grid (all-False if no forest layer)."""
    from rasterio.features import rasterize
    f = _osm("forest")
    if f is None:
        return np.zeros(shape, dtype=bool)
    f = f[f.geom_type.isin(["Polygon", "MultiPolygon"])].to_crs(crs)
    return rasterize(((g, 1) for g in f.geometry), out_shape=shape, transform=transform,
                     fill=0, dtype="uint8").astype(bool)


def fraction_changed(gdf: gpd.GeoDataFrame, ch, grid=None) -> np.ndarray:
    """Share of sample points along each feature that fall on a True pixel of `grid` (default: change)."""
    import rasterio.transform as rt
    changed, transform, crs = ch[:3]
    if grid is not None:
        changed = grid
    pts, owner = _sample_points_along(gdf, step=40)
    local = pts.to_crs(crs)
    rows, cols = rt.rowcol(transform, local.x.values, local.y.values)
    rows, cols = np.asarray(rows), np.asarray(cols)
    ok = (rows >= 0) & (rows < changed.shape[0]) & (cols >= 0) & (cols < changed.shape[1])
    val = np.zeros(len(pts))
    val[ok] = changed[rows[ok], cols[ok]]
    return np.bincount(owner, weights=val, minlength=len(gdf)) / np.maximum(
        np.bincount(owner, minlength=len(gdf)), 1)


def road_fractions(gdf: gpd.GeoDataFrame, ch) -> tuple[np.ndarray, np.ndarray]:
    """For roads: (share of samples with a changed forest pixel in the 3x3 neighbourhood,
    share of samples within 1 pixel of forest). A fallen tree lies next to the road, not on it."""
    from scipy.ndimage import maximum_filter
    changed, _, _, forest = ch
    near_change = maximum_filter(changed.astype(np.uint8), size=3).astype(bool)
    near_forest = maximum_filter(forest.astype(np.uint8), size=3).astype(bool)
    return fraction_changed(gdf, ch, near_change), fraction_changed(gdf, ch, near_forest)


def changed_points(ch, step_px: int = 1, limit: int = 4000) -> gpd.GeoDataFrame:
    """Sparse point sample of changed pixels for the web map."""
    import rasterio.transform as rt
    changed, transform, crs = ch[:3]
    sub = changed[::step_px, ::step_px]
    r, c = np.nonzero(sub)
    if len(r) > limit:
        keep = np.random.default_rng(0).choice(len(r), limit, replace=False)
        r, c = r[keep], c[keep]
    xs, ys = rt.xy(transform, r * step_px, c * step_px)
    return gpd.GeoDataFrame(geometry=gpd.points_from_xy(xs, ys), crs=crs)


def render_pngs(out_dir, bbox) -> dict | None:
    """Pre/post VV images (dB, same stretch) for a Leaflet before/after toggle.

    Cropped to bbox and warped to EPSG:3857 so L.imageOverlay (linear in Web Mercator) lines up;
    returns file names and WGS84 bounds [[south, west], [north, east]] for meta.json.
    """
    import os
    import warnings
    import rasterio
    import rasterio.errors
    from rasterio.warp import reproject, Resampling, transform_bounds
    os.environ.setdefault("GDAL_PAM_ENABLED", "NO")  # no .aux.xml next to the PNGs
    w, s, e, n = bbox
    dst_crs = "EPSG:3857"
    left, bottom, right, top = transform_bounds("EPSG:4326", dst_crs, w, s, e, n)
    res = 70.0 / np.cos(np.radians((s + n) / 2))  # ~70 m ground pixel of the browser export, in Mercator m
    width, height = int((right - left) / res), int((top - bottom) / res)
    dst_t = rasterio.transform.from_bounds(left, bottom, right, top, width, height)
    imgs = {}
    for key in ("pre", "post"):
        with rasterio.open(config.RAW / "s1" / f"{key}.tif") as src:
            out = np.full((height, width), np.nan, dtype="float32")
            reproject(rasterio.band(src, 1), out, dst_transform=dst_t, dst_crs=dst_crs,
                      resampling=Resampling.bilinear, dst_nodata=np.nan)
        imgs[key] = out
    db = {k: 10 * np.log10(np.where(v > 0, v, np.nan)) for k, v in imgs.items()}
    lo, hi = np.nanpercentile(db["pre"], [2, 98])
    names = {}
    for k, v in db.items():
        ok = np.isfinite(v)
        gray = np.clip((np.nan_to_num(v, nan=lo) - lo) / (hi - lo) * 255, 0, 255).astype("uint8")
        bands = [gray] if ok.all() else [gray, np.where(ok, 255, 0).astype("uint8")]  # alpha if gaps
        f = out_dir / f"s1_{k}.png"
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", rasterio.errors.NotGeoreferencedWarning)
            with rasterio.open(f, "w", driver="PNG", width=width, height=height, count=len(bands),
                               dtype="uint8", ZLEVEL=9) as dst:
                for i, b in enumerate(bands, 1):
                    dst.write(b, i)
        names[k] = f.name
        print(f"  wrote web/data/{f.name} ({f.stat().st_size / 1e6:.1f} MB)")
    return {"pre": names["pre"], "post": names["post"],
            "dates": [config.S1_PRE[0], config.S1_POST[0]],
            "bounds": [[s, w], [n, e]]}
