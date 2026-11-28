"""Unit and integration tests for WP08 village resilience node package."""
from __future__ import annotations

import json
import threading
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from node.device import build_device_message, from_teltonika_payload
from node.schema import NodeStore, ValidationError, load_nodes, validate_message
from node.server import create_server
from node.sim import main as sim_main, select_top_villages, simulate_storm


def _valid_payload(**overrides):
    base = {
        "node_id": "N001",
        "lon": 24.18306,
        "lat": 54.16133,
        "mains": True,
        "battery_pct": 100.0,
        "ts_utc": "2026-08-22T12:00:00Z",
    }
    base.update(overrides)
    return base


def _http_json(url: str, method: str = "GET", payload=None, token="test-secret"):
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    headers = {"Content-Type": "application/json"} if payload is not None else {}
    if token is not None:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read().decode("utf-8"))


@pytest.fixture()
def live_server(tmp_path: Path, monkeypatch):
    out = tmp_path / "nodes.json"
    monkeypatch.setenv("NODE_TOKEN", "test-secret")
    monkeypatch.setenv("NODE_ALLOW_SHARED_TOKEN", "1")
    srv = create_server(host="127.0.0.1", port=0, out_path=out)
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    host, port = srv.server_address
    try:
        yield f"http://{host}:{port}", out
    finally:
        srv.shutdown()
        srv.server_close()
        thread.join(timeout=2)


# --------------------------------------------------------------------------- schema validation
def test_validate_message_minimal_and_full():
    minimal = validate_message(_valid_payload())
    assert minimal["node_id"] == "N001"
    assert minimal["mains"] is True
    assert minimal["battery_pct"] == 100.0
    assert minimal["simulated"] is False
    assert minimal["ts_utc"] == "2026-08-22T12:00:00Z"

    full = validate_message(
        _valid_payload(
            osnma="authenticated",
            simulated=True,
            village_id="V001",
            village_name="Merkinė",
            voltage_v=12.84,
            ts_utc="2026-08-22T13:00:00+00:00",
        )
    )
    assert full["osnma"] == "AUTHENTICATED"
    assert full["simulated"] is True
    assert full["village_id"] == "V001"
    assert full["voltage_v"] == 12.84
    assert full["ts_utc"] == "2026-08-22T13:00:00Z"


@pytest.mark.parametrize("missing_key", ["node_id", "lon", "lat", "mains", "battery_pct", "ts_utc"])
def test_validate_message_missing_required(missing_key):
    payload = _valid_payload()
    del payload[missing_key]
    with pytest.raises(ValidationError, match="missing required"):
        validate_message(payload)


@pytest.mark.parametrize(
    "bad_overrides",
    [
        {"node_id": "   "},
        {"lon": 181.0},
        {"lat": -91.0},
        {"battery_pct": -0.1},
        {"battery_pct": 100.1},
        {"battery_pct": True},
        {"lon": False},
        {"mains": "true"},
        {"ts_utc": "not-a-timestamp"},
        {"ts_utc": "2026-08-22"},
        {"osnma": "SPOOFED"},
        {"simulated": "yes"},
    ],
)
def test_validate_message_invalid_values(bad_overrides):
    with pytest.raises(ValidationError):
        validate_message(_valid_payload(**bad_overrides))


# --------------------------------------------------------------------------- NodeStore latest-per-node
def test_nodestore_keeps_latest_per_node_and_persists(tmp_path: Path):
    path = tmp_path / "nodes.json"
    store = NodeStore(path)

    _, updated = store.upsert(_valid_payload(node_id="N002", ts_utc="2026-08-22T12:00:00Z", battery_pct=100))
    assert updated is True

    _, updated = store.upsert(_valid_payload(node_id="N002", ts_utc="2026-08-22T14:00:00Z", mains=False, battery_pct=72.5))
    assert updated is True

    # Out-of-order older packet must not overwrite newer state
    cur, updated = store.upsert(_valid_payload(node_id="N002", ts_utc="2026-08-22T13:00:00Z", mains=False, battery_pct=88.0))
    assert updated is False
    assert cur["ts_utc"] == "2026-08-22T14:00:00Z"
    assert cur["battery_pct"] == 72.5

    store.upsert(_valid_payload(node_id="N001", ts_utc="2026-08-22T12:30:00Z", battery_pct=95.0))

    reloaded = NodeStore(path)
    nodes = reloaded.list_nodes()
    assert [n["node_id"] for n in nodes] == ["N001", "N002"]
    assert nodes[1]["battery_pct"] == 72.5


# --------------------------------------------------------------------------- HTTP server integration
def test_server_endpoints(live_server):
    base_url, out_path = live_server

    code, health = _http_json(f"{base_url}/health")
    assert code == 200
    assert health == {"ok": True, "nodes": 0}

    code, res = _http_json(f"{base_url}/node", method="POST", payload=_valid_payload(osnma="AUTHENTICATED"))
    assert code == 200
    assert res["ok"] is True
    assert res["updated"] is True
    assert res["node"]["osnma"] == "AUTHENTICATED"
    assert res["node"]["simulated"] is True
    assert res["node"]["source"] == "unverified telemetry"

    code, nodes = _http_json(f"{base_url}/nodes")
    assert code == 200
    assert len(nodes) == 1
    assert json.loads(out_path.read_text(encoding="utf-8"))[0]["node_id"] == "N001"

    code, bad = _http_json(f"{base_url}/node", method="POST", payload={"node_id": "N001", "mains": "nope"})
    assert code == 400
    assert bad["ok"] is False

    code, missing = _http_json(f"{base_url}/unknown")
    assert code == 404
    assert missing["ok"] is False


def test_server_teltonika_endpoint(live_server):
    base_url, _ = live_server
    rutos_payload = {
        "serial": "RUT956-VARENA-01",
        "gps_lon": 24.18306,
        "gps_lat": 54.16133,
        "din1": 0,
        "ain1": 12.2,
        "timestamp": "2026-08-22T15:00:00Z",
    }
    code, res = _http_json(f"{base_url}/node/teltonika", method="POST", payload=rutos_payload)
    assert code == 200
    node = res["node"]
    assert node["node_id"] == "RUT956-VARENA-01"
    assert node["mains"] is False
    assert node["battery_pct"] == 50.0
    assert node["voltage_v"] == 12.2
    assert node["simulated"] is True
    assert node["source"] == "unverified telemetry"


def test_server_rejects_unauthorized_future_and_restricts_cors(live_server):
    base_url, _ = live_server
    assert _http_json(f"{base_url}/node", "POST", _valid_payload(), token=None)[0] == 401
    assert _http_json(f"{base_url}/node", "POST", _valid_payload(), token="wrong")[0] == 401
    future = (datetime.now(timezone.utc) + timedelta(minutes=6)).isoformat()
    code, response = _http_json(f"{base_url}/node", "POST", _valid_payload(ts_utc=future))
    assert code == 400 and response["error"] == "invalid telemetry"
    assert _http_json(f"{base_url}/node", "POST", _valid_payload(simulated=False))[0] == 400
    for origin, allowed in [("http://127.0.0.1:8000", True), ("https://evil.example", False)]:
        req = urllib.request.Request(f"{base_url}/nodes", headers={"Origin": origin})
        with urllib.request.urlopen(req, timeout=5) as response:
            assert response.headers.get("Access-Control-Allow-Origin") == (origin if allowed else None)


def test_server_refuses_to_start_without_token(tmp_path, monkeypatch):
    monkeypatch.delenv("NODE_TOKEN", raising=False)
    monkeypatch.delenv("NODE_KEYS_JSON", raising=False)
    monkeypatch.delenv("NODE_ALLOW_SHARED_TOKEN", raising=False)
    with pytest.raises(ValueError, match="NODE_KEYS_JSON"):
        create_server(host="127.0.0.1", port=0, out_path=tmp_path / "nodes.json")
    monkeypatch.setenv("NODE_TOKEN", "shared-only")
    with pytest.raises(ValueError, match="NODE_KEYS_JSON"):
        create_server(host="127.0.0.1", port=0, out_path=tmp_path / "nodes.json")


def test_per_node_credentials_and_history(tmp_path, monkeypatch):
    monkeypatch.setenv("NODE_KEYS_JSON", json.dumps({"N001": "key-one", "N002": "key-two"}))
    srv = create_server(port=0, out_path=tmp_path / "nodes.json")
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    try:
        assert _http_json(base + "/node", "POST", _valid_payload(), token="key-two")[0] == 401
        assert _http_json(base + "/node", "POST", _valid_payload(), token="key-one")[0] == 200
        assert _http_json(base + "/node", "POST", _valid_payload(battery_pct=80), token="key-one")[0] == 200
        status, history = _http_json(base + "/history?node_id=N001")
        assert status == 200 and [entry["battery_pct"] for entry in history] == [100, 80]
        assert len(NodeStore(tmp_path / "nodes.json").history("N001")) == 2
    finally:
        srv.shutdown()
        srv.server_close()
        thread.join(timeout=2)


def test_node_rate_limit_and_body_limit(live_server):
    base, _ = live_server
    for _ in range(120):
        assert _http_json(base + "/node", "POST", _valid_payload())[0] == 200
    assert _http_json(base + "/node", "POST", _valid_payload())[0] == 429
    assert _http_json(base + "/node", "POST", _valid_payload(node_id="other"))[0] == 200
    assert _http_json(base + "/node", "POST", _valid_payload(node_id="third", source="x" * 66000))[0] == 400


def test_future_record_does_not_lock_node(tmp_path):
    path = tmp_path / "nodes.json"
    future = (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()
    path.write_text(json.dumps([_valid_payload(ts_utc=future)]), encoding="utf-8")
    store = NodeStore(path)
    assert store.upsert(_valid_payload())[1]


def test_unverified_local_records_are_not_exported_as_real(tmp_path):
    path = tmp_path / "nodes.json"
    path.write_text(json.dumps([_valid_payload(simulated=False)]), encoding="utf-8")
    loaded = load_nodes(path)
    assert loaded[0]["simulated"] is True
    assert loaded[0]["source"] == "unverified telemetry"


# --------------------------------------------------------------------------- simulator
def test_simulator_top_villages_and_storm_curve(live_server):
    base_url, out_path = live_server

    villages = select_top_villages(5)
    assert len(villages) == 5
    # ranked by priority, then population (the names depend on the committed forecast in web/data)
    keys = [(-v["priority"], -v["population"], v["village_id"]) for v in villages]
    assert keys == sorted(keys)
    assert all(v["village_id"].startswith("V") and v["name"] for v in villages)

    batches = simulate_storm(villages, hours=6.0, step_h=1.0, mains_off_h=1.0, battery_h=6.0)
    assert len(batches) == 7  # T+0..T+6
    assert all(m["mains"] is True and m["battery_pct"] == 100.0 for m in batches[0])
    assert all(m["mains"] is False for m in batches[1])
    for batch in batches:
        for msg in batch:
            assert msg["simulated"] is True
            assert 0.0 <= msg["battery_pct"] <= 100.0

    for node_idx in range(len(villages)):
        series = [b[node_idx]["battery_pct"] for b in batches]
        assert series == sorted(series, reverse=True)

    rc = sim_main(["--nodes", "5", "--hours", "5", "--url", f"{base_url}/node"])
    assert rc == 0
    saved = json.loads(out_path.read_text(encoding="utf-8"))
    assert len(saved) == 5
    assert all(item["simulated"] is True for item in saved)
    assert all(item["mains"] is False for item in saved)


def test_simulator_missing_geojson_fallback(tmp_path: Path):
    villages = select_top_villages(3, geojson_path=tmp_path / "missing.geojson")
    assert len(villages) == 3
    assert all(23.95 <= v["lon"] <= 25.20 and 53.90 <= v["lat"] <= 54.50 for v in villages)


# --------------------------------------------------------------------------- device & provenance loader
def test_device_helpers_and_load_nodes(tmp_path: Path):
    msg = build_device_message("DEV-1", 24.5, 54.2, mains=False, battery_pct=82.4)
    assert msg["simulated"] is False
    assert msg["battery_pct"] == 82.4

    tel = from_teltonika_payload(
        {"device_name": "RUT241-01", "lon": 24.4, "lat": 54.05, "din1": "0", "voltage_v": 13.4}
    )
    assert tel["mains"] is False
    assert tel["battery_pct"] == 100.0
    assert tel["simulated"] is False

    missing = tmp_path / "absent_nodes.json"
    assert load_nodes(missing) is None

    store = NodeStore(tmp_path / "nodes.json")
    store.upsert(_valid_payload(simulated=True))
    loaded = load_nodes(tmp_path / "nodes.json")
    assert loaded is not None and len(loaded) == 1
