"""Validate web/data/* files against docs/CONTRACTS.md C09."""
import json
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent.parent / "web" / "data"


def test_meta_json():
    meta = json.loads((DATA_DIR / "meta.json").read_text(encoding="utf-8"))
    for key in ("area", "storm", "bbox", "hours", "simulations", "villages", "masts",
                "expected_people_without_112", "provenance"):
        assert key in meta, f"meta.json missing {key}"
    assert len(meta["bbox"]) == 4
    assert len(meta["hours"]) == len(meta["expected_people_without_112"])
    assert isinstance(meta["provenance"], dict) and len(meta["provenance"]) > 0
    for k, v in meta["provenance"].items():
        assert v["status"] in {"REAL", "PARTIAL", "INFERRED", "SIMULATED"}, f"bad status for {k}"


def test_geojson_files():
    required = {
        "villages.geojson": ("village_id", "name", "population", "p_series", "p_silent_24h"),
        "masts.geojson": ("mast_id", "operator", "battery_h", "p_down_series"),
        "lines.geojson": ("p_fail",),
        "routes.geojson": ("crew", "mast_id", "arrive_h", "deadline_h", "on_time"),
        "depots.geojson": ("name",),
    }
    for fname, props in required.items():
        fc = json.loads((DATA_DIR / fname).read_text(encoding="utf-8"))
        assert fc["type"] == "FeatureCollection", fname
        assert len(fc["features"]) > 0, f"{fname} has no features"
        p0 = fc["features"][0]["properties"]
        for prop in props:
            assert prop in p0, f"{fname} missing property {prop}"


def test_alerts_json():
    alerts = json.loads((DATA_DIR / "alerts.json").read_text(encoding="utf-8"))
    assert isinstance(alerts, list) and len(alerts) > 0
    for key in ("severity", "onset_utc", "area", "instruction_lt", "instruction_en"):
        assert key in alerts[0], f"alerts.json[0] missing {key}"
