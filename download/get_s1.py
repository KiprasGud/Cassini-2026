"""Sentinel-1 VV backscatter for change detection: export, pack and check.

Three acquisitions, all relative orbit 153, descending (~04:42 UTC), IW GRD, VV (+VH):
  early  2026-08-15  (expected S1C; optional, removes natural variability)  -> data/raw/s1/pre_early.tif
  pre    2026-08-21  (S1D, day before the storm)                            -> data/raw/s1/pre.tif
  post   2026-08-27  (S1C, 5 days AFTER the storm: post-event update)       -> data/raw/s1/post.tif

Commands (run from the repo root):
  python download/get_s1.py --howto        Copernicus Browser steps for a 20 m export (+ AOI tiles)
  python download/get_s1.py --pack         export/{early,pre,post}/*.tif(f) -> compact aligned files
  python download/get_s1.py --check        validate data/raw/s1/*.tif offline (grid, CRS, size, units)
  python download/get_s1.py --api [--res 20]   download via Sentinel Hub Process API, then pack
                                           (needs CDSE_CLIENT_ID / CDSE_CLIENT_SECRET in .env, OAuth
                                           client from https://shapps.dataspace.copernicus.eu/dashboard/)

Run --check only after a successful download. In PowerShell use `if ($?) { ... }`,
not `;`, to avoid validating old files after a failed --planetary download.

--pack writes VV only as int16 dB x 100 (scale 0.01, nodata -32768, DEFLATE), cropped to the
municipality bounds (data/raw/osm/area.gpkg, else config.BBOX) and resampled (nearest) onto ONE grid,
so the files share grid/CRS by construction and stay < 25 MB at 20 m. blackout/s1_change.py reads
linear float, dB float and these packed files.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config  # noqa: E402

OUT = config.RAW / "s1"
EXPORT = OUT / "export"                     # raw browser/API exports (gitignored, not committed)
S1_EARLY = ("2026-08-15", "2026-08-15")     # WP05 constant; WP00 may move it to config.py
TAGS = {"early": ("pre_early.tif", S1_EARLY), "pre": ("pre.tif", config.S1_PRE),
        "post": ("post.tif", config.S1_POST)}
REL_ORBIT = 153
RES_M = 20
MAX_PX = 2500          # Process API (and, we assume, Browser analytical download) limit per side
MAX_MB = 25
NODATA = -32768
MARGIN_DEG = 0.01      # ~1 km around the municipality bounds

EVALSCRIPT = """//VERSION=3
function setup(){return {input:["VV","VH","dataMask"],output:{bands:3,sampleType:"FLOAT32"}};}
function evaluatePixel(s){return [s.VV, s.VH, s.dataMask];}"""


# ----------------------------------------------------------------------------- geometry helpers
def _crop_bounds():
    """(w, s, e, n) WGS84: municipality bounds + margin if area.gpkg exists, else config.BBOX."""
    p = config.RAW / "osm" / "area.gpkg"
    if p.exists():
        import geopandas as gpd
        w, s, e, n = gpd.read_file(p).to_crs(4326).total_bounds
        return (w - MARGIN_DEG, s - MARGIN_DEG, e + MARGIN_DEG, n + MARGIN_DEG), "municipality"
    return tuple(config.BBOX), "config.BBOX"


def _px(bounds, res_m):
    w, s, e, n = bounds
    lat = math.radians((s + n) / 2)
    return math.ceil((e - w) * 111320 * math.cos(lat) / res_m), math.ceil((n - s) * 111320 / res_m)


def _tiles(bounds, res_m):
    """Split bounds into the fewest equal tiles <= MAX_PX per side; [(w,s,e,n,width,height)]."""
    W, H = _px(bounds, res_m)
    nx, ny = math.ceil(W / MAX_PX), math.ceil(H / MAX_PX)
    w, s, e, n = bounds
    tw, th = math.ceil(W / nx), math.ceil(H / ny)
    dx, dy = (e - w) / W, (n - s) / H
    out = []
    for j in range(ny):
        for i in range(nx):
            c0, c1 = i * tw, min(W, (i + 1) * tw)
            r0, r1 = j * th, min(H, (j + 1) * th)
            out.append((w + c0 * dx, n - r1 * dy, w + c1 * dx, n - r0 * dy, c1 - c0, r1 - r0))
    return out


# ----------------------------------------------------------------------------- --howto
def howto(res_m=RES_M):
    bbox = tuple(config.BBOX)
    W, H = _px(bbox, res_m)
    tiles = _tiles(bbox, res_m)
    EXPORT.mkdir(parents=True, exist_ok=True)
    feats = []
    for k, (w, s, e, n, tw, th) in enumerate(tiles, 1):
        feats.append({"type": "Feature", "properties": {"tile": k, "width_px": tw, "height_px": th},
                      "geometry": {"type": "Polygon", "coordinates": [[[w, s], [e, s], [e, n], [w, n],
                                                                       [w, s]]]}})
        f = EXPORT / f"aoi_tile_{k}.geojson"
        f.write_text(json.dumps({"type": "FeatureCollection", "features": [feats[-1]]}), encoding="utf-8")
    (EXPORT / "aoi_bbox.geojson").write_text(json.dumps({"type": "FeatureCollection", "features": [
        {"type": "Feature", "properties": {},
         "geometry": {"type": "Polygon", "coordinates": [[[bbox[0], bbox[1]], [bbox[2], bbox[1]],
                                                          [bbox[2], bbox[3]], [bbox[0], bbox[3]],
                                                          [bbox[0], bbox[1]]]]}}]}), encoding="utf-8")
    print(f"""Copernicus Browser export at {res_m} m  (https://browser.dataspace.copernicus.eu)
Area: config.BBOX lon {bbox[0]}..{bbox[2]}, lat {bbox[1]}..{bbox[3]}  -> ~{W} x {H} px at {res_m} m.
AOI files written: {EXPORT / 'aoi_bbox.geojson'} and {len(tiles)} tile(s) aoi_tile_*.geojson
(each <= {MAX_PX} px per side: {', '.join(f'{t[4]}x{t[5]}' for t in tiles)}).

For EACH date in 2026-08-15 (early), 2026-08-21 (pre), 2026-08-27 (post):
 1. Log in. Search tab: data source Sentinel-1 -> IW GRD; acquisition mode IW, polarisation VV+VH,
    orbit direction DESCENDING; time range = that single day. Open the ~04:42 UTC pass and confirm
    relative orbit {REL_ORBIT} in the product info (if 15 Aug has no orbit-{REL_ORBIT} pass, use
    2026-08-09 instead and say so in docs/S1_VALIDATION.md).
 2. Visualise that pass. Draw/upload the area of interest: the AOI tool accepts a file upload in
    recent Browser versions - use aoi_bbox.geojson, or, if the download dialog refuses the size,
    one aoi_tile_*.geojson at a time. (No upload? Draw a rectangle covering those coordinates.)
 3. Download -> Analytical: image format TIFF (32-bit float); coordinate system WGS 84 (EPSG:4326);
    resolution CUSTOM {res_m} m (or HIGH if no custom field); layers: the RAW bands VV and VH
    (not the coloured/decibel visualisation layers - those are display values, not backscatter).
    Keep the same AOI, CRS and resolution for all three dates.
 4. Unzip into data/raw/s1/export/early/, .../pre/, .../post/ (any file names; files whose name
    has VH as the layer are ignored; several tiles per date are mosaicked).
Then:
    python download/get_s1.py --pack     # -> data/raw/s1/pre_early.tif, pre.tif, post.tif
    python download/get_s1.py --check    # offline validation, must print OK
    python -m pytest tests/test_s1.py -q
    git add -f data/raw/s1/pre.tif data/raw/s1/post.tif data/raw/s1/pre_early.tif
(pre_early.tif needs `git add -f` until WP00 adds `!data/raw/s1/pre_early.tif` to .gitignore.)
API alternative (no browser): python download/get_s1.py --api --res {res_m}
""")


# ----------------------------------------------------------------------------- --pack
def _vv_files(folder: Path):
    files = sorted([*folder.glob("*.tif"), *folder.glob("*.tiff")])
    return [f for f in files if "VH" not in f.stem.replace("VV+VH", "")]


def _write_packed(path, db, transform, tag, date, source):
    import numpy as np
    import rasterio
    arr = np.where(np.isfinite(db), np.clip(np.round(db * 100), -32767, 32767), NODATA).astype("int16")
    with rasterio.open(path, "w", driver="GTiff", width=arr.shape[1], height=arr.shape[0], count=1,
                       dtype="int16", crs="EPSG:4326", transform=transform, nodata=NODATA,
                       compress="DEFLATE", predictor=2, zlevel=9, tiled=True, blockxsize=512,
                       blockysize=512) as dst:
        dst.write(arr, 1)
        dst.scales, dst.offsets = (0.01,), (0.0,)
        dst.update_tags(S1_UNITS="dB", S1_TAG=tag, S1_DATE=date, S1_POL="VV",
                        S1_ORBIT=f"relative {REL_ORBIT} descending", S1_SOURCE=source)
        dst.set_band_description(1, "VV backscatter, dB (value * 0.01)")


def pack(export_dir=EXPORT, out_dir=OUT, bounds=None, source="Copernicus Browser analytical export"):
    """Mosaic + crop + align every tag folder onto the grid of the first 'pre' file; write int16 dB."""
    import numpy as np
    import rasterio
    from rasterio.transform import from_origin
    from rasterio.warp import reproject, Resampling
    export_dir, out_dir = Path(export_dir), Path(out_dir)
    groups = {t: _vv_files(export_dir / t) for t in TAGS if (export_dir / t).is_dir()}
    groups = {t: f for t, f in groups.items() if f}
    if "pre" not in groups or "post" not in groups:
        sys.exit(f"need VV tiffs in {export_dir / 'pre'} and {export_dir / 'post'} (see --howto)")
    with rasterio.open(groups["pre"][0]) as ref:
        xres, yres = ref.res
        ox, oy = ref.transform.c, ref.transform.f
        if not ref.crs or ref.crs.to_epsg() != 4326:
            sys.exit(f"{groups['pre'][0].name}: export in WGS 84 (EPSG:4326), got {ref.crs}")
    if bounds is None:
        bounds, _ = _crop_bounds()
    w, s, e, n = bounds
    w = ox + math.floor((w - ox) / xres + 1e-6) * xres  # snap to the source pixel grid -> nearest = copy
    n = oy - math.floor((oy - n) / yres + 1e-6) * yres
    width, height = math.ceil((e - w) / xres - 1e-6), math.ceil((n - s) / yres - 1e-6)
    dst_t = from_origin(w, n, xres, yres)
    out_dir.mkdir(parents=True, exist_ok=True)
    written = []
    for tag, files in groups.items():
        lin = np.full((height, width), np.nan, dtype="float32")
        for f in files:
            with rasterio.open(f) as src:
                if not src.crs or src.crs.to_epsg() != 4326:
                    sys.exit(f"{f.name}: export in WGS 84 (EPSG:4326), got {src.crs}")
                if abs(src.res[0] - xres) > 1e-9 or abs(src.res[1] - yres) > 1e-9:
                    sys.exit(f"{f.name}: pixel size {src.res} differs from {groups['pre'][0].name} "
                             f"{(xres, yres)} - export every date at the same resolution")
                band = src.read(1).astype("float32")
                if src.count >= 3:  # API export: VV, VH, dataMask
                    band[src.read(3) == 0] = np.nan
                if src.nodata is not None:
                    band[band == src.nodata] = np.nan
                tmp = np.full((height, width), np.nan, dtype="float32")
                reproject(band, tmp, src_transform=src.transform, src_crs=src.crs, src_nodata=np.nan,
                          dst_transform=dst_t, dst_crs="EPSG:4326", dst_nodata=np.nan,
                          resampling=Resampling.nearest)
                fill = np.isnan(lin) & np.isfinite(tmp)
                lin[fill] = tmp[fill]
        finite = lin[np.isfinite(lin)]
        if finite.size and np.median(finite) < 0:
            db = lin                                      # already dB
        else:
            db = np.where(lin > 0, 10 * np.log10(np.where(lin > 0, lin, 1)), np.nan)
        name, (date, _) = TAGS[tag]
        _write_packed(out_dir / name, db, dst_t, tag, date, source)
        mb = (out_dir / name).stat().st_size / 1e6
        print(f"{tag:5} {len(files)} file(s) -> {out_dir / name}  {width}x{height}  {mb:.1f} MB  "
              f"valid {np.isfinite(db).mean() * 100:.0f}%")
        written.append(out_dir / name)
    return written


# ----------------------------------------------------------------------------- --check
def _units(vals):
    import numpy as np
    med, hi = float(np.median(vals)), float(np.percentile(vals, 99.5))
    if med < 0:
        return "dB", None
    if med > 0.3 and hi <= 1.0:
        return "suspect", ("values look like a stretched visualisation layer (median "
                           f"{med:.2f}, max <= 1) - export the RAW VV band")
    return "linear", None


def _coverage_pct(src):
    """Share of the municipality (or fallback BBOX) inside the raster footprint."""
    import geopandas as gpd
    from shapely.geometry import box

    if src.crs is None:
        return None, None
    area = config.RAW / "osm" / "area.gpkg"
    if area.exists():
        target = gpd.read_file(area).to_crs(config.METRIC_CRS).geometry.union_all()
        label = "municipality"
    else:
        target = gpd.GeoSeries([box(*config.BBOX)], crs=4326).to_crs(config.METRIC_CRS).iloc[0]
        label = "config.BBOX"
    footprint = gpd.GeoSeries([box(*src.bounds)], crs=src.crs).to_crs(config.METRIC_CRS).iloc[0]
    if target.is_empty or target.area <= 0:
        return None, label
    return round(100 * target.intersection(footprint).area / target.area, 1), label


def check(s1_dir=OUT) -> bool:
    """Offline validation of pre/post(/pre_early). Prints a report; returns True if usable."""
    import numpy as np
    import rasterio
    sys.path.insert(0, str(config.ROOT))
    from blackout.s1_change import _read_vv, _pixel_m
    s1_dir = Path(s1_dir)
    files = {t: s1_dir / name for t, (name, _) in TAGS.items() if (s1_dir / name).exists()}
    errors, warns, info = [], [], {}
    for t in ("pre", "post"):
        if t not in files:
            errors.append(f"missing {s1_dir / TAGS[t][0]}")
    for t, p in files.items():
        with rasterio.open(p) as src:
            tags = src.tags()
            raw_units = tags.get("S1_UNITS")
            d = {"file": p.name, "MB": round(p.stat().st_size / 1e6, 1), "crs": str(src.crs),
                 "size": (src.width, src.height), "bands": src.count, "dtype": src.dtypes[0],
                 "pixel_m": round(_pixel_m(src.transform, src.crs, src.height), 1),
                 "date_tag": tags.get("S1_DATE", "-"), "transform": src.transform, "crs_obj": src.crs}
            d["coverage_pct"], d["coverage_target"] = _coverage_pct(src)
        vv, valid, _, _ = _read_vv(p)
        d["valid_pct"] = round(100 * valid.mean(), 1)
        if raw_units:
            d["units"] = raw_units
        else:
            with rasterio.open(p) as src:
                a = src.read(1).astype(float)
            a = a[np.isfinite(a) & (a != 0)]
            d["units"], msg = _units(a) if a.size else ("empty", "no valid pixels")
            if msg:
                errors.append(f"{p.name}: {msg}")
        if valid.any():
            d["median_vv_db"] = round(float(10 * np.log10(np.median(vv[valid]))), 1)
            if not -25 < d["median_vv_db"] < 0:
                warns.append(f"{p.name}: median VV {d['median_vv_db']} dB is unusual for land (~-8..-12)")
        if d["MB"] > MAX_MB:
            errors.append(f"{p.name}: {d['MB']} MB > {MAX_MB} MB - run --pack to compact/crop")
        if d["crs_obj"] is None:
            errors.append(f"{p.name}: no CRS")
        if d["pixel_m"] > 30:
            warns.append(f"{p.name}: ~{d['pixel_m']} m pixels (target {RES_M} m)")
        if d["coverage_pct"] is not None and d["coverage_pct"] < 99:
            warns.append(f"{p.name}: covers only {d['coverage_pct']}% of {d['coverage_target']}")
        if d["valid_pct"] < 50:
            warns.append(f"{p.name}: only {d['valid_pct']}% valid pixels")
        info[t] = d
    ref = info.get("pre")
    for t, d in info.items():
        if ref is None or t == "pre":
            continue
        if d["crs_obj"] != ref["crs_obj"]:
            errors.append(f"{d['file']}: CRS {d['crs']} != pre.tif {ref['crs']}")
        if d["size"] != ref["size"]:
            errors.append(f"{d['file']}: size {d['size']} != pre.tif {ref['size']}")
        if d["transform"] != ref["transform"]:
            errors.append(f"{d['file']}: geotransform differs from pre.tif (re-export with the same "
                          "AOI/resolution or run --pack)")
    if "early" not in info:
        warns.append(f"no {TAGS['early'][0]} (optional 15 Aug image: enables the stability check)")
    for t, d in info.items():
        show = {k: v for k, v in d.items() if k not in ("transform", "crs_obj")}
        print(f"{t:5} " + "  ".join(f"{k}={v}" for k, v in show.items()))
    for w_ in warns:
        print("WARN ", w_)
    for e_ in errors:
        print("ERROR", e_)
    print("OK - same grid, CRS and size; ready for blackout.s1_change" if not errors else
          f"FAILED ({len(errors)} error(s))")
    print("Reminder: dates cannot be read from Browser exports - confirm 2026-08-15 / 08-21 / 08-27, "
          f"relative orbit {REL_ORBIT} descending, before committing.")
    return not errors


# ----------------------------------------------------------------------------- --api
def sh_config():
    from dotenv import load_dotenv
    from sentinelhub import SHConfig
    load_dotenv(config.ROOT / ".env")
    cfg = SHConfig()
    cfg.sh_client_id = os.getenv("CDSE_CLIENT_ID")
    cfg.sh_client_secret = os.getenv("CDSE_CLIENT_SECRET")
    if not cfg.sh_client_id or not cfg.sh_client_secret:
        sys.exit("Missing CDSE_CLIENT_ID / CDSE_CLIENT_SECRET in .env")
    cfg.sh_base_url = "https://sh.dataspace.copernicus.eu"
    cfg.sh_token_url = ("https://identity.dataspace.copernicus.eu/auth/realms/CDSE/"
                        "protocol/openid-connect/token")
    return cfg


def api_download(res_m=RES_M, tags=("early", "pre", "post")):
    """Tiled Process API download (<= 2500 px per request) into export/<tag>/, then pack."""
    from sentinelhub import SentinelHubRequest, DataCollection, MimeType, BBox, CRS
    cfg = sh_config()
    s1 = DataCollection.SENTINEL1_IW.define_from("s1iw_cdse", service_url=cfg.sh_base_url)
    bounds, what = _crop_bounds()
    tiles = _tiles(bounds, res_m)
    print(f"{what} bounds {bounds} at {res_m} m -> {len(tiles)} tile(s)")
    for tag in tags:
        start, end = TAGS[tag][1]
        folder = EXPORT / tag
        folder.mkdir(parents=True, exist_ok=True)
        for k, (w, s, e, n, tw, th) in enumerate(tiles, 1):
            req = SentinelHubRequest(
                evalscript=EVALSCRIPT,
                input_data=[SentinelHubRequest.input_data(
                    data_collection=s1, time_interval=(start, end), mosaicking_order="mostRecent",
                    other_args={
                        "processing": {"backCoeff": "SIGMA0_ELLIPSOID", "orthorectify": True,
                                       "demInstance": "COPERNICUS_30"},
                        "dataFilter": {"acquisitionMode": "IW", "polarization": "DV",
                                       "orbitDirection": config.S1_ORBIT_DIRECTION}})],
                responses=[SentinelHubRequest.output_response("default", MimeType.TIFF)],
                bbox=BBox((w, s, e, n), crs=CRS.WGS84), size=(tw, th), config=cfg)
            data = req.get_data()[0]
            _write_api_tile(folder / f"{tag}_tile{k}.tif", data, (w, s, e, n))
            print(f"  {tag} {start} tile {k}/{len(tiles)} {tw}x{th}")
    pack(bounds=bounds, source="Sentinel Hub Process API (CDSE), SIGMA0_ELLIPSOID, orthorectified")


def _write_api_tile(path, data, bounds):
    import numpy as np
    import rasterio
    from rasterio.transform import from_bounds
    arr = np.moveaxis(np.atleast_3d(data), -1, 0).astype("float32")
    t = from_bounds(*bounds, arr.shape[2], arr.shape[1])
    with rasterio.open(path, "w", driver="GTiff", width=arr.shape[2], height=arr.shape[1],
                       count=arr.shape[0], dtype="float32", crs="EPSG:4326", transform=t,
                       compress="DEFLATE") as dst:
        dst.write(arr)


# ----------------------------------------------------------------------------- --planetary
PC_STAC = "https://planetarycomputer.microsoft.com/api/stac/v1/search"
PC_SAS = "https://planetarycomputer.microsoft.com/api/sas/v1/token/sentinel-1-rtc"
PC_COLLECTION = "sentinel-1-rtc"


def planetary_items(date, bounds):
    """STAC items of the relative-orbit-153 descending pass on `date` covering `bounds` (public, no account)."""
    import requests
    body = {"collections": [PC_COLLECTION], "bbox": list(bounds), "limit": 50,
            "datetime": f"{date}T00:00:00Z/{date}T23:59:59Z"}
    r = requests.post(PC_STAC, json=body, timeout=60)
    r.raise_for_status()
    return [f for f in r.json().get("features", [])
            if f["properties"].get("sat:relative_orbit") == REL_ORBIT
            and f["properties"].get("sat:orbit_state") == "descending"]


def planetary_download(res_m=RES_M, tags=("early", "pre", "post")):
    """Sentinel-1 RTC (gamma0, 10 m, terrain-corrected) from Microsoft Planetary Computer, read only over
    the study area, averaged to `res_m` in EPSG:4326, written to export/<tag>/ and packed like a browser
    export. Contains modified Copernicus Sentinel data; RTC processing by Microsoft (Planetary Computer)."""
    import numpy as np
    import rasterio
    import rasterio.errors
    import requests
    from rasterio.enums import Resampling
    from rasterio.transform import from_origin
    from rasterio.vrt import WarpedVRT
    bounds, what = _crop_bounds()
    w, s, e, n = bounds
    lat = math.radians((s + n) / 2)
    xres, yres = res_m / (111320 * math.cos(lat)), res_m / 111320
    width, height = math.ceil((e - w) / xres), math.ceil((n - s) / yres)
    dst_t = from_origin(w, n, xres, yres)
    token = requests.get(PC_SAS, timeout=60).json()["token"]
    print(f"crop {what} {width}x{height} px at {res_m} m")
    got = []
    for tag in tags:
        name, (date, _) = TAGS[tag]
        items = planetary_items(date, bounds)
        if not items:
            print(f"  {tag} {date}: no orbit-{REL_ORBIT} descending pass in the catalogue - skipped")
            continue
        folder = EXPORT / tag
        folder.mkdir(parents=True, exist_ok=True)
        keep = {f"pc_{it['id']}_VV.tif" for it in items}
        for old in folder.glob("pc_*.tif"):
            if old.name not in keep:
                old.unlink()
        for it in items:
            out = folder / f"pc_{it['id']}_VV.tif"
            if out.exists():  # resume: tiles already read are kept
                print(f"  {tag} {date} {it['id'][:32]}… already on disk")
                continue
            href = it["assets"]["vv"]["href"] + "?" + token
            for attempt in range(3):  # remote COG reads over HTTP fail now and then
                try:
                    with rasterio.open(href) as src, WarpedVRT(
                            src, crs="EPSG:4326", transform=dst_t, width=width, height=height,
                            resampling=Resampling.average,
                            src_nodata=src.nodata if src.nodata is not None else 0,
                            nodata=np.nan, dtype="float32") as vrt:
                        band = vrt.read(1)
                    break
                except rasterio.errors.RasterioIOError:
                    if attempt == 2:
                        raise
                    print(f"  read failed, retry {attempt + 1}")
            with rasterio.open(out, "w", driver="GTiff", width=width, height=height, count=1,
                               dtype="float32", crs="EPSG:4326", transform=dst_t, nodata=np.nan,
                               compress="DEFLATE") as dst:
                dst.write(band, 1)
            print(f"  {tag} {date} {it['id'][:32]}… valid {np.isfinite(band).mean() * 100:.0f}%")
        got.append(tag)
    if "pre" in got and "post" in got:
        pack(bounds=bounds, source=f"Microsoft Planetary Computer {PC_COLLECTION} (Sentinel-1 RTC gamma0, "
                                   f"10 m) averaged to {res_m:g} m")
    else:
        sys.exit("pre and post passes are both needed")


def main(argv=None):
    ap = argparse.ArgumentParser(description="Sentinel-1 export / pack / check (see module docstring)")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--howto", action="store_true", help="print Copernicus Browser steps, write AOI files")
    g.add_argument("--pack", action="store_true", help="export/{early,pre,post}/ -> compact aligned tifs")
    g.add_argument("--check", action="store_true", help="validate data/raw/s1 files offline")
    g.add_argument("--api", action="store_true", help="download via Sentinel Hub Process API")
    g.add_argument("--planetary", action="store_true",
                   help="download RTC from Microsoft Planetary Computer (public, no account) and pack")
    ap.add_argument("--res", type=float, default=RES_M, help=f"pixel size in m (default {RES_M})")
    ap.add_argument("--dir", help="folder to check / pack into (default data/raw/s1)")
    ap.add_argument("--export-dir", help="folder with early/ pre/ post/ exports (default data/raw/s1/export)")
    a = ap.parse_args(argv)
    if a.howto:
        howto(a.res)
    elif a.pack:
        pack(Path(a.export_dir) if a.export_dir else EXPORT, Path(a.dir) if a.dir else OUT)
    elif a.check:
        return 0 if check(Path(a.dir) if a.dir else OUT) else 1
    elif a.planetary:
        planetary_download(a.res)
    else:
        api_download(a.res)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
