"""Sentinel-1 before/after change detection (post-storm correction, NOT a forecast input).

Log-ratio of VV backscatter (post / pre) smoothed over 3x3 pixels; a VV *drop* > 3 dB on an OSM forest
pixel is flagged. Used to (a) confirm damage along line segments and (b) mark forest roads as likely
blocked. Requires data/raw/s1/pre.tif and post.tif (Copernicus Browser export or download/get_s1.py).

The post image (27 Aug 2026) is acquired 5 days AFTER the storm: this layer is hindsight that can
update the picture once the satellite has passed, never an input to the pre-storm forecast.

Forest mask: only VV *drops* on forest pixels count. Windthrow removes canopy volume scattering, so VV
falls; late-August harvest on fields changes backscatter far more often than forest does and would
otherwise dominate (see docs/S1_VALIDATION.md).

Nodata: pixels whose 3x3 window touches nodata (0 / NaN) are excluded (eroded valid mask). Without
this, the box filter averaged nodata zeros into valid neighbours and faked VV drops at mask edges.

Optional third image data/raw/s1/pre_early.tif (15 Aug 2026, same orbit, same grid): if present, only
pixels that are stable between the two pre-storm images (|change| <= threshold) can be flagged.

CLI:  python -m blackout.s1_change [--osm-dir DIR]   -> data/processed/s1_validation.json
"""
from __future__ import annotations

import json
import warnings

import numpy as np
import geopandas as gpd

import config
from blackout.sources import note, _osm

THRESH_DB = 3.0          # VV drop that counts as change
SMOOTH_PX = 3            # box filter (pixels) applied to linear VV before the ratio
SAMPLE_STEP_M = 40       # sample spacing along features
EARLY_NAME = "pre_early.tif"   # optional second pre-storm acquisition (stability check)
ROAD_ADJ_MIN = 0.3       # rule used by dispatch.blocked_edges (kept here for the validation report)
ROAD_FOREST_MIN = 0.5
S1_META = {"pre": config.S1_PRE[0], "post": config.S1_POST[0],
           "early": f"{config.S1_EARLY[0]} (optional pre_early.tif, same orbit)",
           "orbit": f"relative orbit {config.S1_REL_ORBIT}, {config.S1_ORBIT_DIRECTION.lower()}", "polarisation": "VV",
           "product": "IW GRD backscatter, Copernicus Browser export"}


def _s1_dir():
    return config.RAW / "s1"


# ----------------------------------------------------------------------------- core
def _read_vv(path):
    """(vv linear float array, valid mask, transform, crs).

    Accepts linear float exports (Copernicus Browser raw VV band), dB exports, and the compact
    int16 dB files written by `download/get_s1.py --pack` (scale/offset tags, S1_UNITS=dB)."""
    import rasterio
    with rasterio.open(path) as src:
        raw = src.read(1)
        valid = np.isfinite(raw) if raw.dtype.kind == "f" else np.ones(raw.shape, bool)
        if src.nodata is not None and np.isfinite(src.nodata):
            valid &= raw != src.nodata
        if src.count >= 3:  # API float export: VV, VH, dataMask
            valid &= src.read(3) > 0
        vv = raw.astype(float) * (src.scales[0] or 1.0) + (src.offsets[0] or 0.0)
        units = src.tags().get("S1_UNITS", "")
        transform, crs = src.transform, src.crs
    if units == "dB" or (not units and valid.any() and np.median(vv[valid]) < 0):  # dB -> linear
        vv = np.where(valid, 10 ** (np.where(valid, vv, 0) / 10), 0.0)
    valid &= vv > 0
    return np.where(valid, vv, 0.0), valid, transform, crs


def _log_ratio(vv0, vv1, valid):
    """Smoothed 10*log10(post/pre) and the eroded valid mask (full 3x3 window valid)."""
    from scipy.ndimage import uniform_filter, minimum_filter
    ok = minimum_filter(valid.astype(np.uint8), size=SMOOTH_PX, mode="nearest").astype(bool)
    eps = 1e-6
    a = uniform_filter(np.where(valid, vv0, 0.0), SMOOTH_PX)
    b = uniform_filter(np.where(valid, vv1, 0.0), SMOOTH_PX)
    ratio = 10 * np.log10((b + eps) / (a + eps))
    ratio[~ok] = 0.0
    return ratio, ok


def _pair(pre_path, post_path):
    a0, m0, t0, c0 = _read_vv(pre_path)
    a1, m1, t1, c1 = _read_vv(post_path)
    if a0.shape != a1.shape or t0 != t1 or c0 != c1:
        raise SystemExit(f"{pre_path.name} and {post_path.name} must share the same grid - export "
                         "both with identical map view and resolution (check: python download/get_s1.py "
                         "--check)")
    ratio, ok = _log_ratio(a0, a1, m0 & m1)
    return ratio, ok, t0, c0


def _detect(ratio, ok, forest, thresh=THRESH_DB, stable=None):
    changed = (ratio < -thresh) & forest & ok
    if stable is not None:
        changed &= stable
    return changed


def _forest_mask(shape, transform, crs, forest_gdf=None) -> np.ndarray:
    """Prefer CLMS tree density; otherwise rasterize OSM polygons onto the S1 grid."""
    from blackout.environment import forest_raster
    from rasterio.warp import reproject, Resampling
    if forest_gdf is None:
        tree_cover = forest_raster()
        if tree_cover is not None:
            mask, source_transform, source_crs = tree_cover
            result = np.zeros(shape, dtype="uint8")
            reproject(mask.astype("uint8"), result, src_transform=source_transform, src_crs=source_crs,
                      dst_transform=transform, dst_crs=crs, resampling=Resampling.nearest)
            return result.astype(bool)
    from rasterio.features import rasterize
    f = _osm("forest") if forest_gdf is None else forest_gdf
    if f is None or not len(f):
        return np.zeros(shape, dtype=bool)
    f = f[f.geom_type.isin(["Polygon", "MultiPolygon"])].to_crs(crs)
    if not len(f):
        return np.zeros(shape, dtype=bool)
    return rasterize(((g, 1) for g in f.geometry), out_shape=shape, transform=transform,
                     fill=0, dtype="uint8").astype(bool)


def _stability(shape, transform, crs, thresh=THRESH_DB):
    """(stable-pixel mask, (ratio, ok)) from pre_early -> pre, or (None, None) without that file."""
    early, pre = _s1_dir() / EARLY_NAME, _s1_dir() / "pre.tif"
    if not early.exists():
        return None, None
    try:
        r, ok, t, c = _pair(early, pre)
        if r.shape != shape or t != transform or c != crs:
            raise ValueError("grid mismatch")
    except (SystemExit, Exception) as exc:
        warnings.warn(f"Optional {EARLY_NAME} unusable; stability check skipped: {exc}", RuntimeWarning, stacklevel=2)
        return None, None
    return (np.abs(r) <= thresh) & ok, (r, ok)


def _pixel_m(transform, crs, height: int = 0) -> float:
    """Approximate ground pixel size in metres (geometric mean of x and y)."""
    if crs is not None and crs.is_geographic:
        lat = transform.f + transform.e * height / 2
        dx = abs(transform.a) * 111320 * np.cos(np.radians(lat))
        dy = abs(transform.e) * 111320
        return float(np.sqrt(dx * dy))
    return float(np.sqrt(abs(transform.a * transform.e)))


def change_raster():
    pre, post = _s1_dir() / "pre.tif", _s1_dir() / "post.tif"
    if not (pre.exists() and post.exists()):
        return None
    ratio, ok, transform, crs = _pair(pre, post)
    stable, _ = _stability(ratio.shape, transform, crs)
    forest = _forest_mask(ratio.shape, transform, crs) & ok
    if not forest.any():
        detail = "No usable forest mask overlaps valid Sentinel-1 pixels; change layer unavailable."
        warnings.warn(detail, RuntimeWarning, stacklevel=2)
        note("s1_change", "PARTIAL", "Copernicus Sentinel-1 pre/post; OSM forest mask unavailable", detail)
        return None
    changed = _detect(ratio, ok, forest, THRESH_DB, stable)
    extra = ("; optional pre-storm stability check skipped (invalid or mismatched input)" if (_s1_dir() / EARLY_NAME).exists() else "") if stable is None else \
        f"; must be stable {config.S1_EARLY[0]}->{config.S1_PRE[0]} ({int((~stable & forest).sum())} unstable forest pixels excluded)"
    from blackout.environment import forest_raster
    mask_source = "Copernicus CLMS tree cover density" if forest_raster() is not None else "OSM forest polygons"
    note("s1_change", "INFERRED", "Copernicus Sentinel-1 IW GRD pre/post log-ratio, forest-masked "
         f"(post-event image {config.S1_POST[0]})",
         f"VV drop > {THRESH_DB} dB on {mask_source} pixels: {changed.sum() / max(forest.sum(), 1) * 100:.2f}% "
         f"of forest pixels, {changed.mean() * 100:.3f}% of all pixels "
         f"(unmasked |change| > {THRESH_DB} dB: {(np.abs(ratio[ok]) > THRESH_DB).mean() * 100:.1f}%; "
         f"~{_pixel_m(transform, crs, ratio.shape[0]):.0f} m pixels{extra})")
    return changed, transform, crs, forest


# ----------------------------------------------------------------------------- vectors
def _samples(gdf, transform, crs, step=SAMPLE_STEP_M):
    """Raster (rows, cols, owner) of points every `step` m along each feature (vectorised version of
    sources._sample_points_along: same point positions)."""
    import shapely
    import rasterio.transform as rt
    geoms = np.asarray(gdf.geometry.values)
    lengths = shapely.length(geoms)
    n = np.maximum(2, (lengths // step).astype(int) + 1)
    owner = np.repeat(np.arange(len(geoms)), n)
    start = np.repeat(np.cumsum(n) - n, n)
    k = np.arange(owner.size) - start
    dist = k / np.repeat(n - 1, n) * np.repeat(lengths, n)
    pts = gpd.GeoSeries(shapely.line_interpolate_point(geoms[owner], dist), crs=gdf.crs).to_crs(crs)
    rows, cols = rt.rowcol(transform, pts.x.values, pts.y.values)
    return np.asarray(rows), np.asarray(cols), owner


def _frac(grid, samples, n_features):
    rows, cols, owner = samples
    ok = (rows >= 0) & (rows < grid.shape[0]) & (cols >= 0) & (cols < grid.shape[1])
    val = np.zeros(len(rows))
    val[ok] = grid[rows[ok], cols[ok]]
    return np.bincount(owner, weights=val, minlength=n_features) / np.maximum(
        np.bincount(owner, minlength=n_features), 1)


def fraction_changed(gdf: gpd.GeoDataFrame, ch, grid=None) -> np.ndarray:
    """Share of sample points along each feature that fall on a True pixel of `grid` (default: change)."""
    changed, transform, crs = ch[:3]
    changed = _dilate(changed) if grid is None else grid
    if not len(gdf):
        return np.zeros(0)
    return _frac(changed, _samples(gdf, transform, crs), len(gdf))


def _dilate(a):
    from scipy.ndimage import maximum_filter
    return maximum_filter(a.astype(np.uint8), size=3).astype(bool)


def road_fractions(gdf: gpd.GeoDataFrame, ch) -> tuple[np.ndarray, np.ndarray]:
    """For roads: (share of samples with a changed forest pixel in the 3x3 neighbourhood,
    share of samples within 1 pixel of forest). A fallen tree lies next to the road, not on it."""
    changed, transform, crs, forest = ch
    if not len(gdf):
        return np.zeros(0), np.zeros(0)
    s = _samples(gdf, transform, crs)
    return _frac(_dilate(changed), s, len(gdf)), _frac(_dilate(forest), s, len(gdf))


def changed_points(ch, step_px: int = 1, limit: int = 4000) -> gpd.GeoDataFrame:
    """Sparse point sample of changed pixels for the web map (pixel centres)."""
    import rasterio.transform as rt
    changed, transform, crs = ch[:3]
    sub = changed[::step_px, ::step_px]
    r, c = np.nonzero(sub)
    if len(r) > limit:
        keep = np.sort(np.random.default_rng(config.SEED).choice(len(r), limit, replace=False))
        r, c = r[keep], c[keep]
    xs, ys = rt.xy(transform, r * step_px, c * step_px)
    return gpd.GeoDataFrame(geometry=gpd.points_from_xy(np.atleast_1d(xs), np.atleast_1d(ys)), crs=crs)


# ----------------------------------------------------------------------------- web images
def render_pngs(out_dir, bbox) -> dict | None:
    """Pre/post VV images (dB, same stretch) for a Leaflet before/after toggle.

    Cropped to bbox and warped to EPSG:3857 so L.imageOverlay (linear in Web Mercator) lines up;
    returns file names and WGS84 bounds [[south, west], [north, east]] for meta.json.
    Output pixel ~ source pixel (capped at 2500 px per side). None if the inputs are missing.
    """
    import os
    import warnings
    from pathlib import Path
    import rasterio
    import rasterio.errors
    from rasterio.warp import reproject, Resampling, transform_bounds
    paths = {k: _s1_dir() / f"{k}.tif" for k in ("pre", "post")}
    if not all(p.exists() for p in paths.values()):
        return None
    out_dir = Path(out_dir)
    os.environ.setdefault("GDAL_PAM_ENABLED", "NO")  # no .aux.xml next to the PNGs
    w, s, e, n = bbox
    dst_crs = "EPSG:3857"
    left, bottom, right, top = transform_bounds("EPSG:4326", dst_crs, w, s, e, n)
    with rasterio.open(paths["pre"]) as src:
        src_m = _pixel_m(src.transform, src.crs, src.height)
    res = max(src_m / np.cos(np.radians((s + n) / 2)), (right - left) / 2500, (top - bottom) / 2500)
    width, height = max(1, int((right - left) / res)), max(1, int((top - bottom) / res))
    dst_t = rasterio.transform.from_bounds(left, bottom, right, top, width, height)
    imgs = {}
    for key, p in paths.items():
        vv, valid, src_t, src_crs = _read_vv(p)
        out = np.full((height, width), np.nan, dtype="float32")
        reproject(np.where(valid, vv, np.nan).astype("float32"), out, src_transform=src_t,
                  src_crs=src_crs, src_nodata=np.nan, dst_transform=dst_t, dst_crs=dst_crs,
                  resampling=Resampling.bilinear, dst_nodata=np.nan)
        imgs[key] = out
    db = {k: 10 * np.log10(np.where(v > 0, v, np.nan)) for k, v in imgs.items()}
    if not np.isfinite(db["pre"]).any():
        return None
    lo, hi = np.nanpercentile(db["pre"], [2, 98])
    hi = hi if hi > lo else lo + 1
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
        print(f"  wrote {f.name} ({f.stat().st_size / 1e6:.1f} MB, {width}x{height})")
    return {"pre": names["pre"], "post": names["post"],
            "dates": [config.S1_PRE[0], config.S1_POST[0]],
            "bounds": [[s, w], [n, e]]}


# ----------------------------------------------------------------------------- validation
def _rates(ratio, region, thresholds):
    n = int(region.sum())
    out = {"pixels": n}
    for t in thresholds:
        drop, rise = int((ratio[region] < -t).sum()), int((ratio[region] > t).sum())
        out[f"{t:g}dB"] = {"drop_pct": round(100 * drop / max(n, 1), 3),
                           "rise_pct": round(100 * rise / max(n, 1), 3),
                           "drop_to_rise": round(drop / rise, 2) if rise else None}
    return out


def _clusters(mask):
    """Connected patches (8-neighbour): count, largest, share of pixels in patches >= 9 px."""
    from scipy.ndimage import label
    lab, n = label(mask, structure=np.ones((3, 3)))
    sz = np.bincount(lab.ravel())[1:]
    return {"pixels": int(mask.sum()), "patches": int(n), "largest": int(sz.max()) if n else 0,
            "share_in_patches_ge9": round(float(sz[sz >= 9].sum() / sz.sum()), 2) if n else None}


def _undirected(index):
    """Set of undirected (u, v) pairs of a MultiIndex of graph edges."""
    return {tuple(sorted(k[:2])) for k in index}


def _load_roads(osm_dir):
    """Candidate forest-road edges (same classes as dispatch.BLOCK_CLASSES), EPSG:3346."""
    import osmnx as ox
    from blackout.dispatch import BLOCK_CLASSES
    p = osm_dir / "roads.graphml"
    if not p.exists():
        return None
    G = ox.project_graph(ox.load_graphml(p), to_crs=config.METRIC_CRS)
    e = ox.graph_to_gdfs(G, nodes=False)
    return e[e["highway"].astype(str).str.contains("|".join(BLOCK_CLASSES))].copy()


def _raster_polys(gdf, shape, transform, crs):
    from rasterio.features import rasterize
    if gdf is None or not len(gdf):
        return np.zeros(shape, bool)
    return rasterize(((g, 1) for g in gdf.to_crs(crs).geometry), out_shape=shape,
                     transform=transform, fill=0, dtype="uint8").astype(bool)


def validation_report(osm_dir=None, write: bool = True, n_sample: int = 20) -> dict | None:
    """Internal-consistency validation of the S1 change layer (no ground truth).

    - drop vs rise asymmetry inside forest (storm -> drops; speckle/moisture noise ~ symmetric)
    - false-positive proxies: drop rate outside forest (mostly fields: an upper bound), on road samples far
      from forest; blocked-road count when the same rule is applied to VV *rises* (noise null)
    - sensitivity of the blocked-road count to the dB threshold and the 30 % / 50 % road rules
    - a reproducible random sample of blocked roads to check by eye in Copernicus Browser
    Writes data/processed/s1_validation.json. None if pre/post or a usable forest mask are missing.
    """
    from pathlib import Path
    pre, post = _s1_dir() / "pre.tif", _s1_dir() / "post.tif"
    if not (pre.exists() and post.exists()):
        return None
    osm_dir = Path(osm_dir) if osm_dir else config.RAW / "osm"

    def gpkg(name):
        p = osm_dir / f"{name}.gpkg"
        return gpd.read_file(p) if p.exists() else None

    ratio, ok, transform, crs = _pair(pre, post)
    shape = ratio.shape
    from blackout.environment import forest_raster
    forest_gdf = gpkg("forest")
    if forest_raster() is not None:
        forest = _forest_mask(shape, transform, crs) & ok
    else:
        forest = (_forest_mask(shape, transform, crs, forest_gdf) & ok) if forest_gdf is not None else np.zeros(shape, dtype=bool)
    if not forest.any():
        detail = "No usable forest mask overlaps valid Sentinel-1 pixels; validation unavailable."
        warnings.warn(detail, RuntimeWarning, stacklevel=2)
        note("s1_change", "PARTIAL", "Copernicus Sentinel-1 pre/post; OSM forest mask unavailable", detail)
        return None
    area = gpkg("area")
    if area is not None and len(area):
        region, region_name = _raster_polys(area, shape, transform, crs) & ok, "municipality (area.gpkg)"
    else:
        region, region_name = ok, "whole raster"
    near_f = _dilate(forest)
    nonforest = region & ~near_f  # 1-pixel gap so mixed edge pixels count for neither class
    stable, early = _stability(shape, transform, crs)
    th = (2.0, 3.0, 4.0)
    fr = forest & region
    bias = float(np.median(ratio[fr])) if fr.any() else 0.0
    rep = {"meta": {**S1_META, "pixel_m": round(_pixel_m(transform, crs, shape[0]), 1),
                    "grid": list(shape), "crs": str(crs), "threshold_db": THRESH_DB,
                    "smooth_px": SMOOTH_PX, "region": region_name, "stability_check": stable is not None,
                    "note": "Post-event comparison; check scene dates before treating it as a post-storm update."},
           "pixels": {"valid_in_region": int(region.sum()), "forest": int(fr.sum()),
                      "changed_forest_3dB": int(_detect(ratio, ok, fr, THRESH_DB, stable).sum())},
           "forest_median_ratio_db": round(bias, 3),
           "forest_ratio_std_db": round(float(ratio[fr].std()), 3) if fr.any() else None,
           "forest": _rates(ratio, fr, th),
           "forest_centered": _rates(ratio - bias, fr, th),
           "forest_clusters_3dB": {"drop": _clusters((ratio < -THRESH_DB) & fr),
                                   "rise": _clusters((ratio > THRESH_DB) & fr)},
           "nonforest": _rates(ratio, nonforest, th)}
    if early is not None:
        r_e, ok_e = early
        rep["pre_pair_15_21Aug"] = {"forest": _rates(r_e, forest & region & ok_e, th),
                                    "nonforest": _rates(r_e, nonforest & ok_e, th)}

    roads = _load_roads(osm_dir)
    rep["roads"] = None
    if roads is not None and len(roads):
        s = _samples(roads, transform, crs)
        nf = len(roads)
        near_forest = _frac(near_f, s, nf)
        sens = {}

        def count(adj_, fmin, a):
            sel_ = (adj_ > a) & (near_forest >= fmin)
            return {"edges": int(sel_.sum()), "roads": len(_undirected(roads.index[sel_]))}

        variants = [(f"{t:g}dB", t, 0.0) for t in th] + [("3dB_centered", THRESH_DB, bias)]
        for tag, t, off in variants:
            drop_adj = _frac(_dilate(_detect(ratio - off, ok, forest, t, stable)), s, nf)
            rise_adj = _frac(_dilate((ratio - off > t) & forest & ok), s, nf)
            for a in (0.2, 0.3, 0.5):
                for fmin in (0.3, 0.5, 0.7):
                    sens[f"{tag}_adj{a:g}_forest{fmin:g}"] = {
                        "blocked": count(drop_adj, fmin, a), "rise_null": count(rise_adj, fmin, a)}
        rows, cols, _ = s
        inb = (rows >= 0) & (rows < shape[0]) & (cols >= 0) & (cols < shape[1])
        rr, cc = rows[inb], cols[inb]
        base = ok[rr, cc] & region[rr, cc]
        far, near = base & ~near_f[rr, cc], base & near_f[rr, cc]
        drop3 = _dilate((ratio < -THRESH_DB) & ok)[rr, cc]
        rise3 = _dilate((ratio > THRESH_DB) & ok)[rr, cc]

        def pct(x, m):
            return round(100 * float(x[m].mean()), 2) if m.any() else None

        adj = _frac(_dilate(_detect(ratio, ok, forest, THRESH_DB, stable)), s, nf)
        sel = (adj > ROAD_ADJ_MIN) & (near_forest >= ROAD_FOREST_MIN)
        rep["roads"] = {
            "candidate_edges": nf, "candidate_roads": len(_undirected(roads.index)),
            "blocked_edges_3dB": int(sel.sum()), "blocked_roads_3dB": len(_undirected(roads.index[sel])),
            "note": "graph edges are directed: most roads appear twice (u->v, v->u); 'roads' = undirected",
            "samples_far_from_forest": int(far.sum()),
            "far_from_forest_drop3_pct": pct(drop3, far), "far_from_forest_rise3_pct": pct(rise3, far),
            "samples_near_forest": int(near.sum()),
            "near_forest_drop3_pct": pct(drop3, near), "near_forest_rise3_pct": pct(rise3, near),
            "sensitivity": sens}
        rows_ = _road_rows(roads[sel], adj[sel], area)
        by_class = {}
        for x in rows_:
            by_class[x["highway"]] = by_class.get(x["highway"], 0) + 1
        rep["roads"].update({
            "blocked_roads_in_municipality": sum(x["in_municipality"] for x in rows_),
            "blocked_roads_by_class": by_class, "blocked": rows_, "sample": _sample(rows_, n_sample)})
    if write:
        config.PROCESSED.mkdir(parents=True, exist_ok=True)
        (config.PROCESSED / "s1_validation.json").write_text(json.dumps(rep, indent=1),
                                                             encoding="utf-8")
    return rep


def _road_rows(blocked, adj, area=None):
    """One record per undirected blocked road (first direction), with midpoint and municipality flag."""
    if not len(blocked):
        return []
    first = {}
    for i, k in enumerate(blocked.index):
        first.setdefault(tuple(sorted(k[:2])), i)
    idx = np.array(sorted(first.values()))
    sub = blocked.iloc[idx]
    mids = gpd.GeoSeries(sub.geometry.interpolate(0.5, normalized=True), crs=sub.crs).to_crs(4326)
    inside = mids.within(area.to_crs(4326).union_all()).values if area is not None and len(area)         else np.ones(len(sub), bool)
    out = []
    for (key, row), m, a, ins in zip(sub.iterrows(), mids, adj[idx], inside):
        lat, lon = round(m.y, 5), round(m.x, 5)
        name = row.get("name")
        out.append({"u": int(key[0]), "v": int(key[1]), "osmid": str(row.get("osmid")),
                    "highway": str(row.get("highway")), "name": name if isinstance(name, str) else None,
                    "length_m": round(float(row.geometry.length)), "adj_frac": round(float(a), 2),
                    "in_municipality": bool(ins), "lat": lat, "lon": lon,
                    "browser": f"https://browser.dataspace.copernicus.eu/?zoom=15&lat={lat}&lng={lon}"})
    return out


def _sample(rows, n):
    if not rows:
        return []
    idx = np.sort(np.random.default_rng(config.SEED).choice(len(rows), min(n, len(rows)), replace=False))
    return [rows[i] for i in idx]


def main(argv=None):
    import argparse
    import sys
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description="Sentinel-1 change validation report")
    ap.add_argument("--osm-dir", help="folder with forest.gpkg, roads.graphml, area.gpkg "
                    "(default data/raw/osm)")
    ap.add_argument("--no-write", action="store_true", help="do not write data/processed/s1_validation.json")
    a = ap.parse_args(argv)
    rep = validation_report(a.osm_dir, write=not a.no_write)
    if rep is None:
        print("Sentinel-1 inputs or a usable forest mask are missing - validation unavailable")
        return 1
    print(json.dumps({k: v for k, v in rep.items() if k != "roads"}, indent=1))
    if rep.get("roads"):
        print(json.dumps({k: v for k, v in rep["roads"].items()
                          if k not in ("sensitivity", "sample", "blocked")},
                         indent=1))
        for k, v in rep["roads"]["sensitivity"].items():
            b, r = v["blocked"], v["rise_null"]
            print(f"  {k:34} blocked roads={b['roads']:4} (edges {b['edges']:4})  "
                  f"rise-null roads={r['roads']:4}")
        for x in rep["roads"]["sample"]:
            print(f"  {x['lat']:.5f},{x['lon']:.5f}  {x['highway']:14} {x['length_m']:5} m  "
                  f"adj={x['adj_frac']}  in_municipality={x['in_municipality']}  {x['name'] or ''}")
    if not a.no_write:
        print(f"wrote {config.PROCESSED / 's1_validation.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
