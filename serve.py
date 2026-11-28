"""Local operations server: the map plus re-planning with the operator's own resources.

    python serve.py                      # http://127.0.0.1:8765  (only this computer)
    python serve.py --host 0.0.0.0       # the local network too (no login: use only on a trusted network)

Serves web/ like `python -m http.server` and adds a small JSON API (standard library only):
  GET  /api/status            server present, the running job, the latest forecast run, saved plans
  POST /api/plan              {base, depots: [{name, crews, generators}], mobilise_h?, fuel_h?}
                              re-runs run_pipeline.py with that inventory (about 20 s per municipality) into
                              web/data/plans/<id>/; base is the data folder the page shows (storm case, a
                              municipality, the latest forecast or an earlier plan)
  POST /api/refresh           runs run_forecast.py --all (fetch the forecast, run every municipality, publish)
  GET  /api/jobs/<id>         state (running | done | failed), log tail, the result folder
Only one model job runs at a time, also against a scheduled run_forecast.py (both take
data/processed/forecast_runs/run.lock). Inputs are validated (depot names must exist in that area's depots,
crews and generators 0..20, mobilisation 0..12 h, fuel 1..72 h); no shell is used. POSTs must be
application/json from this page (same Host/Origin; on 127.0.0.1 the Host must be a loopback name), which
blocks other web sites the operator has open from starting runs.
For municipality plans CASSINI_AREAS_ROOT must point at the area profiles (see docs/OPERATIONS.md).
"""
from __future__ import annotations

import argparse
import json
import os
import re
import secrets
import subprocess
import sys
import threading
import time
from functools import partial
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parent
WEB = ROOT / "web"
DATA = WEB / "data"
PLANS = DATA / "plans"
MAX_BODY = 64 * 1024
MAX_UNITS = 20
LOG_TAIL = 2500
SLUG = r"[a-z0-9][a-z0-9_-]{0,39}"
RUN = r"\d{8}T\d{2}Z(?:-\d{1,3})?"
PLAN = r"\d{8}T\d{6}-[0-9a-f]{6}"

LOCK_FILE = ROOT / "data" / "processed" / "forecast_runs" / "run.lock"
LOOPBACK = {"127.0.0.1", "localhost", "::1", "[::1]"}

JOBS: dict[str, dict] = {}
JOB_LOCK = threading.Lock()


class BadRequest(ValueError):
    pass


# --- validation (tests/test_serve_api.py) ----------------------------------------------------------------
def areas_root() -> Path:
    return Path(os.environ.get("CASSINI_AREAS_ROOT") or ROOT / "data" / "areas")


def latest_run():
    f = DATA / "forecast" / "latest.json"
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else None


def parse_base(base: str) -> dict:
    """Data folder of the page -> what to re-run: {slug (None = district), scenario, origin}."""
    if not isinstance(base, str) or len(base) > 120:
        raise BadRequest("base must be a data folder")
    b = base.strip()
    b = b if b.endswith("/") else b + "/"
    if b == "data/":
        return {"slug": None, "scenario": "", "origin": b}
    if b == "data/scenarios/today/":
        return {"slug": None, "scenario": "forecast", "origin": b}
    m = re.fullmatch(rf"data/m/({SLUG})/", b)
    if m:
        return {"slug": m.group(1), "scenario": "", "origin": b}
    m = re.fullmatch(rf"data/forecast/({RUN})/m/({SLUG})/", b)
    if m:
        latest = latest_run()
        if not latest or latest.get("run") != m.group(1):
            raise BadRequest("re-planning works on the latest forecast run only; open the latest forecast first")
        return {"slug": m.group(2), "scenario": "forecast", "origin": b}
    m = re.fullmatch(rf"data/plans/({PLAN})/", b)
    if m:
        f = PLANS / m.group(1) / "plan.json"
        if not f.exists():
            raise BadRequest("unknown plan")
        p = json.loads(f.read_text(encoding="utf-8"))
        return parse_base(p["origin"])  # re-plan from the same origin, not on top of a plan
    raise BadRequest("unknown data folder")


def depot_names(origin: str) -> list[str]:
    f = (WEB / origin / "depots.geojson").resolve()
    if not f.is_relative_to(DATA.resolve()) or not f.exists():
        raise BadRequest("no depots for this area")
    feats = json.loads(f.read_text(encoding="utf-8")).get("features", [])
    return [str((x.get("properties") or {}).get("name")) for x in feats]


def _int(v, what):
    if isinstance(v, bool) or not isinstance(v, int) or not 0 <= v <= MAX_UNITS:
        raise BadRequest(f"{what} must be a whole number 0..{MAX_UNITS}")
    return v


def _num(v, lo, hi, what):
    if v is None:
        return None
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not lo <= v <= hi:
        raise BadRequest(f"{what} must be a number {lo}..{hi}")
    return float(v)


def validate_plan(body: dict, names: list[str]) -> dict:
    if not isinstance(body, dict):
        raise BadRequest("JSON object expected")
    rows = body.get("depots")
    if not isinstance(rows, list) or not rows or len(rows) > 200:
        raise BadRequest("depots must be a nonempty list")
    known, seen, out = set(names), set(), []
    for r in rows:
        if not isinstance(r, dict) or not isinstance(r.get("name"), str) or r["name"] not in known \
                or r["name"] in seen:
            raise BadRequest(f"unknown or duplicate depot: {r.get('name') if isinstance(r, dict) else r!r}")
        seen.add(r["name"])
        crews = _int(r.get("crews"), f"{r['name']}: crews")
        gens = _int(r.get("generators"), f"{r['name']}: generators")
        out.append({"name": r["name"], "crews": crews, "generators": gens, "connectors": []})
    return {"depots": out,
            "mobilise_h": _num(body.get("mobilise_h"), 0, 12, "mobilisation delay (h)"),
            "fuel_h": _num(body.get("fuel_h"), 1, 72, "generator fuel (h)")}


# --- jobs ------------------------------------------------------------------------------------------------
def busy():
    return any(j["state"] == "running" for j in JOBS.values())


def forecast_locked() -> bool:
    """True while a run_forecast.py (cron or Refresh) or a plan holds the shared lock."""
    if not LOCK_FILE.exists():
        return False
    from run_forecast import lock_stale   # numpy etc. load only when a lock exists
    return not lock_stale(LOCK_FILE)


def _run_job(job_id, cmd, env, log_path, on_done=None, take_lock=False):
    job, rc = JOBS[job_id], -1
    try:
        with open(log_path, "w", encoding="utf-8") as log:
            if take_lock:   # a plan reads <area>/raw/forecast, which a scheduled fetch rewrites
                from run_forecast import Lock
                with Lock(LOCK_FILE):
                    rc = subprocess.run(cmd, cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT).returncode
            else:
                rc = subprocess.run(cmd, cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT).returncode
    except (Exception, SystemExit) as ex:   # never leave a job "running": busy() would block every later run
        try:
            with open(log_path, "a", encoding="utf-8") as log:
                log.write(f"\nserve.py: {ex}\n")
        except OSError:
            pass
    finally:
        job["state"] = "done" if rc == 0 else "failed"
        job["finished_utc"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        if on_done:
            on_done(rc)


def check_free():
    if busy() or forecast_locked():
        raise BadRequest("another model run is in progress; wait for it to finish")


def start_job(kind, cmd, env, log_path, result=None, on_done=None, take_lock=False):
    with JOB_LOCK:
        check_free()
        job_id = result["id"] if result else time.strftime("%Y%m%dT%H%M%S", time.gmtime()) + "-" + secrets.token_hex(3)
        JOBS[job_id] = {"id": job_id, "kind": kind, "state": "running", "log": str(log_path),
                        "started_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                        "base": result.get("base") if result else None}
    threading.Thread(target=_run_job, args=(job_id, cmd, env, log_path, on_done, take_lock), daemon=True).start()
    return JOBS[job_id]


def plan(body: dict) -> dict:
    if not isinstance(body, dict):
        raise BadRequest("JSON object expected")
    target = parse_base(body.get("base"))
    clean = validate_plan(body, depot_names(target["origin"]))
    prof = None
    if target["slug"]:
        prof = areas_root() / f"lt-{target['slug']}" / "profile.json"
        if not prof.exists():
            raise BadRequest(f"no area profile {prof}; set CASSINI_AREAS_ROOT before starting serve.py")
    check_free()   # before any folder is made: a refused plan must not leave a "running" plan behind
    plan_id = time.strftime("%Y%m%dT%H%M%S", time.gmtime()) + "-" + secrets.token_hex(3)
    out = PLANS / plan_id
    out.mkdir(parents=True)
    now = time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime())
    (out / "inventory.json").write_text(json.dumps({"source": f"operator input {now}", "depots": clean["depots"]},
                                                   ensure_ascii=False, indent=1), encoding="utf-8")
    info = {"id": plan_id, "origin": target["origin"], "slug": target["slug"], "scenario": target["scenario"] or "storm",
            "created_utc": now, "inputs": clean, "state": "running"}
    (out / "plan.json").write_text(json.dumps(info, ensure_ascii=False, indent=1), encoding="utf-8")
    env = dict(os.environ, PYTHONIOENCODING="utf-8", CASSINI_WEB_DATA=str(out), CASSINI_INVENTORY=str(out / "inventory.json"),
               CASSINI_S1_PNG="0", CASSINI_SCENARIO=target["scenario"], CASSINI_PROFILE="")
    if prof:
        env["CASSINI_PROFILE"] = str(prof)
    for key, var in (("mobilise_h", "CASSINI_MOBILISE_H"), ("fuel_h", "CASSINI_PLAN_FUEL_H")):
        env.pop(var, None)
        if clean[key] is not None:
            env[var] = f"{clean[key]:g}"

    def done(rc):
        info["state"] = "done" if rc == 0 else "failed"
        (out / "plan.json").write_text(json.dumps(info, ensure_ascii=False, indent=1), encoding="utf-8")

    try:
        return start_job("plan", [sys.executable, "-X", "utf8", str(ROOT / "run_pipeline.py")], env, out / "run.log",
                         {"id": plan_id, "base": f"data/plans/{plan_id}/"}, done, take_lock=True)
    except BadRequest:   # lost a race with another job: remove the folder made above
        import shutil
        shutil.rmtree(out, ignore_errors=True)
        raise


def refresh() -> dict:
    logs = ROOT / "data" / "processed" / "forecast_runs"
    logs.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    return start_job("refresh", [sys.executable, "-X", "utf8", str(ROOT / "run_forecast.py"), "--all"], env,
                     logs / f"refresh-{time.strftime('%Y%m%dT%H%M%S', time.gmtime())}.log")


def saved_plans(limit=30):
    out = []
    for f in sorted(PLANS.glob("*/plan.json"), reverse=True)[:limit]:
        try:
            p = json.loads(f.read_text(encoding="utf-8"))
        except ValueError:
            continue
        out.append({k: p.get(k) for k in ("id", "origin", "slug", "scenario", "created_utc", "state")}
                   | {"base": f"data/plans/{p.get('id')}/"})
    return out


def job_view(job):
    tail = ""
    try:
        tail = Path(job["log"]).read_text(encoding="utf-8", errors="replace")[-LOG_TAIL:]
    except OSError:
        pass
    return {k: v for k, v in job.items() if k != "log"} | {"log_tail": tail}


# --- HTTP ------------------------------------------------------------------------------------------------
class Handler(SimpleHTTPRequestHandler):
    server_version = "MobileSignalOps/1"

    def _json(self, obj, status=HTTPStatus.OK):
        data = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def end_headers(self):
        if not self.path.startswith("/api/"):
            self.send_header("Cache-Control", "no-cache")  # new runs and plans show up without a hard reload
        super().end_headers()

    def do_GET(self):
        if self.path.split("?")[0] == "/api/status":
            running = next((job_view(j) for j in JOBS.values() if j["state"] == "running"), None)
            return self._json({"server": "mobile-signal-ops", "version": 1, "job": running, "latest": latest_run(),
                               "plans": saved_plans(), "areas_root": areas_root().exists()})
        m = re.fullmatch(rf"/api/jobs/({PLAN}|\d{{8}}T\d{{6}}-[0-9a-f]{{6}})", self.path.split("?")[0])
        if m:
            job = JOBS.get(m.group(1))
            return self._json(job_view(job)) if job else self._json({"error": "unknown job"}, HTTPStatus.NOT_FOUND)
        if self.path.startswith("/api/"):
            return self._json({"error": "unknown endpoint"}, HTTPStatus.NOT_FOUND)
        return super().do_GET()

    def _same_origin(self) -> bool:
        """CSRF / DNS-rebinding guard: JSON only, Origin (when sent) equals Host, loopback Host on loopback."""
        ctype = (self.headers.get("Content-Type") or "").split(";")[0].strip().lower()
        host = (self.headers.get("Host") or "").strip().lower()
        origin = (self.headers.get("Origin") or "").strip().lower()
        if ctype != "application/json" or not host:
            return False
        if origin and origin not in (f"http://{host}", f"https://{host}"):
            return False
        bound = self.server.server_address[0]
        name = host.rsplit(":", 1)[0] if not host.startswith("[") else host.split("]")[0] + "]"
        return bound not in ("127.0.0.1", "::1", "localhost") or name in LOOPBACK

    def do_POST(self):
        path = self.path.split("?")[0]
        try:
            if not self._same_origin():
                return self._json({"error": "send application/json from the map page"}, HTTPStatus.FORBIDDEN)
            n = int(self.headers.get("Content-Length") or 0)
            if n < 0 or n > MAX_BODY:
                raise BadRequest("request too large" if n > 0 else "bad Content-Length")
            body = json.loads(self.rfile.read(n) or b"{}") if n else {}
            if not isinstance(body, dict):
                raise BadRequest("JSON object expected")
            if path == "/api/plan":
                return self._json(job_view(plan(body)), HTTPStatus.ACCEPTED)
            if path == "/api/refresh":
                return self._json(job_view(refresh()), HTTPStatus.ACCEPTED)
            return self._json({"error": "unknown endpoint"}, HTTPStatus.NOT_FOUND)
        except BadRequest as e:
            return self._json({"error": str(e)}, HTTPStatus.BAD_REQUEST)
        except ValueError:
            return self._json({"error": "invalid JSON"}, HTTPStatus.BAD_REQUEST)

    def log_message(self, fmt, *args):
        if self.path.startswith("/api/"):
            super().log_message(fmt, *args)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8765)
    a = ap.parse_args(argv)
    if a.host not in ("127.0.0.1", "localhost", "::1"):
        print("WARNING: the server has no login; anyone on this network can start model runs.")
    PLANS.mkdir(parents=True, exist_ok=True)
    httpd = ThreadingHTTPServer((a.host, a.port), partial(Handler, directory=str(WEB)))
    print(f"Mobile Signal Blackout Forecaster: http://{'127.0.0.1' if a.host in ('0.0.0.0', '::') else a.host}:{a.port}"
          f"  (areas: {areas_root()}{'' if areas_root().exists() else ' - missing, municipality plans disabled'})")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
