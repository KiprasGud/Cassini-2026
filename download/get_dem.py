"""Download Copernicus DEM GLO-30 tiles covering the study area (public AWS mirror, no login).

Usage:  python download/get_dem.py
"""
import math
import sys
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import requests
import config

OUT = config.RAW / "dem"
OUT.mkdir(parents=True, exist_ok=True)
BASE = "https://copernicus-dem-30m.s3.amazonaws.com"


def tiles(bbox):
    w, s, e, n = bbox
    for lat in range(math.floor(s), math.floor(n) + 1):
        for lon in range(math.floor(w), math.floor(e) + 1):
            yield f"Copernicus_DSM_COG_10_N{lat:02d}_00_E{lon:03d}_00_DEM"


def main():
    for name in tiles(config.BBOX):
        dst = OUT / f"{name}.tif"
        if dst.exists():
            print("exists", dst.name)
            continue
        url = f"{BASE}/{name}/{name}.tif"
        print("get", url, flush=True)
        r = requests.get(url, stream=True, timeout=120)
        if r.status_code != 200:
            print("   not available:", r.status_code)
            continue
        with open(dst, "wb") as f:
            for chunk in r.iter_content(1 << 20):
                f.write(chunk)
        print(f"   {dst.stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
