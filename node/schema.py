"""Schema validation, atomic storage, and provenance helper for village resilience nodes (C08)."""
from __future__ import annotations

import json
import math
import os
import sqlite3
import tempfile
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import config

DEFAULT_NODES_PATH = config.PROCESSED / "nodes.json"
VALID_OSNMA = {"AUTHENTICATED", "UNAUTHENTICATED", "FAILED", "UNKNOWN"}
RNG_OFFSET = 800  # docs/CONTRACTS.md §0: WP08 -> offset 800
MAX_FUTURE_SKEW = timedelta(minutes=5)

_REQUIRED_FIELDS = ("node_id", "lon", "lat", "mains", "battery_pct", "ts_utc")


class ValidationError(ValueError):
    """Raised when a node telemetry message violates Contract C08."""


def parse_utc(ts_str: str) -> datetime:
    """Parse an ISO-8601 timestamp into a timezone-aware UTC datetime."""
    if not isinstance(ts_str, str) or not ts_str.strip():
        raise ValidationError("ts_utc must be a non-empty ISO-8601 string")
    raw = ts_str.strip()
    if "T" not in raw and " " not in raw:
        raise ValidationError(f"ts_utc must include date and time: {ts_str!r}")
    normalized = raw[:-1] + "+00:00" if raw.endswith(("Z", "z")) else raw
    try:
        dt = datetime.fromisoformat(normalized)
    except ValueError as exc:
        raise ValidationError(f"invalid ts_utc ISO-8601 timestamp: {ts_str!r}") from exc
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _format_utc(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _check_finite_number(value: Any, field: str, lo: float, hi: float) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValidationError(f"{field} must be a number, got {type(value).__name__}")
    num = float(value)
    if not math.isfinite(num) or num < lo or num > hi:
        raise ValidationError(f"{field} must be between {lo} and {hi}, got {value!r}")
    return num


def validate_message(payload: dict[str, Any]) -> dict[str, Any]:
    """Validate and normalize a C08 node telemetry message."""
    if not isinstance(payload, dict):
        raise ValidationError("payload must be a JSON object")

    missing = [k for k in _REQUIRED_FIELDS if k not in payload]
    if missing:
        raise ValidationError(f"missing required field(s): {', '.join(missing)}")

    node_id = payload["node_id"]
    if not isinstance(node_id, str) or not node_id.strip():
        raise ValidationError("node_id must be a non-empty string")
    node_id = node_id.strip()
    if len(node_id) > 64:
        raise ValidationError("node_id must be at most 64 characters")

    lon = round(_check_finite_number(payload["lon"], "lon", -180.0, 180.0), 6)
    lat = round(_check_finite_number(payload["lat"], "lat", -90.0, 90.0), 6)

    mains = payload["mains"]
    if not isinstance(mains, bool):
        raise ValidationError("mains must be a boolean")

    battery_pct = round(_check_finite_number(payload["battery_pct"], "battery_pct", 0.0, 100.0), 1)
    ts_dt = parse_utc(payload["ts_utc"])
    if ts_dt > datetime.now(timezone.utc):
        raise ValidationError("ts_utc is in the future")

    record: dict[str, Any] = {
        "node_id": node_id,
        "lon": lon,
        "lat": lat,
        "mains": mains,
        "battery_pct": battery_pct,
        "ts_utc": _format_utc(ts_dt),
    }

    if payload.get("osnma") is not None:
        osnma = payload["osnma"]
        if not isinstance(osnma, str) or not osnma.strip():
            raise ValidationError("osnma must be a non-empty string when provided")
        osnma_norm = osnma.strip().upper()
        if osnma_norm not in VALID_OSNMA:
            raise ValidationError(f"osnma must be one of {sorted(VALID_OSNMA)}, got {osnma!r}")
        record["osnma"] = osnma_norm

    sim_val = payload.get("simulated")
    if sim_val is None:
        record["simulated"] = False
    elif isinstance(sim_val, bool):
        record["simulated"] = sim_val
    else:
        raise ValidationError("simulated must be a boolean when provided")

    for opt_str in ("village_id", "village_name", "source"):
        val = payload.get(opt_str)
        if val is not None:
            if not isinstance(val, str) or not val.strip():
                raise ValidationError(f"{opt_str} must be a non-empty string when provided")
            record[opt_str] = val.strip()

    if payload.get("voltage_v") is not None:
        record["voltage_v"] = round(_check_finite_number(payload["voltage_v"], "voltage_v", 0.0, 60.0), 2)

    record["received_utc"] = _format_utc(datetime.now(timezone.utc))
    return record


class NodeStore:
    """Thread-safe store keeping the latest message per node_id on disk."""

    def __init__(self, path: Path | str | None = None):
        self.path = Path(path) if path is not None else DEFAULT_NODES_PATH
        self._lock = threading.Lock()
        self._nodes: dict[str, dict[str, Any]] = {}
        self.history_path = self.path.with_suffix(".history.sqlite3")
        self._load_existing()

    def _load_existing(self) -> None:
        if not self.path.exists():
            return
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return
        if not isinstance(data, list):
            return
        for item in data:
            if isinstance(item, dict) and isinstance(item.get("node_id"), str) and "ts_utc" in item:
                try:
                    if parse_utc(item["ts_utc"]) > datetime.now(timezone.utc) + MAX_FUTURE_SKEW:
                        continue
                except ValidationError:
                    continue
                self._nodes[item["node_id"]] = dict(item)

    def _write_unlocked(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = sorted(self._nodes.values(), key=lambda r: r["node_id"])
        text = json.dumps(payload, ensure_ascii=False, indent=1) + "\n"
        fd, tmp_name = tempfile.mkstemp(prefix=".nodes_", suffix=".tmp", dir=str(self.path.parent))
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                fh.write(text)
            os.replace(tmp_name, self.path)
        finally:
            if os.path.exists(tmp_name):
                os.unlink(tmp_name)

    def upsert(self, payload: dict[str, Any]) -> tuple[dict[str, Any], bool]:
        """Validate and store payload if newer or equal in timestamp; returns (record, updated)."""
        record = validate_message(payload)
        new_dt = parse_utc(record["ts_utc"])
        node_id = record["node_id"]
        with self._lock:
            self.history_path.parent.mkdir(parents=True, exist_ok=True)
            with sqlite3.connect(self.history_path) as db:
                db.execute("CREATE TABLE IF NOT EXISTS readings (id INTEGER PRIMARY KEY, node_id TEXT NOT NULL, ts_utc TEXT NOT NULL, payload TEXT NOT NULL)")
                db.execute("CREATE INDEX IF NOT EXISTS readings_node ON readings(node_id, id)")
                db.execute("INSERT INTO readings(node_id, ts_utc, payload) VALUES (?, ?, ?)",
                           (node_id, record["ts_utc"], json.dumps(record, ensure_ascii=False)))
                db.execute("DELETE FROM readings WHERE node_id = ? AND id NOT IN (SELECT id FROM readings WHERE node_id = ? ORDER BY id DESC LIMIT 1000)", (node_id, node_id))
            existing = self._nodes.get(node_id)
            if existing is not None:
                old_dt = parse_utc(existing["ts_utc"])
                if new_dt < old_dt:
                    return dict(existing), False
            self._nodes[node_id] = record
            self._write_unlocked()
            return dict(record), True

    def list_nodes(self) -> list[dict[str, Any]]:
        """Return the latest message per node sorted by node_id."""
        with self._lock:
            return [dict(r) for r in sorted(self._nodes.values(), key=lambda r: r["node_id"])]

    def history(self, node_id: str) -> list[dict[str, Any]]:
        """Return up to 1,000 accepted readings in arrival order, including late arrivals."""
        with self._lock:
            if not self.history_path.exists():
                return []
            with sqlite3.connect(self.history_path) as db:
                return [json.loads(row[0]) for row in db.execute(
                    "SELECT payload FROM readings WHERE node_id = ? ORDER BY id", (node_id,))]

    def clear(self) -> None:
        """Clear all nodes from memory and write an empty JSON list."""
        with self._lock:
            self._nodes.clear()
            self._write_unlocked()


def load_nodes(path: Path | str | None = None) -> list[dict[str, Any]] | None:
    """Load latest resilience node messages for pipeline integration; returns None if absent/empty."""
    target = Path(path) if path is not None else DEFAULT_NODES_PATH
    if not target.exists():
        return None
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    if not isinstance(data, list) or not data:
        return None

    records = [item for item in data if isinstance(item, dict)]
    if not records:
        return None

    if all(item.get("simulated") is True and item.get("source") != "unverified telemetry" for item in records):
        status = "SIMULATED"
        source = "node.sim synthetic village resilience nodes"
    elif not all(item.get("simulated") is False and item.get("verified_real") is True for item in records):
        status = "PARTIAL"
        source = "unverified or mixed village resilience node telemetry"
    else:
        status = "REAL"
        source = "live village resilience node telemetry"

    try:
        from blackout import sources as src
        src.note("resilience_nodes", status, source, f"{len(data)} node(s)")
    except ImportError:
        pass
    # Existing web consumers treat simulated=false as verified; fail closed until
    # they support a distinct unverified state. Never promote a sender's claim.
    return [({**item, "simulated": True, "source": "unverified telemetry"}
             if item.get("simulated") is not True and item.get("verified_real") is not True else item)
            for item in records]
