"""Core model: line failure risk -> mast grid loss -> battery countdown -> village silence.

All probabilities come from a Monte Carlo simulation (config.N_SIMULATIONS runs).
See docs/MODEL.md for the reasoning and every assumption.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
import geopandas as gpd
from scipy.spatial import cKDTree
from scipy.special import ndtr, ndtri

import config
from blackout.sources import PROVENANCE, note, rng

VOLTAGE_FACTOR = {"LV/MV": 1.0, "MV": 0.9, "MV?": 0.8, "proxy": 0.9, "HV": 0.25, "EHV": 0.1,
                  "UG": 0.02}
# Slopes of the ESO-only terms. The four main slopes live in config (B_FOREST, B_GUST, B_SOIL, B_ELEV) so
# calibration.json can override them; their values were fitted 28 Nov 2026 (WP06 `python -m blackout.calibrate
# fit`, validation/line_risk_fit.json). RISK_SLOPES is a view of all six, rebuilt by slopes().
RISK_SLOPES = {"forest": 1.122, "gust": 0.143, "soil": 0.0, "elev": 0.0, "age": 0.0, "eso_forest": 0.0}
_CONFIG_SLOPE = {"forest": "B_FOREST", "gust": "B_GUST", "soil": "B_SOIL", "elev": "B_ELEV"}


def slopes() -> dict:
    """Current slopes: forest/gust/soil/elev from config.B_*, age/eso_forest from RISK_SLOPES."""
    out = dict(RISK_SLOPES)
    out.update({k: float(getattr(config, v, out[k])) for k, v in _CONFIG_SLOPE.items()})
    RISK_SLOPES.update(out)
    return out


def set_slopes(new: dict):
    """Set slopes by term name (calibration.json `RISK_SLOPES`); keeps config.B_* in sync."""
    for k, v in new.items():
        if k in RISK_SLOPES:
            RISK_SLOPES[k] = float(v)
            if k in _CONFIG_SLOPE:
                setattr(config, _CONFIG_SLOPE[k], float(v))


def storm_cells(seg, cell_m=None) -> np.ndarray:
    """Index of the STORM_CELL_M grid cell holding each segment midpoint."""
    cell_m = cell_m or config.STORM_CELL_M
    mid = seg.geometry.interpolate(0.5, normalized=True)
    key = np.c_[np.floor(mid.x.values / cell_m), np.floor(mid.y.values / cell_m)]
    return np.unique(key, axis=0, return_inverse=True)[1].ravel() if len(key) else np.zeros(0, int)


def _segment_failures(p_seg, n_runs, random, correlation=0.0, cells=None, spatial=0.0):
    """Draw failures with an optional shared Gaussian storm factor and a per-cell storm field.

    Marginal segment probabilities remain p_seg; correlation (whole area) and spatial (same storm
    cell) are latent-normal correlations, not observed estimates of physical storm dependence.
    """
    p = np.asarray(p_seg, dtype=float)
    if p.ndim != 1 or not np.isfinite(p).all() or (p < 0).any() or (p > 1).any():
        raise ValueError("segment probabilities must be finite and between 0 and 1")
    if not np.isfinite(correlation) or not 0 <= correlation < 1:
        raise ValueError("storm correlation must be in [0, 1)")
    if not np.isfinite(spatial) or not 0 <= spatial or correlation + spatial >= 1:
        raise ValueError("storm correlations must be >= 0 and sum to less than 1")
    if cells is None:
        spatial = 0.0
    if correlation == 0 and spatial == 0:
        return random.random((len(p), n_runs)) < p[:, None]
    shared = random.standard_normal(n_runs)
    latent = np.sqrt(correlation) * shared[None, :]
    if spatial:
        cells = np.asarray(cells)
        field = random.standard_normal((int(cells.max()) + 1 if len(cells) else 0, n_runs))
        latent = latent + np.sqrt(spatial) * field[cells]
    conditional_p = ndtr((ndtri(p[:, None]) - latent) / np.sqrt(1 - correlation - spatial))
    return random.random((len(p), n_runs)) < conditional_p


def risk_band(p, correlation=None, spatial=None, q=(10, 90)):
    """P10/P90 of a segment's failure probability over storm-severity draws (latent-normal model)."""
    rho = (config.STORM_FAILURE_CORRELATION if correlation is None else correlation) + \
        (config.STORM_SPATIAL_CORRELATION if spatial is None else spatial)
    p = np.clip(np.asarray(p, float), 1e-9, 1 - 1e-9)
    if rho <= 0:
        return tuple(np.asarray(p) for _ in q)
    out = []
    for qq in q:  # a high storm draw (upper quantile of the latent) raises p
        s = ndtri(qq / 100)
        out.append(ndtr((ndtri(p) + np.sqrt(rho) * s) / np.sqrt(1 - rho)))
    return tuple(out)


def risk_terms(forest, gust, soil, elev_z, seg=None) -> dict:
    """Additive logit contributions of each covariate (shown in the line popup).
    With ESO data, overhead lines older than 20 years and lines on ESO's lines-through-forest list add
    c_age and c_eso (informative priors, PLAN_V2 E2)."""
    b = slopes()
    forest = np.asarray(forest, float)
    if seg is not None and "vclass" in seg:  # underground cables have no tree-fall exposure
        forest = np.where(seg["vclass"].eq("UG").values, 0.0, forest)
    t = {"c_forest": b["forest"] * forest,
         "c_gust": b["gust"] * (np.asarray(gust, float) - 20.0),
         "c_soil": b["soil"] * np.asarray(soil, float),
         "c_elev": b["elev"] * np.asarray(elev_z, float)}
    if seg is not None and "age_old" in seg:
        t["c_age"] = b["age"] * seg["age_old"].astype(float).values
    if seg is not None and "eso_flag" in seg:
        t["c_eso"] = b["eso_forest"] * seg["eso_flag"].astype(float).values
    return t


def line_risk(seg, forest, gust, soil, elev_z, s1_damage=None) -> np.ndarray:
    """Probability that a ~1 km segment fails during the storm.

    Logistic score: forest corridor share, peak gust above 20 m/s, wet soil and exposed terrain
    raise the risk; transmission lines (wide cleared corridors) are much less exposed and
    underground cables (UG) almost not at all. Length scales as 1 - (1 - p)^(L / SEGMENT_M).
    If Sentinel-1 shows post-storm change along the segment, the probability is raised (the
    satellite 'confirms' damage - this is the post-event correction step).
    """
    underground = seg["vclass"].eq("UG").values
    z = config.RISK_INTERCEPT + sum(risk_terms(forest, gust, soil, elev_z, seg).values())
    p = 1 / (1 + np.exp(-z))
    p *= seg["vclass"].map(VOLTAGE_FACTOR).fillna(0.8).values
    if s1_damage is not None:
        p = np.where((s1_damage > 0.3) & ~underground, np.maximum(p, 0.8), p)
    p = np.clip(p, 0, 1 - 1e-12)
    return -np.expm1(np.log1p(-p) * (seg.length.values / config.SEGMENT_M))


def map_masts_to_feeders(masts: gpd.GeoDataFrame, seg: gpd.GeoDataFrame, k: int = 5):
    """Each mast depends on the k nearest line segments (a proxy for its feeder path).
    Masts with no mapped line nearby get a synthetic feeder with the district-median risk."""
    if not len(masts) or not len(seg):
        result = masts.copy()
        result["feeder_mapped"] = False
        return result, [[] for _ in range(len(result))]
    if k < 1:
        raise ValueError("k must be positive")
    # Masts are fed from the distribution network, not from 110-330 kV transmission lines.
    dist_idx = np.where(seg["vclass"].isin(["LV/MV", "MV", "MV?", "proxy", "UG"]).values)[0]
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


def apply_backhaul_dependencies(down, masts):
    """Propagate parent-mast outages to dependent masts for each run and time.

    Optional `backhaul_parent` values refer to mast_id; missing links mean unknown.
    Invalid links and cycles fail explicitly rather than silently claiming a topology.
    """
    if "backhaul_parent" not in masts:
        return down
    ids = list(masts["mast_id"])
    if len(ids) != len(set(ids)):
        raise ValueError("mast_id values must be unique for backhaul dependencies")
    lookup = {mast_id: i for i, mast_id in enumerate(ids)}
    parents = {}
    for i, parent in enumerate(masts["backhaul_parent"]):
        if pd.isna(parent) or parent == "":
            continue
        if parent not in lookup:
            raise ValueError(f"unknown backhaul parent: {parent}")
        parents[i] = lookup[parent]
    if not parents:
        return down
    result = down.copy()
    done, visiting = set(), set()

    def visit(i):
        if i in done:
            return
        if i in visiting:
            raise ValueError("backhaul dependency cycle")
        visiting.add(i)
        if i in parents:
            parent = parents[i]
            visit(parent)
            result[i] |= result[parent]
        visiting.remove(i)
        done.add(i)

    for child in parents:
        visit(child)
    note("backhaul", "INFERRED", PROVENANCE.get("backhaul", {}).get("source", "optional mast parent topology"),
         f"{len(parents)} declared links; dependency assumptions are not independently validated")
    return result


def simulate(seg, p_seg, onset_h, masts, feeders):
    """Monte Carlo over storm outcomes.

    Returns mast_down: bool array (n_masts, n_sims, n_steps) - mast is off air at that time step,
    plus per-mast summary columns.
    """
    r = rng(3)
    N, T = config.N_SIMULATIONS, np.arange(0, config.HORIZON_H + 1e-9, config.STEP_H)
    S = len(seg)
    correlation = getattr(config, "STORM_FAILURE_CORRELATION", 0.0)
    spatial = getattr(config, "STORM_SPATIAL_CORRELATION", 0.0)
    cells = storm_cells(seg) if spatial and hasattr(seg, "geometry") else None
    fail = _segment_failures(p_seg, N, r, correlation, cells, spatial)
    note("storm_correlation", "SIMULATED", "shared storm-severity factor + storm-cell field",
         f"latent correlation {correlation:g} area-wide + {spatial:g} within "
         f"{config.STORM_CELL_M / 1000:g} km cells; assumed, not estimated from joint outage observations")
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
    loss_run = np.full((M, N), np.inf)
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
        loss_run[m] = np.where(lost, t_loss, np.inf)
        on_air_gap = lost & (t_rest > t_silent)
        down[m] = on_air_gap[:, None] & (T[None, :] >= t_silent[:, None]) & (T[None, :] < t_rest[:, None])
        p_grid_loss[m] = lost.mean()
        if on_air_gap.any():
            deadline[m] = np.median(t_silent[on_air_gap])
    local_down = down
    down = apply_backhaul_dependencies(local_down, masts)
    masts = masts.copy()
    masts.attrs["battery_run_h"] = batt_run
    masts.attrs["grid_loss_run_h"] = loss_run
    if "backhaul_parent" in masts and down is not local_down:
        masts.attrs["local_mast_down"] = local_down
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
        exp_hours[v] = np.trapezoid(silent.astype(float), x=T, axis=1).mean()
        p_any36[v] = silent[:, T <= 36].any(1).mean()
    return p_series, p12, p24, med_start, exp_hours, p_any36


def apply_plan(down, T, masts, routes):
    """Mast-down array with the dispatch plan applied.

    A served mast stays on air from the crew's arrival (arrive_h, set-up included) to the end of the
    horizon: generator until grid restoration, grid after it. Assumption: fuel lasts the horizon.
    Arriving before the battery runs out prevents the outage; arriving late shortens it.
    """
    down_plan = masts.attrs.get("local_mast_down", down).copy()
    if routes is None or not len(routes):
        return apply_backhaul_dependencies(down_plan, masts)
    pos = {mid: i for i, mid in enumerate(masts["mast_id"])}
    for mid, arrive in zip(routes["mast_id"], routes["arrive_h"]):
        down_plan[pos[mid]][:, T >= arrive] = False
    return apply_backhaul_dependencies(down_plan, masts)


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


def headline_intervals(villages, covers, down, down_plan, T):
    """Conditional simulation percentiles, not parameter-uncertainty intervals."""
    T = np.asarray(T)
    hourly = np.searchsorted(T, np.arange(37))
    within = T <= 36
    n = down.shape[1]
    baseline = np.zeros((n, 37), dtype=float)
    planned = np.zeros((n, 37), dtype=float)
    kept = np.zeros(n, dtype=float)
    for i, population in enumerate(villages["population"]):
        mast_idx = np.flatnonzero(covers[i])
        if not len(mast_idx):
            continue
        silent = down[mast_idx].all(axis=0)
        silent_plan = down_plan[mast_idx].all(axis=0)
        baseline += population * silent[:, hourly]
        planned += population * silent_plan[:, hourly]
        kept += population * (silent[:, within].any(axis=1) & ~silent_plan[:, within].any(axis=1))

    def quantiles(values):
        return {f"p{q}": round(float(np.percentile(values, q)), 1) for q in (10, 50, 90)}

    return {"kind": "conditional_monte_carlo_percentiles",
            "note": "Conditional on fixed model parameters; per-run peaks are not the peak of the mean series.",
            "peak_no_plan": quantiles(baseline.max(axis=1)),
            "peak_plan": quantiles(planned.max(axis=1)),
            "people_hours_avoided_0_36": quantiles(np.trapezoid(baseline - planned, dx=1, axis=1)),
            "people_kept_connected": quantiles(kept)}


def village_silence(villages, masts, down, T, facilities=None):
    """A village loses 112 when every mast (any operator) covering it is off air.
    (In the EU a 112 call can use any operator's network, so redundancy across operators counts.)"""
    vxy = np.c_[villages.geometry.x, villages.geometry.y]
    from blackout import masts as wp03  # WP03 coverage model; radius rule if it returns None
    covers = wp03.coverage_matrix(villages, masts)
    if covers is None:
        covers = np.zeros((len(villages), len(masts)), dtype=bool)
        if len(villages) and len(masts):  # radius query instead of a dense distance matrix
            tree = cKDTree(vxy)
            for m, (x, y, r) in enumerate(zip(masts.geometry.x, masts.geometry.y, masts["coverage_m"])):
                covers[tree.query_ball_point((x, y), float(r)), m] = True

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
