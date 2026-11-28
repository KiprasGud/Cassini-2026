"""serve.py: input validation, data-folder parsing and the HTTP API (the model job is mocked)."""
import json
import threading
import urllib.error
import urllib.request
from functools import partial
from http.server import ThreadingHTTPServer

import pytest

import serve


def test_parse_base_known_folders(tmp_path, monkeypatch):
    assert serve.parse_base("data/") == {"slug": None, "scenario": "", "origin": "data/"}
    assert serve.parse_base("data/m/vilniaus-r/")["slug"] == "vilniaus-r"
    assert serve.parse_base("data/scenarios/today")["scenario"] == "forecast"
    monkeypatch.setattr(serve, "latest_run", lambda: {"run": "20261201T06Z"})
    assert serve.parse_base("data/forecast/20261201T06Z/m/skuodo-r/") == {
        "slug": "skuodo-r", "scenario": "forecast", "origin": "data/forecast/20261201T06Z/m/skuodo-r/"}
    with pytest.raises(serve.BadRequest, match="latest"):
        serve.parse_base("data/forecast/20261130T06Z/m/skuodo-r/")


@pytest.mark.parametrize("bad", ["../etc/", "data/../../x/", "data/m/../../", "/etc/passwd", "data/m/UPPER/", 5, None, "x" * 200])
def test_parse_base_rejects(bad):
    with pytest.raises(serve.BadRequest):
        serve.parse_base(bad)


def test_validate_plan():
    names = ["A", "B"]
    ok = serve.validate_plan({"depots": [{"name": "A", "crews": 2, "generators": 6}], "mobilise_h": 1.5}, names)
    assert ok["depots"] == [{"name": "A", "crews": 2, "generators": 6, "connectors": []}]
    assert ok["mobilise_h"] == 1.5 and ok["fuel_h"] is None
    for body in ({"depots": []}, {"depots": [{"name": "C", "crews": 1, "generators": 1}]},
                 {"depots": [{"name": "A", "crews": 21, "generators": 1}]},
                 {"depots": [{"name": "A", "crews": True, "generators": 1}]},
                 {"depots": [{"name": "A", "crews": 1, "generators": 1}, {"name": "A", "crews": 1, "generators": 1}]},
                 {"depots": [{"name": "A", "crews": 1, "generators": 1}], "mobilise_h": 99},
                 {"depots": [{"name": "A", "crews": 1, "generators": 1}], "fuel_h": 0}, []):
        with pytest.raises(serve.BadRequest):
            serve.validate_plan(body, names)


@pytest.fixture
def server(monkeypatch):
    calls = []

    def fake_start(kind, cmd, env, log_path, result=None, on_done=None, take_lock=False):
        calls.append((kind, cmd, env))
        return {"id": (result or {}).get("id", "20261201T000000-abcdef"), "kind": kind, "state": "running", "log": str(log_path)}

    monkeypatch.setattr(serve, "start_job", fake_start)
    monkeypatch.setattr(serve, "forecast_locked", lambda: False)   # a real forecast run may hold the lock
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), partial(serve.Handler, directory=str(serve.WEB)))
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    yield f"http://127.0.0.1:{httpd.server_address[1]}", calls
    httpd.shutdown()


def _call(url, body=None, headers=None, raw=None):
    data = raw if raw is not None else None if body is None else json.dumps(body).encode()
    req = urllib.request.Request(url, data=data, method="POST" if data is not None else "GET",
                                 headers={"Content-Type": "application/json", **(headers or {})})
    try:
        with urllib.request.urlopen(req) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def test_status_and_errors(server):
    url, _ = server
    st, j = _call(url + "/api/status")
    assert st == 200 and j["server"] == "mobile-signal-ops"
    assert _call(url + "/api/nothing")[0] == 404
    st, j = _call(url + "/api/plan", {"base": "../../", "depots": []})
    assert st == 400 and "error" in j


def test_plan_starts_pipeline_job(server, tmp_path, monkeypatch):
    url, calls = server
    monkeypatch.setattr(serve, "PLANS", tmp_path)
    names = serve.depot_names("data/")
    st, j = _call(url + "/api/plan", {"base": "data/", "depots": [{"name": names[0], "crews": 0, "generators": 0}], "mobilise_h": 1})
    assert st == 202, j
    kind, cmd, env = calls[-1]
    assert kind == "plan" and cmd[-1].endswith("run_pipeline.py")
    inv = json.loads((tmp_path / j["id"] / "inventory.json").read_text(encoding="utf-8"))
    assert inv["source"].startswith("operator input") and inv["depots"][0]["crews"] == 0
    assert env["CASSINI_INVENTORY"].endswith("inventory.json") and env["CASSINI_MOBILISE_H"] == "1"
    assert env["CASSINI_WEB_DATA"] == str(tmp_path / j["id"]) and env["CASSINI_SCENARIO"] == ""


def test_post_needs_json_from_same_origin(server):
    url, calls = server
    assert _call(url + "/api/refresh", {}, {"Content-Type": "text/plain"})[0] == 403
    assert _call(url + "/api/refresh", {}, {"Origin": "http://evil.example"})[0] == 403
    assert _call(url + "/api/refresh", {}, {"Host": "evil.example"})[0] == 403       # DNS rebinding
    assert not calls
    st, j = _call(url + "/api/refresh", {}, {"Origin": url})
    assert st == 202 and calls[-1][1][-1] == "--all"


def test_non_object_bodies_are_rejected(server):
    url, calls = server
    assert _call(url + "/api/plan", raw=b"[1, 2]")[0] == 400
    st, _ = _call(url + "/api/plan", {"base": "data/", "depots": [{"name": ["x"], "crews": 1, "generators": 1}]})
    assert st == 400 and not calls


def test_refused_plan_leaves_no_folder(tmp_path, monkeypatch):
    monkeypatch.setattr(serve, "PLANS", tmp_path)
    monkeypatch.setattr(serve, "busy", lambda: True)
    monkeypatch.setattr(serve, "forecast_locked", lambda: False)
    names = serve.depot_names("data/")
    with pytest.raises(serve.BadRequest, match="in progress"):
        serve.plan({"base": "data/", "depots": [{"name": names[0], "crews": 1, "generators": 1}]})
    assert not list(tmp_path.iterdir())


def test_failed_job_is_not_left_running(tmp_path, monkeypatch):
    monkeypatch.setattr(serve, "JOBS", {"j": {"state": "running"}})
    serve._run_job("j", ["definitely-not-a-program-xyz"], {}, tmp_path / "log.txt")
    assert serve.JOBS["j"]["state"] == "failed" and not serve.busy()
