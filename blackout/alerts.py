"""Simulated Galileo EWSS last-mile warnings.

EWSS (Emergency Warning Satellite Service) is not operational yet (EUSPA: under development).
The real message format is the Common Alert Message Format (CAMF, GSC document v1.2, Mar 2026),
a compact bit-level message. Here we produce a human-readable JSON structure carrying the same
kind of information (who, what hazard, severity, when, where, what to do), clearly labelled
SIMULATED. Encoding to real CAMF bits is a TODO once the team has read the specification.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy.spatial import cKDTree

import config

SAFE_POINT_TYPES = ["community_centre", "townhall", "fire_station", "school", "police"]


def _mast_eta_lookup(routes) -> dict[str, float]:
    """Map mast_id -> earliest on-time crew arrival hour (T+h)."""
    if routes is None or not len(routes):
        return {}
    eta: dict[str, float] = {}
    for _, r in routes.iterrows():
        if not bool(r.get("on_time", True)):
            continue
        mid = str(r["mast_id"])
        arr = r.get("arrive_h")
        if arr is None or np.isnan(arr):
            continue
        arr_f = float(arr)
        if mid not in eta or arr_f < eta[mid]:
            eta[mid] = arr_f
    return eta


def build_alerts(villages, facilities, threshold=None, routes=None, covers=None, masts=None):
    threshold = config.ALERT_P_24H if threshold is None else threshold
    hot = villages[villages["p_silent_24h"] >= threshold]
    if not len(hot):
        return []
    safe = None
    if facilities is not None and "amenity" in facilities:
        safe = facilities[facilities["amenity"].isin(SAFE_POINT_TYPES)]
    start = pd.Timestamp(config.STORM_START_UTC)
    alerts = []
    tree = cKDTree(np.c_[safe.geometry.x, safe.geometry.y]) if safe is not None and len(safe) else None
    mast_eta = _mast_eta_lookup(routes)
    mast_ids = list(masts["mast_id"].astype(str)) if masts is not None and "mast_id" in masts else []
    vid_to_pos = {vid: idx for idx, vid in enumerate(villages["village_id"])}

    for _, v in hot.sort_values("priority", ascending=False).iterrows():
        h = v["median_silent_start_h"]
        h = 6.0 if np.isnan(h) else float(h)  # no silent run: warn for ~6 h after onset
        severity = "severe" if v["p_silent_12h"] >= 0.5 else "moderate"
        code_en = "Code Red" if severity == "severe" else "Code Yellow"
        code_lt = "Raudonasis kodas" if severity == "severe" else "Geltonasis kodas"
        code_pl = "Kod czerwony" if severity == "severe" else "Kod żółty"
        code_ru = "Красный код" if severity == "severe" else "Жёлтый код"

        crew_eta_h = None
        if mast_eta and covers is not None and mast_ids:
            pos = vid_to_pos.get(v["village_id"])
            if pos is not None and pos < len(covers):
                etas = [mast_eta[mast_ids[m]] for m in np.flatnonzero(covers[pos])
                        if m < len(mast_ids) and mast_ids[m] in mast_eta]
                if etas:
                    crew_eta_h = round(min(etas), 1)

        onset = (start + pd.Timedelta(hours=h)).isoformat()
        if crew_eta_h is not None:
            alert_type = "reachable_eta"
            inst_lt = (f"{code_lt}: dėl audros maždaug po {h:.0f} val. yra tikimybė netekti elektros, "
                       f"mobiliojo ryšio ir 112. Numatomas gelbėjimo ir pagalbos komandų atvykimo laikas: "
                       f"~{crew_eta_h:.1f} val.")
            inst_en = (f"{code_en}: due to the storm, there is a possibility of losing electricity, "
                       f"mobile service and 112 in about {h:.0f} h. Estimated rescue and help team "
                       f"arrival time: ~{crew_eta_h:.1f} h.")
            inst_pl = (f"{code_pl}: z powodu burzy za około {h:.0f} godz. istnieje ryzyko utraty prądu, "
                       f"sieci komórkowej i numeru 112. Szacowany czas przyjazdu ekip ratunkowych "
                       f"i pomocowych: ~{crew_eta_h:.1f} godz.")
            inst_ru = (f"{code_ru}: из-за шторма примерно через {h:.0f} ч возможна потеря электричества, "
                       f"мобильной связи и доступа к 112. Ожидаемое время прибытия спасательных "
                       f"и ремонтных бригад: ~{crew_eta_h:.1f} ч.")
        else:
            alert_type = "unreachable_help_point"
            point, dist = "nearest community hall / fire station", None
            if tree is not None:
                d, i = tree.query([v.geometry.x, v.geometry.y])
                point, dist = str(safe.iloc[i]["name"]), round(float(d) / 1000, 1)
            inst_lt = (f"{code_lt}: dėl audros maždaug po {h:.0f} val. dings elektra, mobilusis "
                       f"ryšys ir 112. Artimiausias pagalbos punktas: {point}"
                       + (f" ({dist} km)." if dist else "."))
            inst_en = (f"{code_en}: due to the storm, electricity, mobile service and 112 will be lost "
                       f"in about {h:.0f} h. Nearest help point: {point}"
                       + (f" ({dist} km)." if dist else "."))
            inst_pl = (f"{code_pl}: z powodu burzy za około {h:.0f} godz. zabraknie prądu, "
                       f"sieci komórkowej i numeru 112. Najbliższy punkt pomocy: {point}"
                       + (f" ({dist} km)." if dist else "."))
            inst_ru = (f"{code_ru}: из-за шторма примерно через {h:.0f} ч пропадет электричество, "
                       f"мобильная связь и доступ к 112. Ближайший пункт помощи: {point}"
                       + (f" ({dist} км)." if dist else "."))

        alerts.append({
            "status": "SIMULATED - Galileo EWSS not yet operational",
            "format": "CAMF fields; camf_hex = 122-bit CAMF Issue 1.2 structured draft (blackout/ewss.py)",
            "sender": "PAGD (Fire and Rescue Department) - example",
            "hazard": "Loss of mobile network and 112 access after storm power outage",
            "severity": severity,
            "alert_code": code_en,
            "alert_type": alert_type,
            "crew_eta_h": crew_eta_h,
            "onset_utc": onset,
            "area": {"village": v["name"], "village_id": v["village_id"], "radius_km": 3},
            "probability": float(v["p_silent_24h"]),
            "instruction_lt": inst_lt,
            "instruction_en": inst_en,
            "instruction_pl": inst_pl,
            "instruction_ru": inst_ru,
            "languages": ["lt", "en", "pl", "ru"],
            "translation_review": "Draft translations; native-speaker review required before operational use",
        })
    return alerts
