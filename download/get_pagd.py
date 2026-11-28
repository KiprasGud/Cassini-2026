"""PAGD fire and rescue incidents per municipality on storm days (PLAN_V2 E6a, WP06).

    python download/get_pagd.py [--dates 2026-08-22,2026-08-23]

Source: PAGD "Įvykių suvestinė" (data.gov.lt dataset 2793, CC BY 4.0), REST API, no account.
Writes data/raw/pagd/pagd_<date>.csv (all incidents of that day) and
data/processed/pagd_storm_by_municipality.csv with, per municipality (`administracinis_vienetas`):
incidents (all causes) and natural (ivykio_priezastis starting "Gamtiniai pavojai", natural hazards).
The natural-hazard count is the open per-municipality storm-impact signal used to check the forecast.
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import pandas as pd
import requests

import config

API = "https://get.data.gov.lt/datasets/gov/pagd/ivykiu_suvestine/Ivykis"
UA = {"User-Agent": "112-blackout-forecaster/0.2 (CASSINI hackathon research prototype)"}
COLS = ["korteles_id", "korteles_data", "administracinis_vienetas", "pagd_padalinys", "vietoves_tipas",
        "iskvietimo_laikas", "ivykio_priezastis"]


def fetch_day(day: str) -> pd.DataFrame:
    rows, nxt = [], None
    while True:
        url = f"{API}?korteles_data='{day}'&limit(5000)" + (f"&page('{nxt}')" if nxt else "")
        for i in range(5):
            try:
                r = requests.get(url, headers=UA, timeout=180)
                r.raise_for_status()
                js = r.json()
                break
            except (requests.RequestException, ValueError):
                time.sleep(5 * (i + 1))
        else:
            raise RuntimeError(f"PAGD API failed for {day}")
        rows += [{c: d.get(c) for c in COLS} for d in js.get("_data", [])]
        nxt = js.get("_page", {}).get("next")
        if not nxt or not js.get("_data"):
            return pd.DataFrame(rows, columns=COLS)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dates", default="2026-08-22,2026-08-23")
    a = ap.parse_args(argv)
    raw = config.ROOT / "data" / "raw" / "pagd"
    raw.mkdir(parents=True, exist_ok=True)
    frames = []
    for day in a.dates.split(","):
        df = fetch_day(day)
        df.to_csv(raw / f"pagd_{day}.csv", index=False)
        nat = df["ivykio_priezastis"].fillna("").str.startswith("Gamtiniai pavojai")
        print(f"{day}: {len(df)} incidents, {int(nat.sum())} natural hazards")
        frames.append(df.assign(natural=nat))
    all_ = pd.concat(frames, ignore_index=True)
    out = all_.groupby("administracinis_vienetas").agg(incidents=("korteles_id", "size"),
                                                       natural=("natural", "sum")).reset_index()
    out = out.rename(columns={"administracinis_vienetas": "municipality"}).sort_values("natural", ascending=False)
    config.PROCESSED.mkdir(parents=True, exist_ok=True)
    out.to_csv(config.PROCESSED / "pagd_storm_by_municipality.csv", index=False)
    print(out.head(12).to_string(index=False))


if __name__ == "__main__":
    main()
