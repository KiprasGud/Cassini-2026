"""Download OpenCelliD cells for Lithuania (MCC 246) using OPENCELLID_TOKEN from .env.

If the automatic download fails, log in at https://opencellid.org, open Downloads, download the
file for MCC 246 manually and save it as data/raw/cells/246.csv.gz

Usage:  python download/get_cells.py
"""
import os
import sys
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import requests
from dotenv import load_dotenv
import config

load_dotenv(config.ROOT / ".env")
OUT = config.RAW / "cells"
OUT.mkdir(parents=True, exist_ok=True)


def main():
    token = os.getenv("OPENCELLID_TOKEN")
    if not token:
        sys.exit("Missing OPENCELLID_TOKEN in .env")
    url = "https://opencellid.org/ocid/downloads"
    r = requests.get(url, params={"token": token, "type": "mcc", "file": "246.csv.gz"},
                     timeout=300)
    head = r.content[:2]
    if r.status_code != 200 or head != b"\x1f\x8b":  # not gzip -> error page / rate limit
        print("Automatic download failed:", r.status_code, r.text[:300].replace(token, "***"))
        print("Download it manually (see docstring).")
        sys.exit(1)
    dst = OUT / "246.csv.gz"
    dst.write_bytes(r.content)
    print(f"saved {dst} ({len(r.content) / 1e6:.1f} MB)")


if __name__ == "__main__":
    main()
