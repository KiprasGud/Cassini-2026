"""Download ESO's public 10 kV distribution network layers -> data/raw/grid/ (PLAN_V2 B4, WP04).

    python download/get_grid.py                 # all of Lithuania (~185k + 59k + 12k segments, ~10 min)
    python download/get_grid.py --bbox          # config.BBOX only (the study area)

Source: ESO (AB Energijos skirstymo operatorius) public ArcGIS Online feature services, EPSG:3346.
ESO gave the team permission to use and publish data derived from them (docs/DATA.md); credit "ESO".
Raw files stay in gitignored data/raw/grid/ because of their size. Layers:
  eso_10kv.gpkg          Uzdarytos_linijos_/0 and /1: 10 kV lines with feeder ID LINIJOS_ID
  eso_old_overhead.gpkg  senos_OL/3: overhead lines built more than 20 years ago (ASSETTYPE undocumented)
  eso_forest_lines.gpkg  linijos_miskams/1: overhead lines running through forest (ESO's own danger list)
Never used: TIVIS_laikinas, Sutrikimai_test (look internal). A token in ESO_TOKEN (.env) is sent when set.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import geopandas as gpd
import pandas as pd
import requests

import config

BASE = "https://services6.arcgis.com/QCymEZHwkXArKZie/arcgis/rest/services"
LAYERS = {
    "eso_10kv": [("Uzdarytos_linijos_", 0), ("Uzdarytos_linijos_", 1)],
    "eso_old_overhead": [("senos_OL", 3)],
    "eso_forest_lines": [("linijos_miskams", 1)],
}
PAGE = 2000
UA = {"User-Agent": "112-blackout-forecaster/0.2 (CASSINI hackathon research prototype)"}


def _token():
    tok = os.environ.get("ESO_TOKEN")
    env = config.ROOT / ".env"
    if not tok and env.exists():
        for line in env.read_text(encoding="utf-8").splitlines():
            if line.startswith("ESO_TOKEN="):
                tok = line.split("=", 1)[1].strip() or None
    return tok


def _get(url, params, tries=5):
    for i in range(tries):
        try:
            r = requests.get(url, params=params, headers=UA, timeout=180)
            if r.status_code == 200:
                js = r.json()
                if "error" not in js:
                    return js
                print(f"   server error: {js['error'].get('message')}", flush=True)
        except (requests.RequestException, ValueError) as e:
            print(f"   retry {i + 1}: {e.__class__.__name__}", flush=True)
        time.sleep(5 * (i + 1))
    raise RuntimeError(f"failed: {url}")


def fetch_layer(service, layer, bbox=None) -> gpd.GeoDataFrame:
    url = f"{BASE}/{service}/FeatureServer/{layer}/query"
    q = {"where": "1=1", "outFields": "*", "outSR": 3346, "f": "geojson", "returnGeometry": "true"}
    if bbox:
        q.update(geometry=",".join(map(str, bbox)), geometryType="esriGeometryEnvelope", inSR=4326,
                 spatialRel="esriSpatialRelIntersects")
    tok = _token()
    if tok:
        q["token"] = tok
    count = _get(url, {**q, "returnCountOnly": "true", "f": "json"}).get("count", 0)
    parts, offset = [], 0
    while offset < count:
        js = _get(url, {**q, "resultOffset": offset, "resultRecordCount": PAGE, "orderByFields": "OBJECTID"})
        feats = js.get("features", [])
        if not feats:
            break
        parts.append(gpd.GeoDataFrame.from_features(feats, crs=config.METRIC_CRS))
        offset += len(feats)
        print(f"   {service}/{layer}: {offset}/{count}", end="\r", flush=True)
    print(f"   {service}/{layer}: {offset} features" + " " * 20)
    if not parts:
        return gpd.GeoDataFrame(geometry=[], crs=config.METRIC_CRS)
    g = pd.concat(parts, ignore_index=True)
    g["eso_layer"] = f"{service}/{layer}"
    return gpd.GeoDataFrame(g, geometry="geometry", crs=config.METRIC_CRS)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--bbox", action="store_true", help="only config.BBOX (study area)")
    ap.add_argument("--out", default=str(config.RAW / "grid"))
    a = ap.parse_args(argv)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    bbox = config.BBOX if a.bbox else None
    summary = {}
    for name, layers in LAYERS.items():
        print(f"[eso] {name}", flush=True)
        g = pd.concat([fetch_layer(s, l, bbox) for s, l in layers], ignore_index=True)
        g = gpd.GeoDataFrame(g, geometry="geometry", crs=config.METRIC_CRS)
        g = g[g.geometry.notna() & ~g.geometry.is_empty]
        g.to_file(out / f"{name}.gpkg", driver="GPKG")
        summary[name] = {"features": int(len(g)), "km": round(float(g.length.sum() / 1000), 1)}
        print(f"   -> {name}.gpkg: {summary[name]}")
    summary.update(source=BASE, retrieved_utc=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                   bbox=bbox, credit="ESO (AB Energijos skirstymo operatorius)")
    (out / "eso_summary.json").write_text(json.dumps(summary, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
