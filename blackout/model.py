"""Core model: line failure risk -> mast grid loss -> battery countdown -> village silence.

All probabilities come from a Monte Carlo simulation (config.N_SIMULATIONS runs).
See docs/MODEL.md for the reasoning and every assumption.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
import geopandas as gpd
from scipy.spatial import cKDTree

import config
from blackout.sources import rng

VOLTAGE_FACTOR = {"LV/MV": 1.0, "MV": 0.9, "MV?": 0.8, "proxy": 0.9, "HV": 0.25, "EHV": 0.1}


def line_risk(seg, forest, gust, soil, elev_z, s1_damage=None) -> np.ndarray:
    """Probability that a ~1 km segment fails during the storm.

    Logistic score: forest corridor share, peak gust above 20 m/s, wet soil and exposed terrain
    raise the risk; transmission lines (wide cleared corridors) are much less exposed.
    If Sentinel-1 shows post-storm change along the segment, the probability is raised (the
    satellite 'confirms' damage - this is the post-event correction step).
    """
    z = config.RISK_INTERCEPT + 3.0 * forest + 0.20 * (gust - 20.0) + 0.6 * soil + 0.25 * elev_z
    p = 1 / (1 + np.exp(-z))
    p *= seg["vclass"].map(VOLTAGE_FACTOR).fillna(0.8).values
    p *= np.clip(seg.length.values / config.SEGMENT_M, 0.2, 1.5)
    if s1_damage is not None:
        p = np.where(s1_damage > 0.3, np.maximum(p, 0.8), p)
    return np.clip(p, 0, 0.95)


def map_masts_to_feeders(masts: gpd.GeoDataFrame, seg: gpd.GeoDataFrame, k: int = 5):
    """Each mast depends on the k nearest line segments (a proxy for its feeder path).
    Masts with no mapped line nearby get a synthetic feeder with the district-median risk."""
    # Masts are fed from the distribution network, not from 110-330 kV transmission lines.
    dist_idx = np.where(seg["vclass"].isin(["LV/MV", "MV", "MV?", "proxy"]).values)[0]
    pool = dist_idx if len(dist_idx) else np.arange(len(seg))  # HV only if no distribution line at all
    mids = seg.geometry.iloc[pool].interpolate(0.5, normalized=True)
    tree = cKDTree(np.c_[mids.x, mids.y])
    d, idx = tree.query(np.c_[masts.geometry.x, masts.geometry.y], k=min(k, len(pool)))
    # k=1 returns 1-D arrays; force (n_masts, k)
    d, idx = np.asarray(d).reshape(len(masts), -1), np.asarray(idx).reshape(len(masts), -1)
    feeders = [list(pool[i[dd <= config.MAST_FEED_MAX_M]]) for dd, i in zip(d, idx)]
    masts = masts.copy()
    masts["feeder_mapped"] = [len(f) > 0 for f in feeders]
    return masts, feeders


def simulate(seg, p_seg, onset_h, masts, feeders):
    """Monte Carlo over storm outcomes.

    Returns mast_down: bool array (n_masts, n_sims, n_steps) - mast is off air at that time step,
    plus per-mast summary columns.
    """
    r = rng(3)
    N, T = config.N_SIMULATIONS, np.arange(0, config.HORIZON_H + 1e-9, config.STEP_H)
    S = len(seg)
    fail = r.random((S, N)) < p_seg[:, None]
    fail_t = onset_h[:, None] + r.uniform(0, 1.0, (S, N))
    restore_t = fail_t + r.lognormal(np.log(config.RESTORE_MEDIAN_H), config.RESTORE_SIGMA, (S, N))
    fallback_p = float(np.median(p_seg[p_seg > 0])) if (p_seg > 0).any() else 0.1
    fallback_onset = float(np.median(onset_h))

    M = len(masts)
    down = np.zeros((M, N, len(T)), dtype=bool)
    p_grid_loss = np.zeros(M)
    deadline = np.full(M, np.nan)
    # Battery autonomy is unknown per mast (SIMULATED): draw it per mast AND per run from the published
    # range, so no single random draw is treated as known. Masts with a measured value (battery_fixed,
    # e.g. a live village node) keep it in every run. battery_h is reported as the median over runs.
    batt_run = rng(4).uniform(*config.BATTERY_H, (M, N))
    if "battery_fixed" in masts:
        fixed = masts["battery_fixed"].fillna(False).astype(bool).values
        batt_run[fixed] = masts["battery_h"].values[fixed][:, None]
    for m in range(M):
        f = feeders[m]
        if f:
            lost = fail[f].any(axis=0)
            t_loss = np.where(fail[f], fail_t[f], np.inf).min(axis=0)
            t_rest = np.where(fail[f], restore_t[f], -np.inf).max(axis=0)
        else:  # synthetic feeder
            lost = r.random(N) < fallback_p * 3
            t_loss = fallback_onset + r.uniform(0, 1, N)
            t_rest = t_loss + r.lognormal(np.log(config.RESTORE_MEDIAN_H), config.RESTORE_SIGMA, N)
        t_silent = t_loss + batt_run[m]
        on_air_gap = lost & (t_rest > t_silent)
        down[m] = on_air_gap[:, None] & (T[None, :] >= t_silent[:, None]) & (T[None, :] < t_rest[:, None])
        p_grid_loss[m] = lost.mean()
        if on_air_gap.any():
            deadline[m] = np.median(t_silent[on_air_gap])
    masts = masts.copy()
    masts["p_grid_loss"] = p_grid_loss.round(3)
    masts["p_silent_any"] = down.any(axis=2).mean(axis=1).round(3)
    masts["deadline_h"] = np.round(deadline, 1)
    masts["battery_h"] = np.round(np.median(batt_run, axis=1), 1)
    return T, down, masts


def _silence_stats(down, covers, T):
    """Per-village silence statistics from a mast_down array (n_masts, n_sims, n_steps)."""
    V = covers.shape[0]
    hours = np.arange(0, 37)  # hourly series for the web slider
    hour_idx = np.searchsorted(T, hours)
    p_series = np.zeros((V, len(hours)))
    p12 = np.zeros(V)
    p24 = np.zeros(V)
    med_start = np.full(V, np.nan)
    exp_hours = np.zeros(V)
    p_any36 = np.zeros(V)  # P(silent at any step within 0..36 h) - basis of the plan headline
    for v in range(V):
        ms = np.where(covers[v])[0]
        if len(ms) == 0:
            continue
        silent = down[ms].all(axis=0)  # (N, T)
        p_series[v] = silent[:, hour_idx].mean(0)
        any_silent = silent.any(1)
        first = np.where(any_silent, silent.argmax(1), -1)
        starts = T[first[first >= 0]]
        p12[v] = (any_silent & (np.where(first >= 0, T[first], np.inf) <= 12)).mean()
        p24[v] = (any_silent & (np.where(first >= 0, T[first], np.inf) <= 24)).mean()
        if len(starts):
            med_start[v] = np.median(starts)
        exp_hours[v] = silent.sum(1).mean() * config.STEP_H
        p_any36[v] = silent[:, T <= 36].any(1).mean()
    return p_series, p12, p24, med_start, exp_hours, p_any36


def apply_plan(down, T, masts, routes):
    """Mast-down array with the dispatch plan applied.

    A served mast stays on air from the crew's arrival (arrive_h, set-up included) to the end of the
    horizon: generator until grid restoration, grid after it. Assumption: fuel lasts the horizon.
    Arriving before the battery runs out prevents the outage; arriving late shortens it.
    """
    down_plan = down.copy()
    if routes is None or not len(routes):
        return down_plan
    pos = {mid: i for i, mid in enumerate(masts["mast_id"])}
    for mid, arrive in zip(routes["mast_id"], routes["arrive_h"]):
        down_plan[pos[mid]][:, T >= arrive] = False
    return down_plan


def plan_effect(villages, covers, down, down_plan, T):
    """Village silence with vs without the plan; the plan can only remove silence."""
    ps, _, _, _, _, any0 = _silence_stats(down, covers, T)
    pp, _, p24p, _, _, any1 = _silence_stats(down_plan, covers, T)
    pop = villages["population"].values
    # explicit checks (not assert, which python -O strips): a plan can never add silence
    if not ((pp <= ps + 1e-9).all() and (any1 <= any0 + 1e-9).all()
            and ((pp * pop[:, None]).sum(0) <= (ps * pop[:, None]).sum(0) + 1e-6).all()):
        raise RuntimeError("plan effect made some village worse - apply_plan is broken")
    return pp, p24p, any0, any1


def village_silence(villages, masts, down, T, facilities=None):
    """A village loses 112 when every mast (any operator) covering it is off air.
    (In the EU a 112 call can use any operator's network, so redundancy across operators counts.)"""
    vxy = np.c_[villages.geometry.x, villages.geometry.y]
    mxy = np.c_[masts.geometry.x, masts.geometry.y]
    dist = np.sqrt(((vxy[:, None, :] - mxy[None, :, :]) ** 2).sum(-1))
    from blackout import masts as wp03  # WP03 coverage model; radius rule if it returns None
    covers = wp03.coverage_matrix(villages, masts)
    if covers is None:
        covers = dist <= masts["coverage_m"].values[None, :]

    V = len(villages)
    n_cov = covers.sum(1)
    p_series, p12, p24, med_start, exp_hours, _ = _silence_stats(down, covers, T)

    vul = np.ones(V)
    if facilities is not None and len(facilities) and "amenity" in facilities:
        care = facilities[facilities["amenity"].isin(
            ["nursing_home", "social_facility", "hospital", "clinic"])]
        if len(care):
            d, _ = cKDTree(np.c_[care.geometry.x, care.geometry.y]).query(vxy)
            vul = np.where(d < 1500, 2.0, 1.0)

    out = villages.copy()
    out["n_masts_covering"] = n_cov
    out["baseline_no_coverage"] = n_cov == 0
    out["p_silent_12h"] = p12.round(3)
    out["p_silent_24h"] = p24.round(3)
    out["median_silent_start_h"] = np.round(med_start, 1)
    out["expected_silent_h"] = exp_hours.round(1)
    out["vulnerability"] = vul
    start = np.where(np.isnan(med_start), 48, med_start)
    out["priority"] = (out["population"] * vul * p24 / np.maximum(start, 1)).round(2)
    out["p_series"] = [list(np.round(s, 2)) for s in p_series]
    return out, covers
