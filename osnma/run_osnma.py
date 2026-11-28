"""Run Galileo OSNMA authentication (OSNMAlib) on recorded data and summarise the result.

    python osnma/run_osnma.py --gnsslogger data/raw/gnss/gnss_log_XXXX.txt [--chipset broadcom|mediatek]
    python osnma/run_osnma.py --sample [--spoof-replay 2]
    python osnma/run_osnma.py --galmon --galmon-host 86.82.68.237 --galmon-port 10000

First run clones OSNMAlib (EUPL licence) into osnma/OSNMA/ and uses the official public key and
Merkle tree shipped in its custom_run/ folder (downloaded by its author from the GSC website).
Public key ID 2 is valid from 2025-12-10; use ID 1 only for older recordings.

Outputs (Contract C01):
  - data/processed/osnma_status.json (read by blackout/dispatch.py)
  - data/processed/osnma_track.geojson (optional per-epoch GeoJSON for web map)
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parents[1]
LIB = ROOT / "osnma" / "OSNMA"
OUT = ROOT / "data" / "processed" / "osnma_status.json"
TRACK_OUT = ROOT / "data" / "processed" / "osnma_track.geojson"

# Galileo System Time epoch (1999-08-22 00:00:00 UTC) and current GST-UTC leap-second offset (18 s)
_GST_EPOCH = datetime(1999, 8, 22, 0, 0, 0, tzinfo=timezone.utc)
_GST_LEAP_S = 18


def ensure_lib() -> None:
    if not LIB.exists():
        print("Cloning OSNMAlib ...")
        subprocess.run(
            ["git", "clone", "--depth", "1", "https://github.com/Algafix/OSNMA.git", str(LIB)],
            check=True,
        )
        print("Install its requirements once:  pip install -r osnma/OSNMA/requirements.txt")
    if str(LIB) not in sys.path:
        sys.path.insert(0, str(LIB))


def _gst_to_utc(wn: int, tow: int) -> datetime:
    return _GST_EPOCH + timedelta(weeks=int(wn), seconds=int(tow) - _GST_LEAP_S)


def _note_provenance(layer: str, status: str, source: str, detail: str = "") -> None:
    try:
        from blackout import sources as src
        src.note(layer, status, source, detail)
    except ImportError:
        pass


def run(input_kind: str, path: Path | None, chipset: str, pubkey: str,
        galmon_host: str = "86.82.68.237", galmon_port: int = 10000) -> Path:
    ensure_lib()
    from osnma.receiver.receiver import OSNMAReceiver

    keys = LIB / "custom_run"
    logs = ROOT / "osnma" / "logs"
    logs.mkdir(parents=True, exist_ok=True)
    cfg = {
        "scenario_path": str(path) if path is not None else f"{galmon_host}:{galmon_port}",
        "exec_path": str(keys),
        "logs_path": str(logs),
        "merkle_name": "OSNMA_MerkleTree.xml",
        "pubk_name": pubkey,
        "kroot_name": "",
        "TS": 30,
        "console_log_level": "warning",
        "do_mack_partial_extraction": True,
        "do_tesla_key_regen": True,
        "do_reed_solomon_recovery": True,
    }
    if input_kind == "gnsslogger":
        from osnma.input_formats.input_misc import AndroidGNSSLog
        module = AndroidGNSSLog(str(path), gnss_chipset=chipset)
    elif input_kind == "galmon":
        from osnma.input_formats.input_galmon import GALMON
        module = GALMON(host=galmon_host, port=galmon_port)
    else:
        from osnma.input_formats.input_sbf import SBF
        module = SBF(str(path))

    OSNMAReceiver(module, cfg).start()
    latest = max(logs.glob("logs_*"), key=lambda p: p.stat().st_mtime)
    return latest / "status_log.json"


def summarise(
    status_file: Path,
    input_name: str,
    out_path: Path = OUT,
    pubkey: str | None = None,
) -> dict[str, Any]:
    """Summarise OSNMAlib status_log.json into Contract C01 osnma_status.json."""
    data = json.loads(Path(status_file).read_text(encoding="utf-8"))
    first_abs: int | None = None
    ttfaf: int | None = None
    max_sats = 0
    last_state: str | None = None
    for entry in data:
        wn, tow = entry["metadata"]["GST_subframe"]
        abs_s = int(wn) * 604800 + int(tow)
        if first_abs is None:
            first_abs = abs_s
        last_state = entry["metadata"].get("OSNMAlib_status")
        adkd0 = (entry.get("authenticated_nav_data") or {}).get("ADKD0") or {}
        n = len(adkd0)
        max_sats = max(max_sats, n)
        if ttfaf is None and n >= 4:
            ttfaf = abs_s - first_abs

    resolved_status = Path(status_file).resolve()
    try:
        rel_log = str(resolved_status.relative_to(ROOT.resolve()))
    except ValueError:
        rel_log = resolved_status.name

    summary: dict[str, Any] = {
        "input": input_name,
        "subframes": len(data),
        "authenticated": max_sats >= 4,
        "max_authenticated_satellites": max_sats,
        "ttfaf_s": ttfaf,
        "osnmalib_final_state": last_state,
        "status_log": rel_log,
        "verified_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "simulated": False,
    }
    if pubkey:
        summary["pubkey"] = pubkey

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(summary, indent=1) + "\n", encoding="utf-8")
    _note_provenance(
        "osnma",
        "REAL" if summary["authenticated"] else "PARTIAL",
        f"OSNMAlib ({input_name})",
        f"subframes={summary['subframes']}, max_sats={max_sats}, ttfaf_s={ttfaf}",
    )
    return summary


def parse_gnsslogger_fixes(path: Path) -> list[dict[str, Any]]:
    """Extract Fix rows from an Android GnssLogger .txt recording."""
    fixes: list[dict[str, Any]] = []
    for raw_line in Path(path).read_text(encoding="utf-8", errors="ignore").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split(",")
        if parts[0] != "Fix" or len(parts) < 8:
            continue
        try:
            lat = float(parts[2])
            lon = float(parts[3])
            unix_ms = int(float(parts[7]))
        except (ValueError, IndexError):
            continue
        fixes.append(
            {
                "provider": parts[1],
                "lat": lat,
                "lon": lon,
                "unix_ms": unix_ms,
                "t_utc": datetime.fromtimestamp(unix_ms / 1000.0, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            }
        )
    return fixes


def build_track(
    status_file: Path,
    fixes: list[dict[str, Any]] | None = None,
    spoof_after_min: float | None = None,
    out_path: Path = TRACK_OUT,
) -> dict[str, Any]:
    """Build Contract C01 osnma_track.geojson (EPSG:4326 Point features).

    Uses real GnssLogger Fix positions when provided; otherwise builds a Varėna corridor demo track
    carrying real OSNMAlib subframe satellite counts and flags synthetic coordinates honestly.
    """
    data = json.loads(Path(status_file).read_text(encoding="utf-8"))
    subframes: list[tuple[datetime, int]] = []
    for entry in data:
        wn, tow = entry["metadata"]["GST_subframe"]
        adkd0 = (entry.get("authenticated_nav_data") or {}).get("ADKD0") or {}
        subframes.append((_gst_to_utc(wn, tow), len(adkd0)))

    features: list[dict[str, Any]] = []
    if fixes:
        t0 = datetime.fromisoformat(fixes[0]["t_utc"].replace("Z", "+00:00"))
        for fix in fixes:
            ft = datetime.fromisoformat(fix["t_utc"].replace("Z", "+00:00"))
            n_auth = 0
            if subframes:
                nearest = min(subframes, key=lambda sf: abs((sf[0] - ft).total_seconds()))
                n_auth = nearest[1]
            elapsed_min = (ft - t0).total_seconds() / 60.0
            spoofed = spoof_after_min is not None and elapsed_min >= spoof_after_min
            lon = fix["lon"] + (0.045 if spoofed else 0.0)
            lat = fix["lat"] - (0.025 if spoofed else 0.0)
            status = "FAILED" if spoofed else ("AUTHENTICATED" if n_auth >= 4 else "UNAUTHENTICATED")
            features.append(
                {
                    "type": "Feature",
                    "properties": {
                        "t_utc": fix["t_utc"],
                        "osnma": status,
                        "n_auth_sats": 0 if spoofed else n_auth,
                        "source": "GnssLogger + OSNMAlib" + (" (simulated spoof replay)" if spoofed else ""),
                        "simulated": bool(spoofed),
                    },
                    "geometry": {"type": "Point", "coordinates": [round(lon, 6), round(lat, 6)]},
                }
            )
    elif subframes:
        # Varėna fire depot -> Merkinė corridor to visualise OSNMAlib subframes on the district map
        start_lon, start_lat = 24.56737, 54.21218
        end_lon, end_lat = 24.18306, 54.16133
        t0 = subframes[0][0]
        total = max(len(subframes) - 1, 1)
        for idx, (dt, n_auth) in enumerate(subframes):
            frac = idx / total
            elapsed_min = (dt - t0).total_seconds() / 60.0
            spoofed = spoof_after_min is not None and elapsed_min >= spoof_after_min
            lon = start_lon + (end_lon - start_lon) * frac + (0.045 if spoofed else 0.0)
            lat = start_lat + (end_lat - start_lat) * frac - (0.025 if spoofed else 0.0)
            status = "FAILED" if spoofed else ("AUTHENTICATED" if n_auth >= 4 else "UNAUTHENTICATED")
            features.append(
                {
                    "type": "Feature",
                    "properties": {
                        "t_utc": dt.strftime("%Y-%m-%dT%H:%M:%SZ"),
                        "osnma": status,
                        "n_auth_sats": 0 if spoofed else n_auth,
                        "source": (
                            "OSNMAlib status + simulated Varėna spoof replay"
                            if spoofed
                            else "OSNMAlib SBF status on Varėna demo route"
                        ),
                        "simulated": True,
                    },
                    "geometry": {"type": "Point", "coordinates": [round(lon, 6), round(lat, 6)]},
                }
            )

    fc = {
        "type": "FeatureCollection",
        "name": "osnma_track",
        "features": features,
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(fc, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return fc


def run_galmon_live(host: str, port: int, pubkey: str, interval_s: int = 30) -> int:
    """Connect to a live Galmon TCP stream and periodically write osnma_status.json."""
    ensure_lib()
    from osnma.input_formats.input_galmon import GALMON
    from osnma.receiver.receiver import OSNMAReceiver

    keys = LIB / "custom_run"
    logs = ROOT / "osnma" / "logs"
    logs.mkdir(parents=True, exist_ok=True)
    cfg = {
        "scenario_path": f"{host}:{port}",
        "exec_path": str(keys),
        "logs_path": str(logs),
        "merkle_name": "OSNMA_MerkleTree.xml",
        "pubk_name": pubkey,
        "kroot_name": "",
        "TS": 30,
        "console_log_level": "warning",
        "do_mack_partial_extraction": True,
        "do_tesla_key_regen": True,
        "do_reed_solomon_recovery": True,
    }
    module = GALMON(host=host, port=port)
    receiver = OSNMAReceiver(module, cfg)
    stop_evt = threading.Event()

    def _poller() -> None:
        while not stop_evt.wait(interval_s):
            candidates = sorted(logs.glob("logs_*"), key=lambda p: p.stat().st_mtime)
            if candidates and (candidates[-1] / "status_log.json").exists():
                try:
                    summarise(candidates[-1] / "status_log.json", f"Galmon live ({host}:{port})", pubkey=pubkey)
                except (OSError, json.JSONDecodeError):
                    pass

    t = threading.Thread(target=_poller, daemon=True)
    t.start()
    try:
        receiver.start()
    except KeyboardInterrupt:
        print("\nStopped Galmon live run.")
    finally:
        stop_evt.set()
        t.join(timeout=2)
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Run Galileo OSNMA authentication via OSNMAlib")
    ap.add_argument("--gnsslogger", help="GnssLogger .txt file (Nav messages enabled)")
    ap.add_argument("--chipset", default="broadcom", choices=["broadcom", "mediatek"])
    ap.add_argument("--sample", action="store_true", help="run OSNMAlib's bundled SBF recording")
    ap.add_argument("--galmon", action="store_true", help="stream live Galileo pages from a Galmon feed")
    ap.add_argument("--galmon-host", default="86.82.68.237")
    ap.add_argument("--galmon-port", type=int, default=10000)
    ap.add_argument("--galmon-interval", type=int, default=30)
    ap.add_argument("--pubkey", default="OSNMA_PublicKey_2.xml")
    ap.add_argument(
        "--spoof-replay",
        type=float,
        default=None,
        help="Optional demo: offset track & mark FAILED after N minutes (flagged simulated=true)",
    )
    a = ap.parse_args(argv)

    if a.galmon:
        return run_galmon_live(a.galmon_host, a.galmon_port, a.pubkey, a.galmon_interval)

    if a.gnsslogger:
        p = Path(a.gnsslogger).resolve()
        status_file = run("gnsslogger", p, a.chipset, a.pubkey)
        summary = summarise(status_file, p.name, pubkey=a.pubkey)
        fixes = parse_gnsslogger_fixes(p)
        track = build_track(status_file, fixes=fixes or None, spoof_after_min=a.spoof_replay)
    elif a.sample:
        ensure_lib()
        p = LIB / "custom_run" / "current_config.sbf"
        status_file = run("sbf", p, a.chipset, a.pubkey)
        summary = summarise(status_file, "OSNMAlib sample (Septentrio SBF)", pubkey=a.pubkey)
        track = build_track(status_file, fixes=None, spoof_after_min=a.spoof_replay)
    else:
        ap.error("give --gnsslogger FILE, --sample, or --galmon")

    print(json.dumps(summary, indent=1))
    print(f"-> {OUT}")
    print(f"-> {TRACK_OUT} ({len(track['features'])} track points)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
