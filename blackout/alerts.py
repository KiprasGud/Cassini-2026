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


def build_alerts(villages, facilities, threshold=0.5):
    hot = villages[villages["p_silent_24h"] >= threshold]
    if not len(hot):
        return []
    safe = None
    if facilities is not None and "amenity" in facilities:
        safe = facilities[facilities["amenity"].isin(SAFE_POINT_TYPES)]
    start = pd.Timestamp(config.STORM_START_UTC)
    alerts = []
    tree = cKDTree(np.c_[safe.geometry.x, safe.geometry.y]) if safe is not None and len(safe) else None
    for _, v in hot.sort_values("priority", ascending=False).iterrows():
        h = v["median_silent_start_h"]
        h = 6.0 if np.isnan(h) else float(h)  # no silent run: warn for ~6 h after onset
        point, dist = "nearest community hall / fire station", None
        if tree is not None:
            d, i = tree.query([v.geometry.x, v.geometry.y])
            point, dist = str(safe.iloc[i]["name"]), round(float(d) / 1000, 1)
        onset = (start + pd.Timedelta(hours=h)).isoformat()
        alerts.append({
            "status": "SIMULATED - Galileo EWSS not yet operational",
            "format": "CAMF fields; camf_hex = 122-bit CAMF Issue 1.2 structured draft (blackout/ewss.py)",
            "sender": "PAGD (Fire and Rescue Department) - example",
            "hazard": "Loss of mobile network and 112 access after storm power outage",
            "severity": "severe" if v["p_silent_12h"] >= 0.5 else "moderate",
            "onset_utc": onset,
            "area": {"village": v["name"], "village_id": v["village_id"], "radius_km": 3},
            "probability": float(v["p_silent_24h"]),
            "instruction_lt": (f"Dėmesio: dėl audros maždaug po {h:.0f} val. gali dingti mobilusis "
                               f"ryšys ir 112. Artimiausias pagalbos punktas: {point}"
                               + (f" ({dist} km)." if dist else ".")),
            "instruction_en": (f"Warning: due to the storm, mobile service and 112 may be lost in about "
                               f"{h:.0f} h. Nearest help point: {point}"
                               + (f" ({dist} km)." if dist else ".")),
            "instruction_pl": (f"Uwaga: z powodu burzy za około {h:.0f} godz. może przestać działać "
                               f"sieć komórkowa i numer 112. Najbliższy punkt pomocy: {point}"
                               + (f" ({dist} km)." if dist else ".")),
            "instruction_ru": (f"Внимание: из-за шторма примерно через {h:.0f} ч может пропасть "
                               f"мобильная связь и доступ к 112. Ближайший пункт помощи: {point}"
                               + (f" ({dist} км)." if dist else ".")),
            "languages": ["lt", "en", "pl", "ru"],
            "translation_review": "Draft translations; native-speaker review required before operational use",
        })
    return alerts
