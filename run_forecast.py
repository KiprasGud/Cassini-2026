"""Operational forecast run: fetch the weather forecast, run the model for every municipality, publish.

    python run_forecast.py                    # fetch + run watch/warning areas + aggregate (schedule every 6 h)
    python run_forecast.py --all              # also run calm areas (slower; they give a calm map)
    python run_forecast.py --only varenos-r,skuodo-r --no-fetch
    (needs the area profiles of download/prepare_areas.py under CASSINI_AREAS_ROOT; see docs/OPERATIONS.md)

Steps
  1. download/get_forecast.py: one 7-day forecast grid + ECMWF ensemble -> <area>/raw/forecast/ (status per area)
  2. run_pipeline.py per municipality with CASSINI_SCENARIO=forecast, output web/data/forecast/<run>/m/<slug>/;
     calm areas are not run unless --all ("no storm forecast, model not run")
  3. web/data/forecast/<run>/national.json + municipalities.geojson + lt/*.geojson (same shape as the national run,
     plus forecast status, storm probability, onset and the first expected loss of mobile signal per municipality)
  4. web/data/forecast/latest.json (the page opens it by default) and index.json (the last KEEP_RUNS runs)
The district of config.py (Varėna, data/raw/forecast) is also run into web/data/scenarios/today/.
A lock file stops two runs overlapping (serve.py takes the same lock for re-plans); logs go to
data/processed/forecast_runs/. A run never overwrites a published run: a second run in the same hour gets the
folder <run>-2, and latest.json switches only after the new folder is complete. --only builds a run folder but
does not publish it (the other municipalities would show as not run).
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

import numpy as np

import config
import run_national as rn

ROOT = config.ROOT
WEB = ROOT / "web" / "data"
FC = WEB / "forecast"
LOGS = ROOT / "data" / "processed" / "forecast_runs"
KEEP_RUNS = 20
FIRST_LOSS_P = 0.3      # a village counts for "first loss of signal" when p_silent_24h >= this
STALE_LOCK_S = 3 * 3600


def _rmtree(p: Path):
    """shutil.rmtree that also works past the Windows 260-character path limit (deep checkouts)."""
    target = str(p.resolve())
    if os.name == "nt" and not target.startswith("\\\\?\\"):
        target = "\\\\?\\" + target
    shutil.rmtree(target, ignore_errors=True)


def _long(p: Path) -> str:
    target = str(Path(p).resolve())
    return "\\\\?\\" + target if os.name == "nt" and not target.startswith("\\\\?\\") else target


def area_out(slug: str) -> Path:
    """Where a municipality's forecast run writes (short path under AREAS_ROOT; published by copy)."""
    return config.AREAS_ROOT / f"lt-{slug}" / "web" / "forecast"


def run_id(issued_utc: str) -> str:
    return issued_utc.replace("-", "").replace(":", "")[:11] + "Z"   # 2026-11-28T19:00:00Z -> 20261128T19Z


def _alive(pid: int) -> bool:
    if pid <= 0:
        return False
    if os.name == "nt":   # os.kill(pid, 0) would send CTRL_C_EVENT on Windows
        import ctypes
        k = ctypes.windll.kernel32
        h = k.OpenProcess(0x1000, False, pid)   # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            return False
        code = ctypes.c_ulong()
        ok = k.GetExitCodeProcess(h, ctypes.byref(code))
        k.CloseHandle(h)
        return bool(ok) and code.value == 259     # STILL_ACTIVE
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def lock_stale(path: Path) -> bool:
    """A lock is stale when its process is gone or it is older than STALE_LOCK_S."""
    try:
        pid = int(path.read_text(encoding="utf-8").strip() or 0)
        age = time.time() - path.stat().st_mtime
    except (OSError, ValueError):
        return True
    return age > STALE_LOCK_S or not _alive(pid)


class Lock:
    def __init__(self, path: Path):
        self.path = path

    def __enter__(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        for attempt in (0, 1):
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                break
            except FileExistsError:
                if attempt or not lock_stale(self.path):
                    raise SystemExit(f"another forecast or plan run is in progress ({self.path})")
                # move aside, not delete-then-create: two processes that both see a stale lock cannot both win O_EXCL
                tmp = self.path.with_suffix(f".stale{os.getpid()}")
                try:
                    os.replace(self.path, tmp)
                    tmp.unlink(missing_ok=True)
                except OSError:
                    pass
        os.write(fd, str(os.getpid()).encode())
        os.close(fd)
        return self

    def __exit__(self, *exc):
        self.path.unlink(missing_ok=True)


def first_loss(villages_geojson: Path):
    """-> (earliest median hour a likely village loses mobile signal, its name, villages counted) or Nones."""
    if not villages_geojson.exists():
        return None, None, 0
    feats = json.loads(villages_geojson.read_text(encoding="utf-8")).get("features", [])
    best, name, n = None, None, 0
    for f in feats:
        p = f.get("properties") or {}
        if (p.get("p_silent_24h") or 0) >= FIRST_LOSS_P and p.get("median_silent_start_h") is not None:
            n += 1
            if best is None or p["median_silent_start_h"] < best:
                best, name = float(p["median_silent_start_h"]), p.get("name")
    return best, name, n


def at_hour(start_utc: str, h):
    if h is None:
        return None
    return str(np.datetime_as_string(np.datetime64(start_utc) + np.timedelta64(int(round(h * 60)), "m"), unit="m"))


def aggregate(run_dir: Path, fmeta: dict, ran: dict, issued: str):
    sys.path.insert(0, str(ROOT / "download"))
    from prepare_areas import municipalities
    mun = municipalities()
    rows, totals = [], {"no_plan": np.zeros(37), "plan": np.zeros(37)}
    pop = n_masts = kept = 0
    for _, r in mun.iterrows():
        slug = r["slug"]
        fm = fmeta.get(slug, {})
        row = {"slug": slug, "name": r["name"], "forecast_status": fm.get("status", "unknown"),
               "daily": fm.get("daily"), "peak_gust_utc": fm.get("peak_gust_utc"),
               "p_storm": fm.get("p_storm"), "p_storm_any": fm.get("p_storm_any"),
               "onset_utc": fm.get("onset_utc") or fm.get("ensemble_onset_utc"),
               "onset_from": "forecast" if fm.get("onset_utc") else "ensemble" if fm.get("ensemble_onset_utc") else None,
               "start_utc": fm.get("start_utc"), "forecast_peak_gust_ms": fm.get("forecast_peak_gust_ms"),
               "detail": False}
        meta_f = area_out(slug) / "meta.json"
        if ran.get(slug) != 0 or not meta_f.exists():
            row["status"] = "not_run" if slug not in ran else "failed"
            rows.append(row)
            continue
        m = json.loads(meta_f.read_text(encoding="utf-8"))
        no_plan, plan = rn._series(m, "expected_people_without_112"), rn._series(m, "expected_people_without_112_plan")
        totals["no_plan"] += no_plan
        totals["plan"] += plan
        pop += m.get("people_in_area_model", 0)
        n_masts += m.get("masts", 0)
        kept += m.get("people_kept_connected", 0)
        fl_h, fl_name, fl_n = first_loss(area_out(slug) / "villages.geojson")
        row.update({
            "status": "ok", "population": m.get("people_in_area_model"), "villages": m.get("villages"),
            "masts": m.get("masts"), "masts_at_risk": m.get("masts_at_risk"),
            "peak_people_without_112": m.get("peak_people_without_112"),
            "people_kept_connected": m.get("people_kept_connected"),
            "people_hours_avoided_0_36": m.get("people_hours_avoided_0_36"),
            "expected_people_without_112": m.get("expected_people_without_112"),
            "expected_people_without_112_plan": m.get("expected_people_without_112_plan"),
            "peak_mast_share": round(float(rn._series(m, "expected_masts_down").max() / max(m.get("masts", 0), 1)), 3),
            "crews": len(m.get("crews", [])),
            "villages_likely_cut_off": fl_n, "first_loss_h": fl_h, "first_loss_village": fl_name,
            "first_loss_utc": at_hour(m.get("storm_start_utc") or fm.get("start_utc"), fl_h),
            "provenance_status": {k: v["status"] for k, v in m.get("provenance", {}).items()},
        })
        rows.append(row)
    order = {"warning": 0, "watch": 1, "calm": 2}
    rows.sort(key=lambda x: (order.get(x["forecast_status"], 3), x.get("first_loss_utc") or x.get("onset_utc") or "9",
                             -((x.get("peak_people_without_112") or {}).get("no_plan") or 0)))
    counts = {k: sum(1 for x in rows if x["forecast_status"] == k) for k in ("warning", "watch", "calm")}
    national = {
        "scope": "forecast", "run": run_dir.name, "issued_utc": issued, "detail_area": None,
        "storm": f"weather forecast fetched {issued.replace('T', ' ').rstrip('Z')} UTC",
        "storm_start_utc": None, "hours": list(range(37)),
        "municipalities_run": sum(1 for x in rows if x["status"] == "ok"), "municipalities_total": len(mun),
        "status_counts": counts, "population": int(pop), "masts": int(n_masts),
        # sum of per-area series; areas have different T+0 (their own onset), so this is an upper envelope
        "expected_people_without_112": [int(round(x)) for x in totals["no_plan"]],
        "expected_people_without_112_plan": [int(round(x)) for x in totals["plan"]],
        "peak_people_without_112": {"no_plan": int(round(totals["no_plan"].max())),
                                    "plan": int(round(totals["plan"].max()))},
        "people_kept_connected": int(round(kept)), "layers": {}, "municipalities": rows,
        "source": "Open-Meteo forecast + ECMWF IFS ensemble (CC BY 4.0); model as in docs/MODEL.md",
        "generated_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }
    national["layers"] = {k: f"lt/{k}.geojson" for k in
                          rn.national_layers(mun[mun["slug"].isin([x["slug"] for x in rows if x["status"] == "ok"])],
                                             web=run_dir, src_of=area_out)}
    (run_dir / "national.json").write_text(json.dumps(national, ensure_ascii=False, indent=1), encoding="utf-8")
    by = {x["slug"]: x for x in rows}
    g = mun.copy()
    g["geometry"] = g.geometry.simplify(300, preserve_topology=True)
    g["peak_no_plan"] = [((by[s].get("peak_people_without_112") or {}).get("no_plan")) for s in g["slug"]]
    g["peak_plan"] = [((by[s].get("peak_people_without_112") or {}).get("plan")) for s in g["slug"]]
    g["population"] = [by[s].get("population") for s in g["slug"]]
    g["peak_mast_share"] = [by[s].get("peak_mast_share") for s in g["slug"]]
    g["forecast_status"] = [by[s]["forecast_status"] for s in g["slug"]]
    g["p_storm"] = [by[s].get("p_storm") for s in g["slug"]]
    g["onset_utc"] = [by[s].get("onset_utc") for s in g["slug"]]
    g["first_loss_utc"] = [by[s].get("first_loss_utc") for s in g["slug"]]
    g["detail"] = False
    g[["slug", "name", "peak_no_plan", "peak_plan", "population", "peak_mast_share", "forecast_status", "p_storm",
       "onset_utc", "first_loss_utc", "detail", "geometry"]] \
        .to_crs("EPSG:4326").to_file(run_dir / "municipalities.geojson", driver="GeoJSON", COORDINATE_PRECISION=4)
    return national


def note_attempt(error: str | None):
    """index.json last_attempt: the page shows a failed refresh next to the age of the live run."""
    FC.mkdir(parents=True, exist_ok=True)
    idx_f = FC / "index.json"
    idx = json.loads(idx_f.read_text(encoding="utf-8")) if idx_f.exists() else {"runs": []}
    idx["last_attempt"] = {"utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "error": error}
    idx_f.write_text(json.dumps(idx, ensure_ascii=False, indent=1), encoding="utf-8")


def publish(run_dir: Path, national: dict):
    worst = next((x for x in national["municipalities"] if x["status"] == "ok"), None)
    entry = {"run": run_dir.name, "issued_utc": national["issued_utc"], "path": f"forecast/{run_dir.name}/",
             "status_counts": national["status_counts"], "municipalities_run": national["municipalities_run"],
             "peak_people_without_signal": national["peak_people_without_112"]["no_plan"],
             "first": None if not worst else {k: worst.get(k) for k in
                                              ("slug", "name", "forecast_status", "onset_utc", "first_loss_utc",
                                               "first_loss_village", "p_storm")},
             "generated_utc": national["generated_utc"]}
    idx_f = FC / "index.json"
    runs = json.loads(idx_f.read_text(encoding="utf-8")).get("runs", []) if idx_f.exists() else []
    runs = [entry] + [r for r in runs if r["run"] != entry["run"]]
    for old in runs[KEEP_RUNS:]:
        _rmtree(FC / old["run"])
    runs = runs[:KEEP_RUNS]
    idx_f.write_text(json.dumps({"runs": runs, "last_attempt": {"utc": entry["generated_utc"], "error": None}},
                                ensure_ascii=False, indent=1), encoding="utf-8")
    (FC / "latest.json").write_text(json.dumps(entry, ensure_ascii=False, indent=1), encoding="utf-8")
    return entry


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--only", help="comma-separated municipality slugs")
    ap.add_argument("--all", action="store_true", help="also run areas with a calm forecast")
    ap.add_argument("--no-fetch", action="store_true", help="reuse the forecast already in <area>/raw/forecast")
    ap.add_argument("--no-district", action="store_true", help="skip web/data/scenarios/today (Varėna district)")
    a = ap.parse_args(argv)
    only = a.only.split(",") if a.only else None
    with Lock(LOGS / "run.lock"):
        t0 = time.time()
        if not a.no_fetch:
            sys.path.insert(0, str(ROOT / "download"))
            import get_forecast
            sel = (only or [b.name[3:] for b in rn.areas(None)]) + ([] if a.no_district else ["district"])
            try:
                get_forecast.main([] if not only and not a.no_district else ["--only", ",".join(sel)])
            except Exception as ex:   # keep the last good run published; tell the page why it is old
                note_attempt(f"weather fetch failed: {type(ex).__name__}: {ex}")
                raise SystemExit(f"weather forecast fetch failed ({ex}); the last published run stays live")
        areas = rn.areas(only)
        if not areas:
            raise SystemExit(f"no area profiles in {config.AREAS_ROOT}; run download/prepare_areas.py first")
        fmeta = {}
        for base in areas:
            f = base / "raw" / "forecast" / "forecast_meta.json"
            if f.exists():
                fmeta[base.name[3:]] = json.loads(f.read_text(encoding="utf-8"))
        issued = max((m["issued_utc"] for m in fmeta.values()), default=None)
        if not issued:
            raise SystemExit("no forecast found; run without --no-fetch")
        run_dir = FC / run_id(issued)
        n = 2
        while run_dir.exists():   # never delete a run that latest.json may point at
            run_dir = FC / f"{run_id(issued)}-{n}"
            n += 1
        (run_dir / "m").mkdir(parents=True)
        log_dir = LOGS / run_dir.name
        log_dir.mkdir(parents=True, exist_ok=True)
        todo = [b for b in areas if b.name[3:] in fmeta and (a.all or fmeta[b.name[3:]].get("status") != "calm")]
        print(f"forecast {issued}: {len(todo)} of {len(areas)} municipalities to run "
              f"({sum(1 for m in fmeta.values() if m.get('status') == 'calm')} calm"
              f"{', run anyway' if a.all else ', not run'})", flush=True)

        def one(base):
            slug = base.name[3:]
            out = area_out(slug)
            _rmtree(out)
            env = {"CASSINI_SCENARIO": "forecast", "CASSINI_WEB_DATA": str(out), "CASSINI_S1_PNG": "0"}
            t1 = time.time()
            try:
                rc, secs = rn.run_one(base, env, log_dir / f"{slug}.log")[1:]
                if rc == 0:  # the web folder can be deeper than the Windows 260-character limit: copy with \\?\
                    shutil.copytree(_long(out), _long(run_dir / "m" / slug))
            except Exception as ex:   # one area failing must not stop the others from being published
                with open(log_dir / f"{slug}.log", "a", encoding="utf-8") as log:
                    log.write(f"\nrun_forecast: {type(ex).__name__}: {ex}\n")
                rc, secs = -1, time.time() - t1
            return slug, rc, secs

        ran = {}
        with ThreadPoolExecutor(max(1, a.workers)) as ex:
            for slug, rc, secs in ex.map(one, todo):
                ran[slug] = rc
                log = log_dir / f"{slug}.log"
                print(f"  {slug}: {'ok' if rc == 0 else f'FAILED rc={rc} (see {log})'} in {secs:.0f} s", flush=True)
        if not a.no_district and (config.RAW / "forecast" / "forecast_meta.json").exists():
            with open(log_dir / "district.log", "w", encoding="utf-8") as log:
                env = {k: v for k, v in os.environ.items() if k != "CASSINI_WEB_DATA"}   # default: scenarios/today
                rc = subprocess.run([sys.executable, "-X", "utf8", str(ROOT / "run_pipeline.py"), "--scenario", "forecast"],
                                    cwd=ROOT, env=dict(env, PYTHONIOENCODING="utf-8", CASSINI_PROFILE=""),
                                    stdout=log, stderr=subprocess.STDOUT).returncode
            print(f"  district (web/data/scenarios/today): {'ok' if rc == 0 else f'FAILED rc={rc}'}", flush=True)
        national = aggregate(run_dir, fmeta, ran, issued)
        if only:
            print(f"built {run_dir} for {len(only)} municipalities; not published (--only)")
            return None
        entry = publish(run_dir, national)
        print(f"published {entry['path']}: {entry['status_counts']}, {national['municipalities_run']} run, "
              f"peak {entry['peak_people_without_signal']} people without signal; {time.time() - t0:.0f} s")
        return entry


if __name__ == "__main__":
    main()
