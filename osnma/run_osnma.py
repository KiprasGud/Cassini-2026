"""Run Galileo OSNMA authentication (OSNMAlib) on recorded data and summarise the result.

    python osnma/run_osnma.py --sample [--spoof-replay 2]   # OSNMAlib's own Septentrio recording (real Galileo signal)
    python osnma/run_osnma.py --gnsslogger data/raw/gnss/gnss_log_XXXX.txt [--chipset broadcom|mediatek]
    python osnma/run_osnma.py --status-log osnma/logs/logs_.../status_log.json   # re-summarise only
    python osnma/run_osnma.py --galmon --galmon-host 86.82.68.237 --galmon-port 10000   # live feed

First run clones OSNMAlib (EUPL licence) into osnma/OSNMA/ (gitignored) and uses the official public key and
Merkle tree shipped in its custom_run/ folder (downloaded by its author from the GSC website).
Public key ID 2 is valid from 2025-12-10; use ID 1 only for older recordings.

Outputs (contract C01):
  - data/processed/osnma_status.json (read by blackout/dispatch.py for crew trust flags)
  - data/processed/osnma_track.geojson (optional per-epoch GeoJSON for the web map)
Besides the C01 keys the status records where the data came from (`source_kind`, `crew_device`, `label`), so a
consumer never presents OSNMAlib's bundled recording as a crew phone.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except AttributeError:  # pytest capture objects
    pass

ROOT = Path(__file__).resolve().parents[1]
LIB = ROOT / "osnma" / "OSNMA"
OUT = ROOT / "data" / "processed" / "osnma_status.json"
TRACK_OUT = ROOT / "data" / "processed" / "osnma_track.geojson"
LOGS = ROOT / "osnma" / "logs"
MIN_SATS_FOR_FIX = 4          # authenticated ADKD0 (ephemeris/clock) satellites needed for a position fix
OSNMALIB_COMMIT = "25aa61de15ea0ffc0bf1bc62ff8214d5898e89e2"
_LIB_REVISION = None
# Galileo System Time epoch (1999-08-22 00:00:00 UTC) and GST - UTC leap-second offset (GST is aligned to GPS)
GST_START = datetime(1999, 8, 22, tzinfo=timezone.utc)
GST_UTC_OFFSET_S = 18
SYNTHETIC_MARK = "# SYNTHETIC"

SOURCE_LABELS = {
    "osnmalib_sample_sbf": "OSNMAlib bundled Septentrio SBF recording (real Galileo signal, not a crew device)",
    "gnsslogger": "Android GnssLogger recording (crew phone)",
    "gnsslogger_synthetic": "Synthetic GnssLogger-format file re-encoded from OSNMAlib's SBF sample "
                            "(real nav bits, no phone)",
    "galmon_live": "Live Galmon network feed (real Galileo signal, not a crew device)",
    "status_log": "Re-summarised OSNMAlib status_log.json",
}


def ensure_lib() -> None:
    global _LIB_REVISION
    if not LIB.exists():
        print("Cloning OSNMAlib ...")
        subprocess.run(["git", "init", str(LIB)], check=True)
        subprocess.run(["git", "-C", str(LIB), "fetch", "--depth", "1", "https://github.com/Algafix/OSNMA.git", OSNMALIB_COMMIT], check=True)
        subprocess.run(["git", "-C", str(LIB), "checkout", "--detach", OSNMALIB_COMMIT], check=True)
    actual = subprocess.check_output(["git", "-C", str(LIB), "rev-parse", "HEAD"], text=True).strip()
    if actual != OSNMALIB_COMMIT:
        raise RuntimeError(f"OSNMAlib checkout is {actual}; expected {OSNMALIB_COMMIT}. Update it explicitly before running.")
    _LIB_REVISION = actual
    if str(LIB) not in sys.path:
        sys.path.insert(0, str(LIB))
    try:
        import bitstring, ecdsa, reedsolo  # noqa: F401  (OSNMAlib requirements)
    except ImportError as e:
        sys.exit(f"OSNMAlib requirements missing ({e}). Run: pip install -r requirements.txt")


def _gst_dt(wn: int, tow: int) -> datetime:
    return GST_START + timedelta(weeks=int(wn), seconds=int(tow) - GST_UTC_OFFSET_S)


def gst_to_utc(wn: int, tow: int) -> str:
    return _gst_dt(wn, tow).strftime("%Y-%m-%dT%H:%M:%SZ")


def is_synthetic_gnsslogger(path: Path) -> bool:
    with open(path, "r", errors="replace") as f:
        return f.readline().startswith(SYNTHETIC_MARK)


def _note_provenance(layer: str, status: str, source: str, detail: str = "") -> None:
    try:
        from blackout import sources as src
        src.note(layer, status, source, detail)
    except ImportError:
        pass


def _receiver_cfg(scenario: str, pubkey: str, logs: Path) -> dict[str, Any]:
    return {
        "scenario_path": scenario, "exec_path": str(LIB / "custom_run"), "logs_path": str(logs),
        "merkle_name": "OSNMA_MerkleTree.xml", "pubk_name": pubkey, "kroot_name": "",
        "TS": 30, "console_log_level": "warning",
        "do_mack_partial_extraction": True, "do_tesla_key_regen": True,
        "do_reed_solomon_recovery": True,
    }


def run(input_kind: str, path: Path | None, chipset: str = "broadcom", pubkey: str = "OSNMA_PublicKey_2.xml",
        logs: Path = LOGS, galmon_host: str = "86.82.68.237", galmon_port: int = 10000) -> Path:
    """Run OSNMAlib on one recording (or a Galmon feed); returns the path of the status_log.json it wrote."""
    ensure_lib()
    from osnma.receiver.receiver import OSNMAReceiver
    logs = Path(logs)
    logs.mkdir(parents=True, exist_ok=True)
    before = set(logs.glob("logs_*"))
    scenario = str(path) if path is not None else f"{galmon_host}:{galmon_port}"
    cfg = _receiver_cfg(scenario, pubkey, logs)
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
    new = set(logs.glob("logs_*")) - before
    latest = max(new or logs.glob("logs_*"), key=lambda p: p.stat().st_mtime)
    return latest / "status_log.json"


def _rel(p: Path) -> str:
    p = Path(p).resolve()
    try:
        return p.relative_to(ROOT.resolve()).as_posix()
    except ValueError:
        return p.as_posix()


def summarise(status_file: Path, input_name: str, source_kind: str = "status_log",
              out: Path | None = OUT, pubkey: str | None = None) -> dict[str, Any]:
    """Condense an OSNMAlib status_log.json into the C01 summary; writes it to `out` unless None."""
    data = json.loads(Path(status_file).read_text(encoding="utf-8"))
    first, last, ttfaf, max_sats, last_state, nmas = None, None, None, 0, None, None
    for entry in data:
        wn, tow = entry["metadata"]["GST_subframe"]
        t = int(wn) * 604800 + int(tow)
        if first is None:
            first = (wn, tow, t)
        last = (wn, tow)
        last_state = entry["metadata"].get("OSNMAlib_status")
        nmas = ((entry.get("OSNMA_status") or {}).get("nma_status") or {}).get("nmas", nmas)
        adkd0 = (entry.get("authenticated_nav_data") or {}).get("ADKD0") or {}
        n = len(adkd0)
        max_sats = max(max_sats, n)
        if ttfaf is None and n >= MIN_SATS_FOR_FIX:
            ttfaf = t - first[2]
    summary: dict[str, Any] = {
        # C01 keys (read by blackout/dispatch.py) -- keep stable
        "input": input_name,
        "subframes": len(data),
        "authenticated": max_sats >= MIN_SATS_FOR_FIX,
        "max_authenticated_satellites": max_sats,
        "ttfaf_s": ttfaf,
        "osnmalib_final_state": last_state,
        "status_log": _rel(status_file),
        # provenance (additive, optional for consumers)
        "source_kind": source_kind,
        "crew_device": source_kind == "gnsslogger",
        "label": SOURCE_LABELS.get(source_kind, source_kind),
        "simulated": False,   # OSNMAlib verdict on real navigation bits; see `label` for the recording
        "verified_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "recording_start_utc": gst_to_utc(*first[:2]) if first else None,
        "recording_end_utc": gst_to_utc(*last) if last else None,
        "nma_status": nmas,
        "pubkey": pubkey,
        "ttfaf_note": "from first logged subframe, warm start (public key pre-loaded, KROOT received "
                      "over the air)",
        "osnmalib": "https://github.com/Algafix/OSNMA (EUPL-1.2)",
        "osnmalib_commit": _LIB_REVISION if source_kind != "status_log" else None,
    }
    if out is not None:
        out = Path(out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(summary, indent=1) + "\n", encoding="utf-8")
        _note_provenance("osnma", "REAL" if summary["authenticated"] else "PARTIAL",
                         f"OSNMAlib ({summary['label']})",
                         f"subframes={summary['subframes']}, max_sats={max_sats}, ttfaf_s={ttfaf}")
    return summary


def load_status(path: Path = OUT) -> dict | None:
    """Read the summary if it exists (None when no OSNMA run has been made)."""
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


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
        fixes.append({
            "provider": parts[1], "lat": lat, "lon": lon, "unix_ms": unix_ms,
            "t_utc": datetime.fromtimestamp(unix_ms / 1000.0, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        })
    return fixes


def _status_label(spoofed: bool, n_auth: int) -> str:
    return "FAILED" if spoofed else ("AUTHENTICATED" if n_auth >= MIN_SATS_FOR_FIX else "UNAUTHENTICATED")


def build_track(status_file: Path, fixes: list[dict[str, Any]] | None = None,
                spoof_after_min: float | None = None, out_path: Path | None = TRACK_OUT) -> dict[str, Any]:
    """Build contract C01 osnma_track.geojson (EPSG:4326 Point features).

    Uses real GnssLogger Fix positions when provided; otherwise builds a Varėna corridor demo track
    carrying real OSNMAlib subframe satellite counts and flags the synthetic coordinates (`simulated: true`).
    Written to `out_path` unless None.
    """
    data = json.loads(Path(status_file).read_text(encoding="utf-8"))
    subframes: list[tuple[datetime, int]] = []
    for entry in data:
        wn, tow = entry["metadata"]["GST_subframe"]
        adkd0 = (entry.get("authenticated_nav_data") or {}).get("ADKD0") or {}
        subframes.append((_gst_dt(wn, tow), len(adkd0)))

    features: list[dict[str, Any]] = []
    if fixes:
        t0 = datetime.fromisoformat(fixes[0]["t_utc"].replace("Z", "+00:00"))
        for fix in fixes:
            ft = datetime.fromisoformat(fix["t_utc"].replace("Z", "+00:00"))
            n_auth = 0
            if subframes:
                n_auth = min(subframes, key=lambda sf: abs((sf[0] - ft).total_seconds()))[1]
            elapsed_min = (ft - t0).total_seconds() / 60.0
            spoofed = spoof_after_min is not None and elapsed_min >= spoof_after_min
            lon = fix["lon"] + (0.045 if spoofed else 0.0)
            lat = fix["lat"] - (0.025 if spoofed else 0.0)
            features.append({
                "type": "Feature",
                "properties": {
                    "t_utc": fix["t_utc"],
                    "osnma": _status_label(spoofed, n_auth),
                    "n_auth_sats": 0 if spoofed else n_auth,
                    "source": "GnssLogger + OSNMAlib" + (" (simulated spoof replay)" if spoofed else ""),
                    "simulated": bool(spoofed),
                },
                "geometry": {"type": "Point", "coordinates": [round(lon, 6), round(lat, 6)]},
            })
    elif subframes:
        # Varėna fire depot -> Merkinė corridor to visualise OSNMAlib subframes on the district map
        start_lon, start_lat = 24.56737, 54.21218
        end_lon, end_lat = 24.18306, 54.16133
        t0 = subframes[0][0]
        total = max(len(subframes) - 1, 1)
        for idx, (t, n_auth) in enumerate(subframes):
            frac = idx / total
            elapsed_min = (t - t0).total_seconds() / 60.0
            spoofed = spoof_after_min is not None and elapsed_min >= spoof_after_min
            lon = start_lon + (end_lon - start_lon) * frac + (0.045 if spoofed else 0.0)
            lat = start_lat + (end_lat - start_lat) * frac - (0.025 if spoofed else 0.0)
            features.append({
                "type": "Feature",
                "properties": {
                    "t_utc": t.strftime("%Y-%m-%dT%H:%M:%SZ"),
                    "osnma": _status_label(spoofed, n_auth),
                    "n_auth_sats": 0 if spoofed else n_auth,
                    "source": ("OSNMAlib status + simulated Varėna spoof replay" if spoofed
                               else "OSNMAlib SBF status on Varėna demo route"),
                    "simulated": True,
                },
                "geometry": {"type": "Point", "coordinates": [round(lon, 6), round(lat, 6)]},
            })

    fc = {"type": "FeatureCollection", "name": "osnma_track", "features": features}
    if out_path is not None:
        out_path = Path(out_path)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(fc, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return fc


def run_galmon_live(host: str, port: int, pubkey: str, interval_s: int = 30, out: Path = OUT,
                    logs: Path = LOGS) -> None:
    """Connect to a live Galmon TCP stream and periodically rewrite the C01 status summary."""
    ensure_lib()
    from osnma.input_formats.input_galmon import GALMON
    from osnma.receiver.receiver import OSNMAReceiver
    logs = Path(logs)
    logs.mkdir(parents=True, exist_ok=True)
    receiver = OSNMAReceiver(GALMON(host=host, port=port), _receiver_cfg(f"{host}:{port}", pubkey, logs))
    stop_evt = threading.Event()

    def _poller() -> None:
        while not stop_evt.wait(interval_s):
            candidates = sorted(logs.glob("logs_*"), key=lambda p: p.stat().st_mtime)
            if candidates and (candidates[-1] / "status_log.json").exists():
                try:
                    summarise(candidates[-1] / "status_log.json", f"Galmon live ({host}:{port})",
                              "galmon_live", out, pubkey)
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


def main(argv: list[str] | None = None) -> dict[str, Any] | None:
    ap = argparse.ArgumentParser(description="Run Galileo OSNMA authentication via OSNMAlib")
    ap.add_argument("--gnsslogger", help="GnssLogger .txt file (Raw + Nav messages enabled)")
    ap.add_argument("--chipset", default="broadcom", choices=["broadcom", "mediatek"])
    ap.add_argument("--sample", action="store_true", help="run OSNMAlib's bundled SBF recording")
    ap.add_argument("--status-log", help="only re-summarise an existing OSNMAlib status_log.json")
    ap.add_argument("--galmon", action="store_true", help="stream live Galileo pages from a Galmon feed")
    ap.add_argument("--galmon-host", default="86.82.68.237")
    ap.add_argument("--galmon-port", type=int, default=10000)
    ap.add_argument("--galmon-interval", type=int, default=30)
    ap.add_argument("--pubkey", default="OSNMA_PublicKey_2.xml")
    ap.add_argument("--out", default=str(OUT), help="status summary path (C01 osnma_status.json)")
    ap.add_argument("--track-out", default=None,
                    help="track path (C01 osnma_track.geojson); default data/processed/osnma_track.geojson, "
                         "except --status-log which writes no track unless this is given")
    ap.add_argument("--spoof-replay", type=float, default=None,
                    help="demo only: offset track & mark FAILED after N minutes (flagged simulated=true)")
    a = ap.parse_args(argv)
    out = Path(a.out)
    # Re-summarising an old log must not silently replace the track of a real run.
    track_out = Path(a.track_out) if a.track_out else (None if a.status_log else TRACK_OUT)

    if a.galmon:
        run_galmon_live(a.galmon_host, a.galmon_port, a.pubkey, a.galmon_interval, out)
        return load_status(out)

    fixes = None
    if a.gnsslogger:
        p = Path(a.gnsslogger).resolve()
        if not p.exists():
            print(f"No GnssLogger file at {p}; nothing written (record one, see docs/OSNMA.md).")
            return None
        kind = "gnsslogger_synthetic" if is_synthetic_gnsslogger(p) else "gnsslogger"
        status_file = run("gnsslogger", p, a.chipset, a.pubkey)
        s = summarise(status_file, p.name, kind, out, a.pubkey)
        fixes = parse_gnsslogger_fixes(p) or None
    elif a.sample:
        ensure_lib()
        p = LIB / "custom_run" / "current_config.sbf"
        status_file = run("sbf", p, a.chipset, a.pubkey)
        s = summarise(status_file, "OSNMAlib sample (Septentrio SBF)", "osnmalib_sample_sbf", out, a.pubkey)
    elif a.status_log:
        status_file = Path(a.status_log)
        s = summarise(status_file, status_file.parent.name, "status_log", out, a.pubkey)
    else:
        ap.error("give --gnsslogger FILE, --sample, --status-log FILE or --galmon")

    print(json.dumps(s, indent=1))
    print(f"-> {out}")
    if track_out is not None:
        track = build_track(status_file, fixes=fixes, spoof_after_min=a.spoof_replay, out_path=track_out)
        print(f"-> {track_out} ({len(track['features'])} track points)")
    return s


if __name__ == "__main__":
    main()
