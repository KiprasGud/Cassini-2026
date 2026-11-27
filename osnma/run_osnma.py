"""Run Galileo OSNMA authentication (OSNMAlib) on recorded data and summarise the result.

    python osnma/run_osnma.py --gnsslogger data/raw/gnss/gnss_log_XXXX.txt [--chipset broadcom|mediatek]
    python osnma/run_osnma.py --sample        # OSNMAlib's own Septentrio recording, to test the setup

First run clones OSNMAlib (EUPL licence) into osnma/OSNMA/ and uses the official public key and
Merkle tree shipped in its custom_run/ folder (downloaded by its author from the GSC website).
Public key ID 2 is valid from 2025-12-10; use ID 1 only for older recordings.

Output: data/processed/osnma_status.json, read by the dispatch step (crew trust flags).
"""
import argparse
import json
import subprocess
import sys
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LIB = ROOT / "osnma" / "OSNMA"
OUT = ROOT / "data" / "processed" / "osnma_status.json"


def ensure_lib():
    if not LIB.exists():
        print("Cloning OSNMAlib ...")
        subprocess.run(["git", "clone", "--depth", "1", "https://github.com/Algafix/OSNMA.git",
                        str(LIB)], check=True)
        print("Install its requirements once:  pip install -r osnma/OSNMA/requirements.txt")
    sys.path.insert(0, str(LIB))


def run(input_kind, path, chipset, pubkey):
    ensure_lib()
    from osnma.receiver.receiver import OSNMAReceiver
    keys = LIB / "custom_run"
    logs = ROOT / "osnma" / "logs"
    logs.mkdir(parents=True, exist_ok=True)
    cfg = {
        "scenario_path": str(path), "exec_path": str(keys), "logs_path": str(logs),
        "merkle_name": "OSNMA_MerkleTree.xml", "pubk_name": pubkey,
        "TS": 30, "console_log_level": "WARNING",
        "do_mack_partial_extraction": True, "do_tesla_key_regen": True,
        "do_reed_solomon_recovery": True,
    }
    if input_kind == "gnsslogger":
        from osnma.input_formats.input_misc import AndroidGNSSLog
        module = AndroidGNSSLog(str(path), gnss_chipset=chipset)
    else:
        from osnma.input_formats.input_sbf import SBF
        module = SBF(str(path))
    OSNMAReceiver(module, cfg).start()
    latest = max(logs.glob("logs_*"), key=lambda p: p.stat().st_mtime)
    return latest / "status_log.json"


def summarise(status_file: Path, input_name: str):
    data = json.loads(status_file.read_text())
    first_tow, ttfaf, max_sats, last_state = None, None, 0, None
    for entry in data:
        wn, tow = entry["metadata"]["GST_subframe"]
        first_tow = tow if first_tow is None else first_tow
        last_state = entry["metadata"]["OSNMAlib_status"]
        adkd0 = (entry.get("authenticated_nav_data") or {}).get("ADKD0") or {}
        n = len(adkd0)
        max_sats = max(max_sats, n)
        if ttfaf is None and n >= 4:
            ttfaf = tow - first_tow
    summary = {
        "input": input_name,
        "subframes": len(data),
        "authenticated": max_sats >= 4,
        "max_authenticated_satellites": max_sats,
        "ttfaf_s": ttfaf,
        "osnmalib_final_state": last_state,
        "status_log": str(status_file.relative_to(ROOT)),
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(summary, indent=1))
    print(json.dumps(summary, indent=1))
    print(f"-> {OUT}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--gnsslogger", help="GnssLogger .txt file (Nav messages enabled)")
    ap.add_argument("--chipset", default="broadcom", choices=["broadcom", "mediatek"])
    ap.add_argument("--sample", action="store_true", help="run OSNMAlib's bundled SBF recording")
    ap.add_argument("--pubkey", default="OSNMA_PublicKey_2.xml")
    a = ap.parse_args()
    if a.gnsslogger:
        p = Path(a.gnsslogger).resolve()
        summarise(run("gnsslogger", p, a.chipset, a.pubkey), p.name)
    elif a.sample:
        ensure_lib()
        p = LIB / "custom_run" / "current_config.sbf"
        summarise(run("sbf", p, a.chipset, a.pubkey), "OSNMAlib sample (Septentrio SBF)")
    else:
        ap.error("give --gnsslogger FILE or --sample")


if __name__ == "__main__":
    main()
