"""WP06 - calibration and plan-effect audit.

Re-runs the existing model (blackout.model / blackout.dispatch, unchanged) and measures how the
dispatch-plan headline ("peak people without 112, no plan -> plan") moves under realistic
assumptions: limited fuel, fewer generators per crew, slower roads, later mobilisation and
generator failures. Also sweeps the risk intercept (share of masts off air at peak).

    python -m blackout.calibrate              # real data in config.RAW (or $CASSINI_RAW)
    python -m blackout.calibrate --quick      # fewer variants

Writes data/processed/calibration.json (contract C06) and validation/plan_audit.csv.
Nothing in model.py / dispatch.py is modified: module constants are overridden only for the
duration of one variant and restored afterwards.
"""
from __future__ import annotations

import argparse
import contextlib
import csv
import json
import os
import sys
from dataclasses import dataclass, asdict, field
from pathlib import Path

import numpy as np

import config

# --- WP06 constants (WP00 may move them to config.py) -------------------------------------------
REALISTIC_FUEL_H = 12.0      # portable genset tank at load, without a refuel round (assumption)
REALISTIC_MOBILISE_H = 2.0   # crews leave the depot once the gust front has passed (assumption)
REALISTIC_TRAVEL_MULT = 1.5  # storm debris on roads that are not fully blocked (assumption)
REALISTIC_GEN_FAIL = 0.2     # genset fails to start / is stolen / wrong connector (assumption)
INTERCEPT_RANGE = (-6.0, -5.5, -5.0, -4.75, -4.5)
SHARE_BOUNDS = (0.05, 0.30)  # plausible peak share of masts off air (national ~13 %, LRT)


@dataclass
class Variant:
    name: str
    fuel_h: float = field(default_factory=lambda: float(config.PLAN_FUEL_H))
    gen_fail: float = field(default_factory=lambda: config.PLAN_GEN_FAIL)
    jobs_per_crew: int = 3              # generators a crew can drop (dispatch.MAX_JOBS_PER_CREW)
    crews_per_depot: int = field(default_factory=lambda: config.CREWS_PER_DEPOT)
    mobilise_h: float = field(default_factory=lambda: config.MOBILISE_H)
    travel_mult: float = field(default_factory=lambda: config.PLAN_TRAVEL_MULT)
    setup_h: float = field(default_factory=lambda: config.SETUP_H)
    refuel: bool = field(default_factory=lambda: config.PLAN_REFUEL)
    note: str = ""
    extra: dict = field(default_factory=dict)


def variants(quick: bool = False) -> list[Variant]:
    v = [
        Variant("baseline (as shipped)", fuel_h=__import__("run_pipeline").fuel_runtime(), note="reproduces run_pipeline.py"),
        Variant("fuel 24 h", fuel_h=24),
        Variant("fuel 12 h", fuel_h=12),
        Variant("fuel 8 h", fuel_h=8),
        Variant("1 generator per crew", jobs_per_crew=1),
        Variant("2 crews per depot", crews_per_depot=2),
        Variant("mobilise 2 h", mobilise_h=2.0),
        Variant("mobilise 4 h (after the gust front)", mobilise_h=4.0),
        Variant("travel x1.5", travel_mult=1.5),
        Variant("generator failure 20 %", gen_fail=0.2),
        Variant("generator failure 50 %", gen_fail=0.5),
        Variant("realistic: 3 gens/crew, fuel 24 h, mob 2 h, travel x1.5, fail 10 %",
                fuel_h=24, mobilise_h=2.0, travel_mult=1.5, gen_fail=0.1),
        Variant("realistic: 3 gens/crew, fuel 12 h, mob 2 h, travel x1.5, fail 20 %",
                fuel_h=REALISTIC_FUEL_H, mobilise_h=REALISTIC_MOBILISE_H,
                travel_mult=REALISTIC_TRAVEL_MULT, gen_fail=REALISTIC_GEN_FAIL),
        Variant("realistic + refuel round: 3 gens/crew, mob 2 h, travel x1.5, fail 20 %",
                mobilise_h=REALISTIC_MOBILISE_H, travel_mult=REALISTIC_TRAVEL_MULT,
                gen_fail=REALISTIC_GEN_FAIL, refuel=True,
                note="refuel visits consume crew travel and setup time"),
        Variant("conservative: 1 gen/crew, fuel 12 h, mob 2 h, travel x1.5, fail 20 %",
                jobs_per_crew=1, fuel_h=12, mobilise_h=2.0, travel_mult=1.5, gen_fail=0.2),
        Variant("conservative: 1 gen/crew, fuel 8 h, mob 2 h, travel x1.5, fail 50 %",
                jobs_per_crew=1, fuel_h=8, mobilise_h=2.0, travel_mult=1.5, gen_fail=0.5),
    ]
    keep = ('baseline', 'fuel 12', '1 generator', 'realistic')
    return [x for x in v if x.name.startswith(keep)] if quick else v


# --- plan application --------------------------------------------------------------------------
def silent_window(down_m: np.ndarray, T: np.ndarray):
    """Per simulation: (t_silent, t_end) of the single contiguous off-air interval of one mast.
    model.simulate produces at most one interval per mast and simulation. NaN where never off air."""
    any_ = down_m.any(1)
    first = down_m.argmax(1)
    last = down_m.shape[1] - 1 - down_m[:, ::-1].argmax(1)
    t0 = np.where(any_, T[first], np.nan)
    step = T[1] - T[0] if len(T) > 1 else config.STEP_H
    t1 = np.where(any_, T[last] + step, np.nan)
    return t0, t1


def apply_plan_realistic(down, T, masts, routes, fuel_h=float("inf"), gen_fail=0.0, seed=None, refuel_visits=None):
    """Like model.apply_plan, but the generator runs out of fuel and may fail.

    Generator connected at arrival a. It only burns fuel while the grid is down; the grid loss time
    is t_silent - battery_h. Fuel starts at g = max(a, t_silent - battery_h); the mast is on air from
    a until g + fuel_h; supplied refuel visits add further fuel windows. The battery tail after the
    generator stops is ignored. A failed generator (prob gen_fail, per mast and simulation) changes nothing.
    With fuel_h = inf and gen_fail = 0 this is identical to model.apply_plan.
    """
    from blackout.model import apply_backhaul_dependencies
    local_down = masts.attrs.get("local_mast_down", down)
    out = local_down.copy()
    if routes is None or not len(routes):
        return apply_backhaul_dependencies(out, masts)
    r = np.random.default_rng(config.SEED + 606 if seed is None else seed)
    pos = {mid: i for i, mid in enumerate(masts["mast_id"])}
    batt = masts["battery_h"].values
    N = down.shape[1]
    for mid, a in zip(routes["mast_id"], routes["arrive_h"]):
        m = pos[mid]
        ok = r.random(N) >= gen_fail
        if np.isinf(fuel_h):
            end = np.full(N, np.inf)
        else:
            grid_loss = masts.attrs.get("grid_loss_run_h")
            if grid_loss is not None:
                g = np.maximum(a, grid_loss[m])
            else:
                t0, _ = silent_window(local_down[m], T)
                battery = masts.attrs.get("battery_run_h")
                g = np.maximum(a, np.nan_to_num(t0, nan=np.inf) - (battery[m] if battery is not None else batt[m]))
            end = g + fuel_h
        covered = ok[:, None] & (T[None, :] >= a) & (T[None, :] < end[:, None])
        for visit in (refuel_visits or {}).get(mid, []):
            covered |= ok[:, None] & (T[None, :] >= visit) & (T[None, :] < visit + fuel_h)
        out[m] &= ~covered
    return apply_backhaul_dependencies(out, masts)


def headline(vill, covers, down, down_plan, T) -> dict:
    """The numbers run_pipeline.py puts in meta.json, from model.plan_effect."""
    from blackout import model
    p_plan, _, any_np, any_p = model.plan_effect(vill, covers, down, down_plan, T)
    pop = vill["population"].values
    series = np.array(vill["p_series"].tolist())
    no_plan = (series * pop[:, None]).sum(0)
    with_plan = (p_plan * pop[:, None]).sum(0)
    return {"peak_no_plan": float(no_plan.max()), "peak_plan": float(with_plan.max()),
            "peak_hour_no_plan": int(no_plan.argmax()), "peak_hour_plan": int(with_plan.argmax()),
            "people_hours_avoided_0_36": float(np.trapezoid(no_plan - with_plan, dx=1)),
            "people_kept_connected": float((pop * (any_np - any_p)).sum()),
            "series_no_plan": no_plan.round(1).tolist(), "series_plan": with_plan.round(1).tolist()}


def peak_mast_share(down) -> float:
    """Peak (over time) expected share of masts off air."""
    return float(down.mean(axis=(0, 1)).max())


# --- state from real data ----------------------------------------------------------------------
def _redirect_raw(raw: str | None):
    raw = raw or os.environ.get("CASSINI_RAW")
    if raw:
        config.RAW = Path(raw)


def build_state(raw: str | None = None) -> dict:
    """Run the pipeline up to the dispatch input (same calls as run_pipeline.py)."""
    _redirect_raw(raw)
    import run_pipeline
    from blackout import sources as src, dispatch
    run_pipeline.apply_calibration()
    state = run_pipeline.build_model_state()
    G = src.load_roads_graph()
    block = dispatch.blocked_edges(G, state["seg"], state["p_seg"], src._osm("forest"), state["ch"])
    fac, vill = state["fac"], state["vill"]
    depots = fac[fac["amenity"] == "fire_station"] if fac is not None and "amenity" in fac else None
    if depots is None or not len(depots):
        depots = vill[vill["place"] == "town"].assign(name=lambda d: d["name"] + " (depot)")
    state.update(G=G, block=block, depots=depots)
    return state



@contextlib.contextmanager
def _overrides(v: Variant):
    from blackout import dispatch
    saved = (dispatch.MAX_JOBS_PER_CREW, dispatch.MOBILISE_H, config.CREWS_PER_DEPOT, config.SETUP_H)
    dispatch.MAX_JOBS_PER_CREW, dispatch.MOBILISE_H = v.jobs_per_crew, v.mobilise_h
    config.CREWS_PER_DEPOT, config.SETUP_H = v.crews_per_depot, v.setup_h
    try:
        yield
    finally:
        dispatch.MAX_JOBS_PER_CREW, dispatch.MOBILISE_H, config.CREWS_PER_DEPOT, config.SETUP_H = saved


def scale_travel_time(G, mult):
    if mult == 1.0:
        return G
    H = G.copy()
    for _, _, d in H.edges(data=True):
        if "travel_time" in d:
            d["travel_time"] = float(d["travel_time"]) * mult
    return H


def run_variant(state: dict, v: Variant) -> dict:
    from blackout import dispatch
    s = state
    with _overrides(v):
        G_plan = scale_travel_time(s["G"], v.travel_mult)
        routes, crews = dispatch.dispatch(G_plan, s["masts"], s["vill"],
                                          s["covers"], s["depots"], s["block"], down=s["down"], T=s["T"])
        eff = routes
        if len(routes) and config.PLAN_EXCLUDE_UNVERIFIED_CREWS:
            eff = routes[routes["osnma"].astype(str).str.startswith("AUTHENTICATED")]
        visits = {}
        if v.refuel:
            H = G_plan.copy()
            H.remove_edges_from(s["block"])
            visits, _ = dispatch.schedule_refuels(H, eff, crews, s["masts"], v.fuel_h, float(s["T"][-1]))
    down_plan = apply_plan_realistic(s["down"], s["T"], s["masts"], eff, v.fuel_h, v.gen_fail, refuel_visits=visits)
    h = headline(s["vill"], s["covers"], s["down"], down_plan, s["T"])
    arr = routes["arrive_h"].astype(float) if len(routes) else np.array([])
    h.update(variant=v.name, masts_served=int(len(routes)), crews=int(len(crews)),
             late=int((~routes["on_time"].astype(bool)).sum()) if len(routes) else 0,
             arrive_min_h=float(np.min(arr)) if len(arr) else float("nan"),
             arrive_max_h=float(np.max(arr)) if len(arr) else float("nan"),
             prevented_share=_prevented_share(s["down"], s["T"], s["masts"], routes),
             params={k: val for k, val in asdict(v).items() if k not in ("name", "note", "extra")})
    return h


def _prevented_share(down, T, masts, routes) -> float:
    """Of the (served mast, simulation) pairs that go off air, the share where the crew arrives
    before the battery runs out - checks per-simulation arrival vs the median deadline used to plan."""
    if not len(routes):
        return 0.0
    pos = {mid: i for i, mid in enumerate(masts["mast_id"])}
    hit = tot = 0
    for mid, a in zip(routes["mast_id"], routes["arrive_h"]):
        t0, _ = silent_window(down[pos[mid]], T)
        ok = ~np.isnan(t0)
        tot += ok.sum()
        hit += (t0[ok] >= a).sum()
    return float(hit / tot) if tot else 0.0


def verify_baseline(state: dict) -> dict:
    """Independent checks of model.apply_plan / plan_effect on the real state."""
    from blackout import model, dispatch
    s = state
    T, down = s["T"], s["down"]
    routes, _ = dispatch.dispatch(s["G"], s["masts"], s["vill"], s["covers"], s["depots"], s["block"])
    ref = model.apply_plan(down, T, s["masts"], routes)
    mine = apply_plan_realistic(down, T, s["masts"], routes)
    hours = np.arange(0, 37)
    idx = np.searchsorted(T, hours)
    # brute-force village series: P(all covering masts down), population weighted
    pop = s["vill"]["population"].values
    brute = np.zeros(len(hours))
    for v in range(len(pop)):
        ms = np.where(s["covers"][v])[0]
        if len(ms):
            brute += pop[v] * down[ms][:, :, idx].all(0).mean(0)
    series = (np.array(s["vill"]["p_series"].tolist()) * pop[:, None]).sum(0)
    # one interval per mast and simulation (needed by apply_plan_realistic)
    n_runs = (np.diff(down.astype(np.int8), axis=2) == 1).sum(2) + down[:, :, 0]
    # out-of-sample: the plan was chosen on the same 300 simulations it is scored on; re-score it
    # on 300 fresh storm outcomes (different seed, same inputs and batteries)
    saved = config.SEED
    try:
        config.SEED = saved + 1000
        T2, down2, _ = model.simulate(s["seg"], s["p_seg"], s["onset"], s["masts"], s["feeders"])
        vill2, _ = model.village_silence(s["villages"], s["masts"], down2, T2, s["fac"])
    finally:
        config.SEED = saved
    oos = headline(vill2, s["covers"], down2, model.apply_plan(down2, T2, s["masts"], routes), T2)
    ins = headline(s["vill"], s["covers"], down, ref, T)
    spoofed = routes[routes["osnma"].astype(str).str.startswith("FAILED")] if len(routes) else routes
    return {"apply_plan_identical_to_mine": bool((ref == mine).all()),
            "in_sample_peak": [round(ins["peak_no_plan"]), round(ins["peak_plan"])],
            "out_of_sample_peak": [round(oos["peak_no_plan"]), round(oos["peak_plan"])],
            "legs_by_osnma_failed_crew": int(len(spoofed)),
            "masts_synthetic_feeder": int((~s["masts"]["feeder_mapped"]).sum()),
            "hour_index_exact": bool(np.allclose(T[idx], hours)),
            # p_series is rounded to 0.01 in model.village_silence -> small differences expected
            "series_vs_bruteforce_max_abs_people": round(float(np.abs(series - brute).max()), 1),
            "peak_unrounded": round(float(brute.max()), 1),
            "max_intervals_per_mast_sim": int(n_runs.max()),
            "served_masts": int(len(routes)),
            "masts_total": int(len(s["masts"])),
            "masts_ever_off_air": int((down.any(2).any(1)).sum()),
            "villages_peak_contributing": int(((np.array(s["vill"]["p_series"].tolist())
                                                .max(1)) > 0).sum()),
            "uncovered_people": int(pop[s["covers"].sum(1) == 0].sum()),
            "people_total": int(pop.sum())}


def intercept_sweep(state: dict, intercepts=INTERCEPT_RANGE) -> list[dict]:
    from blackout import model
    s = state
    out = []
    saved = config.RISK_INTERCEPT
    try:
        for b in intercepts:
            config.RISK_INTERCEPT = b
            p = model.line_risk(s["seg"], s["forest"], s["gust"], s["soil"], s["elev"], s["s1_damage"])
            T, down, _ = model.simulate(s["seg"], p, s["onset"], s["masts"], s["feeders"])
            vill, _ = model.village_silence(s["villages"], s["masts"], down, T, s["fac"])
            pop = vill["population"].values
            peak = float((np.array(vill["p_series"].tolist()) * pop[:, None]).sum(0).max())
            out.append({"intercept": b, "peak_mast_share": round(peak_mast_share(down), 3),
                        "peak_people_no_plan": round(peak), "mean_p_seg": round(float(p.mean()), 4)})
    finally:
        config.RISK_INTERCEPT = saved
    return out


# --- outputs -----------------------------------------------------------------------------------
def calibration_json(rows: list[dict], checks: dict, sweep: list[dict]) -> dict:
    by = {r["variant"]: r for r in rows}
    base = rows[0]
    real = next((r for r in rows if r["variant"].startswith("realistic + refuel")), base)
    norefuel = next((r for r in rows if r["variant"].startswith("realistic: 3 gens/crew, fuel 12")), base)
    plan_vals = [r["peak_plan"] for r in rows]
    return {
        "version": 1,
        # FUEL_H: proposed default for the plan-effect run (was an implicit 36 h / infinite).
        # Plan-effect defaults proposed by WP06 (see docs/VALIDATION.md). FUEL_H applies only if the
        # crew does NOT do a refuel round; REFUEL true means the crew circles its masts (fuel not binding).
        "params": {"RISK_INTERCEPT": min(sweep, key=lambda x: abs(x["peak_mast_share"] - 0.13))["intercept"],
                   "FUEL_H": config.PLAN_FUEL_H, "REFUEL": config.PLAN_REFUEL,
                   "MOBILISE_H": config.MOBILISE_H, "TRAVEL_MULT": config.PLAN_TRAVEL_MULT,
                   "GEN_FAIL": config.PLAN_GEN_FAIL},
        "fit_note": "Closest swept district mast share to an approximate 13% national proxy; not a local validation. Metrics below describe the pre-fit baseline and variants, not a re-run at the fitted intercept.",
        "metrics": {
            "peak_people_no_plan": round(base["peak_no_plan"]),
            "peak_people_plan_as_shipped": round(base["peak_plan"]),
            "peak_people_plan_realistic": round(real["peak_plan"]),
            "peak_people_plan_range": [round(min(plan_vals)), round(max(plan_vals))],
            "peak_people_plan_realistic_no_refuel": round(norefuel["peak_plan"]),
            "people_hours_avoided_realistic": round(real["people_hours_avoided_0_36"]),
            "people_kept_connected_realistic": round(real["people_kept_connected"]),
            "peak_mast_share": {str(x["intercept"]): x["peak_mast_share"] for x in sweep},
            "checks": checks,
            "variants": {k: {"peak_plan": round(v["peak_plan"]),
                             "people_hours_avoided": round(v["people_hours_avoided_0_36"]),
                             "masts_served": v["masts_served"]} for k, v in by.items()},
        },
        "evidence": [
            {"claim": "~800 of ~6,000 base stations off air nationally after the 22 Aug 2026 storm "
                      "(intercept calibration target, ~13 %)",
             "url": "https://www.lrt.lt/en/news-in-english/19/3035169/lithuania-s-storm-exposed-a-weak-link-how-resilient-is-the-mobile-network"},
        ],
    }


def main(argv=None):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--raw", help="data/raw directory (default config.RAW or $CASSINI_RAW)")
    ap.add_argument("--quick", action="store_true")
    ap.add_argument("--out", default=str(config.PROCESSED / "calibration.json"))
    ap.add_argument("--csv", default=str(config.ROOT / "validation" / "plan_audit.csv"))
    a = ap.parse_args(argv)
    from blackout.sources import note
    state = build_state(a.raw)
    print("Checks:")
    checks = verify_baseline(state)
    for k, v in checks.items():
        print(f"  {k}: {v}")
    print("Intercept sweep:")
    sweep = intercept_sweep(state)
    for x in sweep:
        print(f"  {x}")
    print("Plan variants:")
    rows = []
    for v in variants(a.quick):
        r = run_variant(state, v)
        rows.append(r)
        print(f"  {r['peak_no_plan']:6.0f} -> {r['peak_plan']:6.0f} | ph avoided "
              f"{r['people_hours_avoided_0_36']:7.0f} | kept {r['people_kept_connected']:6.0f} | "
              f"served {r['masts_served']:2d} late {r['late']:2d} | arr {r['arrive_min_h']:.1f}-"
              f"{r['arrive_max_h']:.1f} h | prevented {r['prevented_share']:.2f} | {r['variant']}")
    Path(a.csv).parent.mkdir(parents=True, exist_ok=True)
    cols = ["variant", "peak_no_plan", "peak_plan", "peak_hour_plan", "people_hours_avoided_0_36",
            "people_kept_connected", "masts_served", "late", "arrive_min_h", "arrive_max_h",
            "prevented_share"]
    with open(a.csv, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(cols)
        for r in rows:
            w.writerow([r[c] if isinstance(r[c], str) else round(float(r[c]), 2) for c in cols])
    cal = calibration_json(rows, checks, sweep)
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(cal, indent=1, ensure_ascii=False), encoding="utf-8")
    note("plan_audit", "INFERRED", "WP06 re-run of the dispatch plan under realistic assumptions",
         f"peak plan {cal['metrics']['peak_people_plan_range']} people (as shipped "
         f"{cal['metrics']['peak_people_plan_as_shipped']})")
    print(f"wrote {a.out} and {a.csv}")
    return cal


if __name__ == "__main__":
    main()
