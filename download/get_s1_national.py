"""Sentinel-1 pre/post storm mosaic for all of Lithuania (national scope, PLAN_V2 A).

    python download/get_s1_national.py [--res 50]     # download + mosaic + national web images
    python download/get_s1_national.py --png-only     # re-render web/data/s1_lt/*.png only

No single Sentinel-1 track covers Lithuania, so four descending relative orbits are combined. Each pixel
takes the first orbit in ORBITS with both a valid pre-storm and a valid post-storm pass, so pre and post
always come from the same orbit and viewing geometry (clean change detection). Varėna keeps its own 20 m
scenes from `get_s1.py --planetary` (orbit 153, data/raw/s1/).

Source: Microsoft Planetary Computer `sentinel-1-rtc` (public, no account). Contains modified Copernicus
Sentinel data 2026; RTC processing by Microsoft.

Writes (gitignored, data/raw/s1_lt/):
  cache/<orbit>_<date>.tif   per-pass reads at --res metres (resumable)
  pre.tif, post.tif          int16 dB x 100, same format as get_s1.py --pack (read by blackout/s1_change.py)
  orbit.tif                  uint8 relative orbit used per pixel (0 = no pair)
and the national overview images web/data/s1_lt/s1_pre.png, s1_post.png, s1_change.png + s1_lt.json.
`download/prepare_areas.py` crops pre/post into every municipality area (crop_area below).
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np  # noqa: E402

import config  # noqa: E402

OUT = config.RAW / "s1_lt"
CACHE = OUT / "cache"
WEB_OUT = config.WEB_DATA / "s1_lt"
RES_M = 50
# (relative orbit, pre-storm pass, post-storm pass); storm starts 2026-08-22 09:00 UTC. Priority order:
# 153 first (same orbit as the Varėna detail scenes), then the eastern (80, 7) and western (51) tracks.
ORBITS = [(153, "2026-08-21", "2026-08-27"),
          (80, "2026-08-22", "2026-08-28"),
          (51, "2026-08-20", "2026-08-26"),
          (7, "2026-08-17", "2026-08-23")]
SOURCE = "Microsoft Planetary Computer sentinel-1-rtc (Sentinel-1 RTC gamma0 10 m), national mosaic"


def lt_bounds(margin=0.05):
    from prepare_areas import municipalities
    w, s, e, n = municipalities().to_crs(4326).total_bounds
    return w - margin, s - margin, e + margin, n + margin


def _grid(bounds, res_m):
    from rasterio.transform import from_origin
    w, s, e, n = bounds
    lat = math.radians((s + n) / 2)
    xres, yres = res_m / (111320 * math.cos(lat)), res_m / 111320
    width, height = math.ceil((e - w) / xres), math.ceil((n - s) / yres)
    return from_origin(w, n, xres, yres), width, height


def _items(orbit, date, bounds):
    import requests
    from get_s1 import PC_STAC, PC_COLLECTION
    body = {"collections": [PC_COLLECTION], "bbox": list(bounds), "limit": 50,
            "datetime": f"{date}T00:00:00Z/{date}T23:59:59Z"}
    r = requests.post(PC_STAC, json=body, timeout=60)
    r.raise_for_status()
    return [f for f in r.json().get("features", [])
            if f["properties"].get("sat:relative_orbit") == orbit
            and f["properties"].get("sat:orbit_state") == "descending"]


def _read_item(href, transform, width, height):
    """One scene read through its 40 m overview (fast over HTTP), averaged onto the national grid."""
    import rasterio
    import rasterio.errors
    from rasterio.warp import reproject, Resampling
    for attempt in range(3):
        try:
            with rasterio.open(href) as src:
                f = 4  # overview level 4 of the 10 m COG = 40 m
                a = src.read(1, out_shape=(src.height // f, src.width // f)).astype("float32")
                st = src.transform * src.transform.scale(src.width / a.shape[1], src.height / a.shape[0])
                crs, nod = src.crs, src.nodata
            break
        except rasterio.errors.RasterioIOError:
            if attempt == 2:
                raise
    a[(a <= 0) | ~np.isfinite(a) | ((a == nod) if nod is not None else False)] = np.nan
    out = np.full((height, width), np.nan, dtype="float32")
    reproject(a, out, src_transform=st, src_crs=crs, src_nodata=np.nan, dst_transform=transform,
              dst_crs="EPSG:4326", dst_nodata=np.nan, resampling=Resampling.average)
    return out


def _read_pass(orbit, date, bounds, transform, width, height, pool=None):
    """Linear gamma0 VV of one pass on the national grid (cached)."""
    import rasterio
    import requests
    from get_s1 import PC_SAS
    f = CACHE / f"{orbit}_{date}.tif"
    if f.exists():
        with rasterio.open(f) as src:
            return src.read(1)
    token = requests.get(PC_SAS, timeout=60).json()["token"]
    items = _items(orbit, date, bounds)
    print(f"  orbit {orbit} {date}: {len(items)} scene(s)", flush=True)
    hrefs = [it["assets"]["vv"]["href"] + "?" + token for it in items]
    reads = (pool.map if pool else map)(lambda h: _read_item(h, transform, width, height), hrefs)
    out = np.full((height, width), np.nan, dtype="float32")
    for band in reads:
        fill = np.isnan(out) & np.isfinite(band)
        out[fill] = band[fill]
    CACHE.mkdir(parents=True, exist_ok=True)
    with rasterio.open(f, "w", driver="GTiff", width=width, height=height, count=1, dtype="float32",
                       crs="EPSG:4326", transform=transform, nodata=np.nan, compress="DEFLATE", tiled=True) as d:
        d.write(out, 1)
    print(f"  orbit {orbit} {date}: cached", flush=True)
    return out


def _write_packed(path, db, transform, tag, date, orbit_txt):
    import rasterio
    arr = np.where(np.isfinite(db), np.clip(np.round(db * 100), -32767, 32767), -32768).astype("int16")
    with rasterio.open(path, "w", driver="GTiff", width=arr.shape[1], height=arr.shape[0], count=1,
                       dtype="int16", crs="EPSG:4326", transform=transform, nodata=-32768,
                       compress="DEFLATE", predictor=2, tiled=True, blockxsize=512, blockysize=512) as dst:
        dst.write(arr, 1)
        dst.scales, dst.offsets = (0.01,), (0.0,)
        dst.update_tags(S1_UNITS="dB", S1_TAG=tag, S1_DATE=date, S1_POL="VV", S1_ORBIT=orbit_txt,
                        S1_SOURCE=SOURCE)


def build(res_m=RES_M):
    import rasterio
    bounds = lt_bounds()
    transform, width, height = _grid(bounds, res_m)
    print(f"Lithuania {width}x{height} px at {res_m} m", flush=True)
    pre = np.full((height, width), np.nan, dtype="float32")
    post = np.full((height, width), np.nan, dtype="float32")
    orbit = np.zeros((height, width), dtype="uint8")
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(6) as pool:  # network-bound: every scene of a pass in parallel, passes in parallel
        futs = {(o, d): pool.submit(_read_pass, o, d, bounds, transform, width, height)
                for o, d0, d1 in ORBITS for d in (d0, d1)}
        passes = {k: v.result() for k, v in futs.items()}
    for o, d0, d1 in ORBITS:
        a, b = passes.pop((o, d0)), passes.pop((o, d1))
        m = (orbit == 0) & np.isfinite(a) & np.isfinite(b) & (a > 0) & (b > 0)
        pre[m], post[m], orbit[m] = a[m], b[m], o
        print(f"  orbit {o}: {m.mean() * 100:.0f}% of the grid", flush=True)
        del a, b
    OUT.mkdir(parents=True, exist_ok=True)
    txt = "descending, relative orbits " + "/".join(str(o) for o, _, _ in ORBITS) + " (per pixel, see orbit.tif)"
    _write_packed(OUT / "pre.tif", 10 * np.log10(np.where(orbit > 0, pre, np.nan)), transform, "pre",
                  "2026-08-17..22", txt)
    _write_packed(OUT / "post.tif", 10 * np.log10(np.where(orbit > 0, post, np.nan)), transform, "post",
                  "2026-08-23..28", txt)
    with rasterio.open(OUT / "orbit.tif", "w", driver="GTiff", width=width, height=height, count=1,
                       dtype="uint8", crs="EPSG:4326", transform=transform, nodata=0, compress="DEFLATE") as d:
        d.write(orbit, 1)
    print(f"wrote {OUT}/pre.tif, post.tif, orbit.tif", flush=True)


def dominant_orbit(bounds):
    """(orbit, pre date, post date) used for most pixels inside bounds (w, s, e, n, EPSG:4326)."""
    import rasterio
    from rasterio.windows import from_bounds
    with rasterio.open(OUT / "orbit.tif") as src:
        a = src.read(1, window=from_bounds(*bounds, src.transform), boundless=True, fill_value=0)
    vals, counts = np.unique(a[a > 0], return_counts=True)
    if not len(vals):
        return None
    o = int(vals[np.argmax(counts)])
    return next(x for x in ORBITS if x[0] == o)


def crop_area(bounds, dst_dir: Path) -> bool:
    """Crop the national pre/post mosaic to bounds (EPSG:4326), keeping the packed dB tags and scales."""
    import rasterio
    from rasterio.windows import from_bounds
    if not (OUT / "pre.tif").exists():
        return False
    dst_dir.mkdir(parents=True, exist_ok=True)
    for name in ("pre.tif", "post.tif"):
        with rasterio.open(OUT / name) as src:
            win = from_bounds(*bounds, src.transform).round_offsets().round_lengths()
            arr = src.read(1, window=win, boundless=True, fill_value=-32768)
            prof = src.profile.copy()
            prof.update(width=arr.shape[1], height=arr.shape[0], transform=src.window_transform(win))
            if arr.shape[0] < 512 or arr.shape[1] < 512:
                prof.update(tiled=False)
                prof.pop("blockxsize", None), prof.pop("blockysize", None)
            tags, scales, offsets = src.tags(), src.scales, src.offsets
        with rasterio.open(dst_dir / name, "w", **prof) as d:
            d.write(arr, 1)
            d.scales, d.offsets = scales, offsets
            d.update_tags(**tags)
    return True


def render_web(max_px=3000):
    """National overview PNGs in EPSG:3857 (pre, post, forest-masked change) for the web map."""
    import os
    import warnings
    import rasterio
    import rasterio.errors
    from rasterio.warp import reproject, Resampling, transform_bounds
    from blackout import s1_change
    os.environ.setdefault("GDAL_PAM_ENABLED", "NO")
    WEB_OUT.mkdir(parents=True, exist_ok=True)
    with rasterio.open(OUT / "pre.tif") as src:
        w, s, e, n = src.bounds
    left, bottom, right, top = transform_bounds("EPSG:4326", "EPSG:3857", w, s, e, n)
    res = max((right - left) / max_px, (top - bottom) / max_px)
    width, height = int((right - left) / res), int((top - bottom) / res)
    dst_t = rasterio.transform.from_bounds(left, bottom, right, top, width, height)

    def warp(path, how=Resampling.average):
        vv, valid, t, c = s1_change._read_vv(path)
        out = np.full((height, width), np.nan, dtype="float32")
        reproject(np.where(valid, vv, np.nan).astype("float32"), out, src_transform=t, src_crs=c,
                  src_nodata=np.nan, dst_transform=dst_t, dst_crs="EPSG:3857", resampling=how, dst_nodata=np.nan)
        return out

    def save(name, bands):
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", rasterio.errors.NotGeoreferencedWarning)
            with rasterio.open(WEB_OUT / name, "w", driver="PNG", width=width, height=height, count=len(bands),
                               dtype="uint8", ZLEVEL=9) as d:
                for i, b in enumerate(bands, 1):
                    d.write(b, i)
        print(f"  wrote {WEB_OUT / name} ({(WEB_OUT / name).stat().st_size / 1e6:.1f} MB, {width}x{height})")

    img = {k: warp(OUT / f"{k}.tif") for k in ("pre", "post")}
    db = {k: 10 * np.log10(np.where(v > 0, v, np.nan)) for k, v in img.items()}
    lo, hi = np.nanpercentile(db["pre"], [2, 98])
    for k, v in db.items():
        ok = np.isfinite(v)
        gray = np.clip((np.nan_to_num(v, nan=lo) - lo) / (hi - lo) * 255, 0, 255).astype("uint8")
        save(f"s1_{k}.png", [gray, np.where(ok, 255, 0).astype("uint8")])
    # change: smoothed log-ratio on the full-resolution mosaic, forest-masked, then max-pooled onto the PNG
    ratio, ok, t, c = s1_change._pair(OUT / "pre.tif", OUT / "post.tif")
    forest = _forest_mask(ratio.shape, t)
    changed = ((ratio < -s1_change.THRESH_DB) & ok & forest).astype("float32")
    del ratio
    ch = np.zeros((height, width), dtype="float32")
    reproject(changed, ch, src_transform=t, src_crs=c, dst_transform=dst_t, dst_crs="EPSG:3857",
              resampling=Resampling.max)
    a = ch > 0
    save("s1_change.png", [np.where(a, 214, 0).astype("uint8"), np.where(a, 40, 0).astype("uint8"),
                           np.where(a, 40, 0).astype("uint8"), np.where(a, 230, 0).astype("uint8")])
    meta = {"pre": "s1_lt/s1_pre.png", "post": "s1_lt/s1_post.png", "change": "s1_lt/s1_change.png",
            "dates": ["2026-08-17..22", "2026-08-23..28"], "bounds": [[s, w], [n, e]],
            "orbits": [{"orbit": o, "pre": d0, "post": d1} for o, d0, d1 in ORBITS],
            "pixel_m": RES_M, "changed_forest_pixels": int(changed.sum()),
            "forest_pixels": int(forest.sum()), "threshold_db": s1_change.THRESH_DB,
            "source": SOURCE + "; contains modified Copernicus Sentinel data 2026"}
    (WEB_OUT / "s1_lt.json").write_text(json.dumps(meta, indent=1), encoding="utf-8")
    print(f"  forest pixels changed: {changed.sum() / max(forest.sum(), 1) * 100:.2f}%")
    return meta


def _forest_mask(shape, transform):
    import geopandas as gpd
    from rasterio.features import rasterize
    p = config.ROOT / "data" / "raw" / "osm_lt" / "forest.gpkg"
    if not p.exists():
        return np.ones(shape, dtype=bool)
    f = gpd.read_file(p).to_crs(4326)
    f = f[f.geom_type.isin(["Polygon", "MultiPolygon"])]
    return rasterize(((g, 1) for g in f.geometry), out_shape=shape, transform=transform, fill=0,
                     dtype="uint8").astype(bool)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--res", type=float, default=RES_M)
    ap.add_argument("--png-only", action="store_true")
    a = ap.parse_args(argv)
    if not a.png_only:
        build(a.res)
    render_web()


if __name__ == "__main__":
    main()
