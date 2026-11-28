"""National run: the full pipeline for each of Lithuania's 60 municipalities, then one national layer.

    python download/prepare_areas.py          # once: crop national inputs into <AREAS_ROOT>/lt-<slug>/
    python run_national.py [--workers 4] [--only varenos-r,...] [--aggregate-only]
    (same as: python run_pipeline.py --scope national)

Each municipality runs in its own process with CASSINI_PROFILE=<AREAS_ROOT>/lt-<slug>/profile.json, so it
gets exactly the district model (dispatch from its own and nearby fire stations, its own road graph).
Outputs:
  web/data/m/<slug>/*            the municipality's full map data (same files as web/data for Varėna)
  web/data/national.json         per-municipality headline numbers and series, national totals
  web/data/municipalities.geojson  simplified polygons for the choropleth
  web/data/fire_stations.geojson   every fire station in Lithuania
  web/data/lt/*.geojson          every municipality's villages, masts, crew routes, lines at risk and
                                 blocked roads in one slim layer each (the map shows all of Lithuania)
web/data/ itself stays the district run of config.py (Varėna), the default view.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import geopandas as gpd
import numpy as np

import config

ROOT = config.ROOT
WEB = ROOT / "web" / "data"
DETAIL_SLUG = "varenos-r"


def areas(only=None) -> list[Path]:
    out = sorted(p for p in config.AREAS_ROOT.glob("lt-*") if (p / "profile.json").exists())
    if only:
        keep = {f"lt-{s}" for s in only}
        out = [p for p in out if p.name in keep]
    return out


def run_one(base: Path, env_extra: dict | None = None, log_path: Path | None = None):
    """One municipality's run_pipeline.py in its own process; env_extra e.g. the forecast scenario
    (run_forecast.py: CASSINI_SCENARIO=forecast, CASSINI_WEB_DATA=web/data/forecast/<run>/m/<slug>)."""
    env = dict(os.environ, CASSINI_PROFILE=str(base / "profile.json"), CASSINI_AREAS_ROOT=str(config.AREAS_ROOT),
               CASSINI_S1_PNG="1" if base.name == f"lt-{DETAIL_SLUG}" else "0",
               PYTHONIOENCODING="utf-8")
    env.update(env_extra or {})
    for f in ("calibration.json", "osnma_status.json", "osnma_track.geojson"):  # one calibration for all areas
        p = ROOT / "data" / "processed" / f
        if p.exists():
            (base / "processed").mkdir(parents=True, exist_ok=True)
            shutil.copy2(p, base / "processed" / f)
    t = time.time()
    with open(log_path or base / "run.log", "w", encoding="utf-8") as log:
        rc = subprocess.run([sys.executable, "-X", "utf8", str(ROOT / "run_pipeline.py")], cwd=ROOT, env=env,
                            stdout=log, stderr=subprocess.STDOUT).returncode
    return base.name, rc, time.time() - t


def _series(m, key):
    v = m.get(key)
    return np.asarray(v, float) if v else np.zeros(37)


def _pct_series(v):
    """JSON list of probabilities -> compact text, one character per hour: chr(48 + round(p * 50)),
    i.e. 2 % steps ('0' = 0, 'b' = 100 %); None when the series is all zero (national layers stay small)."""
    try:
        s = json.loads(v) if isinstance(v, str) else v
        q = [int(round(float(x) * 50)) for x in s]
    except (TypeError, ValueError):
        return None
    return "".join(chr(48 + x) for x in q) if any(q) else None


# national layer: source file, kept properties, list columns turned into whole-percent series, row filter
NATIONAL_LAYERS = {
    "villages": ("villages.geojson", ["name", "place", "population", "p_silent_24h"],
                 {"p_series": "p", "p_series_plan": "pp"}, None),
    "masts": ("masts.geojson", ["mast_id", "operator", "source", "p_silent_any", "deadline_h", "battery_h"],
              {"p_down_series": "p", "p_down_series_plan": "pp"}, None),
    "routes": ("routes.geojson", ["crew", "depot", "seq", "mast_id", "arrive_h", "deadline_h", "on_time",
                                  "people_value"], {}, None),
    "lines": ("lines.geojson", ["vclass", "p_fail", "p_fail_p10", "p_fail_p90", "gust", "forest"], {},
              lambda g: g[g["p_fail"] >= 0.02]),
    "blocked": ("blocked_roads.geojson", ["kind", "p_block", "cleared_by_h"], {},
                lambda g: g[(g["kind"] != "forecast") | (g["p_block"] >= 0.2)]),
}


def national_layers(mun, web: Path = WEB, src_of=None):
    """<web>/lt/<layer>.geojson: one layer per kind for all of Lithuania, each feature tagged with
    its municipality slug (the page hides the open municipality's copy and draws its detailed layer).
    src_of(slug) -> folder with that municipality's files (default: its area run, Varėna: web/data)."""
    import pandas as pd
    out = web / "lt"
    out.mkdir(parents=True, exist_ok=True)
    counts = {}
    for key, (fname, cols, series, keep) in NATIONAL_LAYERS.items():
        parts = []
        for _, r in mun.iterrows():
            base = config.AREAS_ROOT / f"lt-{r['slug']}" / "web" / "data"
            if src_of is not None:
                base = src_of(r["slug"])
            elif r["slug"] == DETAIL_SLUG and (WEB / fname).exists():
                base = WEB  # Varėna: the detailed district run in web/data
            f = base / fname
            if not f.exists() or f.stat().st_size < 60:
                continue
            g = gpd.read_file(f)
            if not len(g):
                continue
            if keep is not None:
                g = keep(g)
            g = g[[c for c in cols if c in g] + [c for c in series if c in g] + ["geometry"]].copy()
            for c, short in series.items():
                if c in g:
                    g[short] = g.pop(c).map(_pct_series)
            g.insert(0, "slug", r["slug"])
            parts.append(g)
        if not parts:
            continue
        g = gpd.GeoDataFrame(pd.concat(parts, ignore_index=True), crs=parts[0].crs)
        if key in ("routes", "lines", "blocked"):
            g["geometry"] = g.geometry.simplify(0.0001)
        g = g[g.geometry.notna() & ~g.geometry.is_empty]   # simplify can collapse short segments to empty
        g.to_file(out / f"{key}.geojson", driver="GeoJSON", COORDINATE_PRECISION=4)
        counts[key] = len(g)
        print(f"  lt/{key}.geojson: {len(g)} features ({(out / f'{key}.geojson').stat().st_size / 1e6:.1f} MB)")
    return counts


def aggregate():
    sys.path.insert(0, str(ROOT / "download"))
    from prepare_areas import municipalities
    mun = municipalities()
    rows, totals = [], {"no_plan": np.zeros(37), "plan": np.zeros(37), "masts_down": np.zeros(37)}
    n_masts = pop = kept = 0
    status_by_layer: dict[str, dict] = {}
    for _, r in mun.iterrows():
        base = config.AREAS_ROOT / f"lt-{r['slug']}"
        meta_f = base / "web" / "data" / "meta.json"
        if not meta_f.exists():
            rows.append({"slug": r["slug"], "name": r["name"], "status": "not run"})
            continue
        m = json.loads(meta_f.read_text(encoding="utf-8"))
        dst = WEB / "m" / r["slug"]
        if dst.exists():
            shutil.rmtree(dst)
        if r["slug"] != DETAIL_SLUG:  # the detailed demo is web/data itself (district run with Sentinel-1)
            shutil.copytree(base / "web" / "data", dst)
        no_plan, plan = _series(m, "expected_people_without_112"), _series(m, "expected_people_without_112_plan")
        masts_down = _series(m, "expected_masts_down")
        totals["no_plan"] += no_plan
        totals["plan"] += plan
        totals["masts_down"] += masts_down
        n_masts += m.get("masts", 0)
        pop += m.get("people_in_area_model", 0)
        kept += m.get("people_kept_connected", 0)
        prov = {k: v["status"] for k, v in m.get("provenance", {}).items()}
        for k, s in prov.items():
            status_by_layer.setdefault(k, {}).setdefault(s, 0)
            status_by_layer[k][s] += 1
        rows.append({
            "slug": r["slug"], "name": r["name"], "status": "ok", "detail": r["slug"] == DETAIL_SLUG,
            "population": m.get("people_in_area_model"), "villages": m.get("villages"), "masts": m.get("masts"),
            "masts_at_risk": m.get("masts_at_risk"),
            "peak_people_without_112": m.get("peak_people_without_112"),
            "people_kept_connected": m.get("people_kept_connected"),
            "people_hours_avoided_0_36": m.get("people_hours_avoided_0_36"),
            "expected_people_without_112": m.get("expected_people_without_112"),
            "expected_people_without_112_plan": m.get("expected_people_without_112_plan"),
            "expected_masts_down": m.get("expected_masts_down"),
            "peak_mast_share": round(float(masts_down.max() / max(m.get("masts", 0), 1)), 3),
            "blocked_roads_by_kind": m.get("blocked_roads_by_kind"),
            "crews": len(m.get("crews", [])),
            "provenance_status": prov,
        })
    ok = [r for r in rows if r.get("status") == "ok"]
    national = {
        "scope": "national", "detail_area": DETAIL_SLUG, "storm": config.STORM_NAME,
        "storm_start_utc": config.STORM_START_UTC, "hours": list(range(37)),
        "municipalities_run": len(ok), "municipalities_total": len(mun),
        "population": int(pop), "masts": int(n_masts),
        "expected_people_without_112": [int(round(x)) for x in totals["no_plan"]],
        "expected_people_without_112_plan": [int(round(x)) for x in totals["plan"]],
        "peak_people_without_112": {"no_plan": int(round(totals["no_plan"].max())),
                                    "plan": int(round(totals["plan"].max()))},
        "people_kept_connected": int(round(kept)),
        # national mast-off-air share; calibration target ~13 % (~800 of ~6,000 base stations, LRT)
        "expected_masts_down": [round(float(x), 1) for x in totals["masts_down"]],
        "peak_mast_share": round(float(totals["masts_down"].max() / max(n_masts, 1)), 3),
        "provenance_by_layer": status_by_layer,
        "layers": {},
        "municipalities": rows,
        "generated_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }
    WEB.mkdir(parents=True, exist_ok=True)
    national["layers"] = {k: f"lt/{k}.geojson" for k in national_layers(mun)}
    s1j = WEB / "s1_lt" / "s1_lt.json"
    if s1j.exists():  # national Sentinel-1 overview images (download/get_s1_national.py)
        national["s1_images"] = json.loads(s1j.read_text(encoding="utf-8"))
    (WEB / "national.json").write_text(json.dumps(national, ensure_ascii=False, indent=1), encoding="utf-8")
    by = {r["slug"]: r for r in rows}
    g = mun.copy()
    g["geometry"] = g.geometry.simplify(300, preserve_topology=True)
    g["peak_no_plan"] = [((by[s].get("peak_people_without_112") or {}).get("no_plan")) for s in g["slug"]]
    g["peak_plan"] = [((by[s].get("peak_people_without_112") or {}).get("plan")) for s in g["slug"]]
    g["population"] = [by[s].get("population") for s in g["slug"]]
    g["peak_mast_share"] = [by[s].get("peak_mast_share") for s in g["slug"]]
    g["detail"] = g["slug"] == DETAIL_SLUG
    g[["slug", "name", "peak_no_plan", "peak_plan", "population", "peak_mast_share", "detail", "geometry"]] \
        .to_crs("EPSG:4326").to_file(WEB / "municipalities.geojson", driver="GeoJSON", COORDINATE_PRECISION=4)
    root_meta = WEB / "meta.json"  # announce the national files to the page (C09 v2 `national`)
    if root_meta.exists():
        m = json.loads(root_meta.read_text(encoding="utf-8"))
        m["national"] = "national.json"
        root_meta.write_text(json.dumps(m, ensure_ascii=False, indent=1), encoding="utf-8")
    fire = ROOT / "data" / "raw" / "fire" / "fire_stations.gpkg"
    if fire.exists():
        st = gpd.read_file(fire).to_crs("EPSG:4326")
        cols = [c for c in ("name", "kind", "municipality", "source", "crews") if c in st]
        st[cols + ["geometry"]].to_file(WEB / "fire_stations.geojson", driver="GeoJSON", COORDINATE_PRECISION=5)
    print(f"national: {len(ok)} of {len(mun)} municipalities; peak {national['peak_people_without_112']}, "
          f"peak mast share {national['peak_mast_share']:.1%} of {n_masts} masts")
    return national


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--only", help="comma-separated municipality slugs")
    ap.add_argument("--aggregate-only", action="store_true")
    a = ap.parse_args(argv)
    if not a.aggregate_only:
        todo = areas(a.only.split(",") if a.only else None)
        if not todo:
            raise SystemExit(f"no area profiles in {config.AREAS_ROOT}; run download/prepare_areas.py first")
        t0 = time.time()
        print(f"Running {len(todo)} municipalities with {a.workers} workers")
        with ThreadPoolExecutor(a.workers) as ex:
            for name, rc, secs in ex.map(run_one, todo):
                print(f"  {name}: {'ok' if rc == 0 else f'FAILED rc={rc} (see run.log)'} in {secs:.0f} s",
                      flush=True)
        print(f"all runs: {time.time() - t0:.0f} s")
    aggregate()


if __name__ == "__main__":
    main()
