"""Check the national forecast against PAGD natural-hazard incidents per municipality (PLAN_V2 E6a, WP06).

    python validation/pagd_check.py

Inputs: web/data/national.json and <AREAS_ROOT>/lt-<slug>/processed/segments.parquet (python run_pipeline.py --scope national),
data/processed/pagd_storm_by_municipality.csv (python download/get_pagd.py), and, when present, the ESO
per-municipality outage split in data/raw/eso_outages/*.csv (columns: municipality, customers_off).
Writes validation/pagd_check.csv and prints rank correlations and a one-parameter Poisson fit
    incidents_m ~ Poisson(k * expected_failed_segments_m)
with its deviance against a null model where incidents are proportional to population.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import numpy as np
import pandas as pd
import geopandas as gpd
from scipy.stats import spearmanr

import config

WEB = config.ROOT / "web" / "data"
OUT = config.ROOT / "validation" / "pagd_check.csv"


def key(name: str) -> str:
    """'Kauno miesto savivaldybė' / 'Kauno m. sav.' -> 'kauno m'."""
    n = str(name).lower().replace("savivaldybė", "").replace("sav.", "")
    n = n.replace("rajono", "r.").replace("miesto", "m.").replace(".", "")
    return " ".join(n.split())


def poisson_dev(y, mu):
    y, mu = np.asarray(y, float), np.maximum(np.asarray(mu, float), 1e-9)
    t = np.where(y > 0, y * np.log(np.maximum(y, 1e-9) / mu), 0.0)
    return float(2 * (t - (y - mu)).sum())


def table() -> pd.DataFrame:
    nat = json.loads((WEB / "national.json").read_text(encoding="utf-8"))
    rows = []
    for r in nat["municipalities"]:
        if r.get("status") != "ok":
            continue
        segs = getattr(config, "AREAS_ROOT", config.ROOT / "data" / "areas") / f"lt-{r['slug']}" / "processed" / "segments.parquet"
        if segs.exists():
            d = pd.read_parquet(segs)
            efs = float(d.loc[d["in_area"], "p_fail"].sum())
        else:  # exported lines only (p_fail >= 0.02)
            lines = gpd.read_file(WEB / "m" / r["slug"] / "lines.geojson")
            efs = float(lines["p_fail"].sum()) if "p_fail" in lines else 0.0
        rows.append({"key": key(r["name"]), "municipality": r["name"], "population": r["population"],
                     "expected_failed_segments": round(efs, 2),
                     "peak_people_without_112": (r.get("peak_people_without_112") or {}).get("no_plan"),
                     "peak_mast_share": r.get("peak_mast_share")})
    df = pd.DataFrame(rows)
    pagd = pd.read_csv(config.PROCESSED / "pagd_storm_by_municipality.csv")
    pagd["key"] = pagd["municipality"].map(key)
    df = df.merge(pagd[["key", "incidents", "natural"]], on="key", how="left").fillna({"incidents": 0, "natural": 0})
    eso = sorted((config.ROOT / "data" / "raw" / "eso_outages").glob("*.csv"))
    if eso:
        e = pd.read_csv(eso[0])
        e["key"] = e["municipality"].map(key)
        df = df.merge(e[["key", "customers_off"]], on="key", how="left")
    return df


def main():
    df = table()
    y = df["natural"].values
    x = df["expected_failed_segments"].values
    k = y.sum() / max(x.sum(), 1e-9)
    k0 = y.sum() / df["population"].sum()
    dev_model, dev_pop = poisson_dev(y, k * x), poisson_dev(y, k0 * df["population"].values)
    rho_seg = spearmanr(x, y).statistic
    rho_peak = spearmanr(df["peak_people_without_112"], y).statistic
    print(f"{len(df)} municipalities, {int(y.sum())} PAGD natural-hazard incidents on 22-23 Aug 2026")
    print(f"Spearman rank correlation with PAGD natural incidents: expected failed line segments {rho_seg:.2f}, "
          f"peak people without 112 {rho_peak:.2f}")
    print(f"Poisson deviance: model (incidents ~ expected failed segments) {dev_model:.0f} vs population-only "
          f"{dev_pop:.0f} (lower is better)")
    if "customers_off" in df:
        print(f"Spearman with ESO customers off: {spearmanr(x, df['customers_off'].fillna(0)).statistic:.2f}")
    df["fitted_natural"] = (k * x).round(1)
    df.drop(columns="key").sort_values("natural", ascending=False).to_csv(OUT, index=False)
    print(f"wrote {OUT.relative_to(config.ROOT)}")
    return {"n": len(df), "rho_segments": rho_seg, "rho_peak": rho_peak, "dev_model": dev_model, "dev_pop": dev_pop}


if __name__ == "__main__":
    main()
