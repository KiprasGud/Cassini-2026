"""Real device telemetry client and Teltonika RutOS payload adapter (WP08 M2).

    python -m node.device --node-id NODE-LIVE-01 --lon 24.18306 --lat 54.16133 --once
"""
from __future__ import annotations

import argparse
import ctypes
import re
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from node.schema import DEFAULT_NODES_PATH, NodeStore, ValidationError
from node.sim import post_message


class _WinSystemPowerStatus(ctypes.Structure):
    _fields_ = [
        ("ACLineStatus", ctypes.c_ubyte),
        ("BatteryFlag", ctypes.c_ubyte),
        ("BatteryLifePercent", ctypes.c_ubyte),
        ("SystemStatusFlag", ctypes.c_ubyte),
        ("BatteryLifeTime", ctypes.c_ulong),
        ("BatteryFullLifeTime", ctypes.c_ulong),
    ]


def _read_windows_power() -> tuple[bool, float]:
    status = _WinSystemPowerStatus()
    ok = ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(status))
    if not ok:
        raise RuntimeError("Windows GetSystemPowerStatus failed")
    if status.ACLineStatus == 255:
        raise RuntimeError("AC line status unknown on this Windows host")
    mains = status.ACLineStatus == 1
    battery_pct = 100.0 if status.BatteryLifePercent == 255 else float(min(100, max(0, status.BatteryLifePercent)))
    return mains, round(battery_pct, 1)


def _read_linux_power() -> tuple[bool, float]:
    base = Path("/sys/class/power_supply")
    if not base.exists():
        raise RuntimeError("/sys/class/power_supply not available")
    mains: bool | None = None
    battery_pct: float | None = None
    for entry in sorted(base.iterdir()):
        type_file = entry / "type"
        if not type_file.exists():
            continue
        kind = type_file.read_text(encoding="utf-8", errors="ignore").strip().lower()
        if kind == "mains" and (entry / "online").exists():
            val = (entry / "online").read_text(encoding="utf-8", errors="ignore").strip()
            mains = (val == "1") or bool(mains)
        elif kind == "battery" and (entry / "capacity").exists() and battery_pct is None:
            raw_cap = (entry / "capacity").read_text(encoding="utf-8", errors="ignore").strip()
            battery_pct = float(min(100.0, max(0.0, float(raw_cap))))
    if mains is None:
        raise RuntimeError("no Mains power_supply device found in /sys/class/power_supply")
    return mains, round(100.0 if battery_pct is None else battery_pct, 1)


def _read_macos_power() -> tuple[bool, float]:
    proc = subprocess.run(["pmset", "-g", "batt"], capture_output=True, text=True, check=True)
    out = proc.stdout
    mains = "AC Power" in out
    match = re.search(r"(\d+)%", out)
    if not match and "AC Power" not in out and "Battery Power" not in out:
        raise RuntimeError(f"unexpected pmset output: {out!r}")
    battery_pct = float(match.group(1)) if match else 100.0
    return mains, round(min(100.0, max(0.0, battery_pct)), 1)


def read_local_power() -> tuple[bool, float]:
    """Read local host (AC mains connected, battery_pct) using OS power APIs."""
    if sys.platform.startswith("win"):
        return _read_windows_power()
    if sys.platform.startswith("linux"):
        return _read_linux_power()
    if sys.platform == "darwin":
        return _read_macos_power()
    raise RuntimeError(f"unsupported platform for local power reading: {sys.platform}")


def build_device_message(
    node_id: str,
    lon: float,
    lat: float,
    mains: bool,
    battery_pct: float,
    osnma: str | None = None,
    source: str = "local_battery",
    village_id: str | None = None,
    village_name: str | None = None,
    ts_utc: str | None = None,
) -> dict[str, Any]:
    """Build a non-simulated C08 telemetry payload from a real device."""
    msg: dict[str, Any] = {
        "node_id": node_id,
        "lon": float(lon),
        "lat": float(lat),
        "mains": bool(mains),
        "battery_pct": round(float(battery_pct), 1),
        "ts_utc": ts_utc or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "simulated": False,
        "source": source,
    }
    if osnma is not None:
        msg["osnma"] = osnma
    if village_id is not None:
        msg["village_id"] = village_id
    if village_name is not None:
        msg["village_name"] = village_name
    return msg


def _pick(raw: dict[str, Any], keys: tuple[str, ...]) -> Any:
    for k in keys:
        if k in raw and raw[k] is not None:
            return raw[k]
    return None


def _coerce_mains(raw: dict[str, Any]) -> bool:
    if "mains" in raw and raw["mains"] is not None:
        val = raw["mains"]
        if isinstance(val, bool):
            return val
        if isinstance(val, (int, float)) and val in (0, 1):
            return bool(val)
        if isinstance(val, str) and val.strip().lower() in ("1", "true", "high", "on"):
            return True
        if isinstance(val, str) and val.strip().lower() in ("0", "false", "low", "off"):
            return False
        raise ValidationError(f"invalid mains value in Teltonika payload: {val!r}")

    din = _pick(raw, ("din1", "digital_input", "di1"))
    if din is None:
        raise ValidationError("Teltonika payload requires 'mains' or digital input ('din1'/'digital_input')")
    if isinstance(din, bool):
        return din
    if isinstance(din, (int, float)) and din in (0, 1):
        return bool(din)
    if isinstance(din, str) and din.strip().lower() in ("1", "true", "high"):
        return True
    if isinstance(din, str) and din.strip().lower() in ("0", "false", "low"):
        return False
    raise ValidationError(f"invalid digital input value: {din!r}")


def _voltage_to_lifepo4_pct(voltage_v: float) -> float:
    # Linear 12 V (4S LiFePO4) voltage estimate: 11.0 V = 0%, 13.4 V = 100%
    pct = (voltage_v - 11.0) / (13.4 - 11.0) * 100.0
    return round(min(100.0, max(0.0, pct)), 1)


def from_teltonika_payload(raw: dict[str, Any]) -> dict[str, Any]:
    """Map a Teltonika RutOS Data to Server / Event Juggler JSON payload into C08 format."""
    if not isinstance(raw, dict):
        raise ValidationError("Teltonika payload must be a JSON object")

    node_id = _pick(raw, ("node_id", "serial", "device_name"))
    if not isinstance(node_id, str) or not node_id.strip():
        raise ValidationError("Teltonika payload requires 'node_id', 'serial', or 'device_name'")

    lon = _pick(raw, ("lon", "gps_lon", "longitude"))
    lat = _pick(raw, ("lat", "gps_lat", "latitude"))
    if lon is None or lat is None:
        raise ValidationError("Teltonika payload requires coordinates ('lon'/'gps_lon', 'lat'/'gps_lat')")

    mains = _coerce_mains(raw)

    voltage_v: float | None = None
    batt = _pick(raw, ("battery_pct",))
    if batt is None:
        raw_v = _pick(raw, ("voltage_v", "ain1", "analog_input"))
        if raw_v is None:
            raise ValidationError("Teltonika payload requires 'battery_pct' or 'voltage_v'/'ain1'")
        try:
            voltage_v = float(raw_v)
        except (TypeError, ValueError) as exc:
            raise ValidationError(f"invalid voltage_v/ain1 value: {raw_v!r}") from exc
        batt = _voltage_to_lifepo4_pct(voltage_v)

    ts_raw = _pick(raw, ("ts_utc", "timestamp", "local_time"))
    if isinstance(ts_raw, (int, float)) and not isinstance(ts_raw, bool):
        ts_utc = datetime.fromtimestamp(float(ts_raw), tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    elif isinstance(ts_raw, str) and ts_raw.strip():
        ts_utc = ts_raw.strip()
    else:
        ts_utc = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    msg = build_device_message(
        node_id=node_id.strip(),
        lon=float(lon),
        lat=float(lat),
        mains=mains,
        battery_pct=float(batt),
        osnma=_pick(raw, ("osnma",)),
        source="teltonika_rutos",
        village_id=_pick(raw, ("village_id",)),
        village_name=_pick(raw, ("village_name",)),
        ts_utc=ts_utc,
    )
    if voltage_v is not None:
        msg["voltage_v"] = round(voltage_v, 2)
    return msg


def main(argv: list[str] | None = None) -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description="Live village resilience node telemetry sender (laptop/Pi)")
    parser.add_argument("--node-id", required=True, help="Unique node ID (e.g. NODE-LIVE-01)")
    parser.add_argument("--lon", type=float, required=True, help="Longitude in WGS84")
    parser.add_argument("--lat", type=float, required=True, help="Latitude in WGS84")
    parser.add_argument("--village-id", default=None, help="Optional village_id (e.g. V001)")
    parser.add_argument("--village-name", default=None, help="Optional village name")
    parser.add_argument("--osnma", default=None, help="Optional OSNMA state")
    parser.add_argument("--url", default=None, help="Server POST URL (e.g. http://127.0.0.1:8080/node)")
    parser.add_argument(
        "--out",
        type=Path,
        default=DEFAULT_NODES_PATH,
        help=f"Output JSON path when --url is omitted (default: {DEFAULT_NODES_PATH})",
    )
    parser.add_argument("--interval", type=float, default=5.0, help="Polling interval in seconds (default: 5.0)")
    parser.add_argument("--once", action="store_true", help="Send a single reading and exit")
    args = parser.parse_args(argv)

    store = None if args.url else NodeStore(args.out)

    try:
        while True:
            mains, battery_pct = read_local_power()
            msg = build_device_message(
                node_id=args.node_id,
                lon=args.lon,
                lat=args.lat,
                mains=mains,
                battery_pct=battery_pct,
                osnma=args.osnma,
                village_id=args.village_id,
                village_name=args.village_name,
            )
            if args.url:
                post_message(args.url, msg)
            else:
                assert store is not None
                store.upsert(msg)
            state = "MAINS_ON" if mains else "ON_BATTERY"
            print(f"[{msg['ts_utc']}] {msg['node_id']}: {state}, battery={msg['battery_pct']}%, simulated=False")
            if args.once:
                break
            time.sleep(args.interval)
    except KeyboardInterrupt:
        print("\nStopped live device sender.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
