"""Download OpenCelliD cells for Lithuania (MCC 246) -> data/raw/cells/246.csv.gz

Needs a free OpenCelliD access token in .env:   OPENCELLID_TOKEN=pk.xxxxxxxx
(register at https://opencellid.org, token shown on your account / Downloads page). Never commit .env.

Automatic route (endpoint pattern https://opencellid.org/ocid/downloads?token=..&type=..&file=.. ,
documented for the full file as type=full&file=cell_towers.csv.gz, see
https://s2.source.coop/smartmaps/opencellid ; per-country files use type=mcc&file=<MCC>.csv.gz):
    python download/get_cells.py
Each file can be downloaded twice per day (https://docs.opencellid.org/docs/getting-started/access-and-limits).

Manual route (if the automatic one fails): log in at https://opencellid.org/downloads.php, enter the token,
download "246.csv.gz" (Lithuania) from the per-country list and save it as data/raw/cells/246.csv.gz, then
check it with:   python download/get_cells.py --check

Licence: OpenCelliD data is CC BY-SA 4.0 and must be credited visibly ("Cell data: OpenCelliD, CC BY-SA 4.0",
https://docs.opencellid.org/docs/attribution).
"""
import argparse
import gzip
import os
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import requests
from dotenv import load_dotenv
import config

URL = "https://opencellid.org/ocid/downloads"
MCC = 246
OUT = config.RAW / "cells" / f"{MCC}.csv.gz"


def check(path: Path) -> bool:
    """True if path is a gzip OpenCelliD CSV with MCC 246 rows; prints a short summary."""
    from blackout.masts import read_cells
    try:
        with gzip.open(path, "rt", encoding="utf-8", errors="replace") as fh:
            first = fh.readline().strip()
    except OSError as e:
        print(f"{path}: not a gzip file ({e})")
        return False
    print(f"{path}: first line: {first[:100]}")
    df = read_cells(path, bbox=(-180, -90, 180, 90))
    if df is None or not len(df):
        print("no MCC 246 rows found")
        return False
    inside = read_cells(path)
    print(f"{len(df)} MCC {MCC} cells, {len(inside)} inside config.BBOX; nets {sorted(int(x) for x in df.net.dropna().unique())[:10]}")
    return True


def download(token: str) -> int:
    params = {"token": token, "type": "mcc", "file": f"{MCC}.csv.gz"}
    try:
        r = requests.get(URL, params=params, timeout=600)
    except requests.RequestException as e:
        print("request failed:", str(e).replace(token, "***"))
        return 1
    if r.status_code != 200 or r.content[:2] != b"\x1f\x8b":  # not gzip -> error page / limit
        print("Automatic download failed:", r.status_code, r.text[:300].replace(token, "***"))
        print("Use the manual route in this file's docstring.")
        return 1
    OUT.parent.mkdir(parents=True, exist_ok=True)
    tmp = OUT.with_suffix(".part")
    tmp.write_bytes(r.content)
    tmp.replace(OUT)
    print(f"saved {OUT} ({len(r.content) / 1e6:.1f} MB)")
    return 0 if check(OUT) else 1


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", nargs="?", const=str(OUT), default=None, metavar="PATH",
                    help="only validate an existing file (default data/raw/cells/246.csv.gz)")
    a = ap.parse_args(argv)
    if a.check:
        p = Path(a.check)
        return 0 if p.exists() and check(p) else 1
    load_dotenv(config.ROOT / ".env")
    token = os.getenv("OPENCELLID_TOKEN")
    if not token:
        print("Missing OPENCELLID_TOKEN in .env (see docstring for how to get one / manual route)")
        return 1
    return download(token)


if __name__ == "__main__":
    raise SystemExit(main())
