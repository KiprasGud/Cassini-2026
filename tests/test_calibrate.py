"""WP06 sanity tests: model monotonicity, intercept range, determinism, plan-effect audit.

Fixture tests/fixtures/wp06/scenario.json is a 40-mast sample of the real Varena state
(regenerate with `python -m validation.make_fixture`). No network, no raw data needed.
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd
import geopandas as gpd
import pytest
from shapely.geometry import LineString

import config
from blackout import model, calibrate

FIX = Path(__file__).parent / "fixtures" / "wp06" / "scenario.json"


def test_backtest_uses_only_explicit_sourced_mobile_observations():
    from validation.backtest import evaluate
    rows = [
        {"village_id": "a", "observed_silence": "1", "evidence_type": "mobile_silence", "source_url": "https://example.org/a", "observed_rank": "1"},
        {"village_id": "b", "observed_silence": "0", "evidence_type": "mobile_silence", "source_url": "https://example.org/b", "observed_rank": "2"},
        {"village_id": "c", "observed_silence": "1", "evidence_type": "mobile_silence", "source_url": "https://example.org/c"},
    ]
    result = evaluate(rows, {"a": 0.9, "b": 0.7, "c": 0.1})
    assert (result["tp"], result["fp"], result["fn"], result["tn"]) == (1, 1, 1, 0)
    assert result["precision"] == result["recall"] == 0.5
    assert result["rank_correlation"] == pytest.approx(1.0)
    with pytest.raises(ValueError, match="power outages"):
        evaluate([{**rows[0], "evidence_type": "power_outage"}], {"a": 0.9})
    with pytest.raises(ValueError, match="source URL"):
        evaluate([{**rows[0], "source_url": ""}], {"a": 0.9})


@pytest.fixture(scope="module")
def sc():
    d = json.loads(FIX.read_text(encoding="utf-8"))
    s = d["segments"]
    seg = gpd.GeoDataFrame({"vclass": s["vclass"]},
                           geometry=[LineString([(0, 0), (L, 0)]) for L in s["length_m"]],
                           crs=config.METRIC_CRS)
    masts = pd.DataFrame({"mast_id": d["masts"]["mast_id"], "battery_h": d["masts"]["battery_h"]})
    arr = {k: np.array(s[k], float) for k in ("forest", "gust", "soil", "elev", "onset")}
    return dict(seg=seg, masts=masts, feeders=d["masts"]["feeders"], **arr,
                pop=np.array(d["villages"]["population"]),
                covers=np.array(d["villages"]["covers"], bool))


def _seg(n, length=1000.0, vclass="MV"):
    return gpd.GeoDataFrame({"vclass": [vclass] * n},
                            geometry=[LineString([(0, 0), (length, 0)])] * n, crs=config.METRIC_CRS)


def _run(sc, intercept=None):
    saved = config.RISK_INTERCEPT
    if intercept is not None:
        config.RISK_INTERCEPT = intercept
    try:
        p = model.line_risk(sc["seg"], sc["forest"], sc["gust"], sc["soil"], sc["elev"])
        return (p,) + model.simulate(sc["seg"], p, sc["onset"], sc["masts"], sc["feeders"])
    finally:
        config.RISK_INTERCEPT = saved


def _vill(sc, down, T):
    v = pd.DataFrame({"population": sc["pop"]})
    ps = model._silence_stats(down, sc["covers"], T)[0]
    return v.assign(p_series=[list(x) for x in ps])


# --- monotonicity --------------------------------------------------------------------------------
def test_more_forest_raises_p_fail():
    f = np.linspace(0, 1, 11)
    p = model.line_risk(_seg(11), f, np.full(11, 28.0), np.zeros(11), np.zeros(11))
    assert (np.diff(p) > 0).all()


def test_more_gust_raises_p_fail():
    g = np.linspace(15, 40, 11)
    p = model.line_risk(_seg(11), np.full(11, 0.5), g, np.zeros(11), np.zeros(11))
    assert (np.diff(p) >= 0).all() and p[-1] > p[0]


def test_transmission_less_exposed_than_distribution():
    x = np.ones(1)
    p_mv = model.line_risk(_seg(1, vclass="MV"), x, x * 30, x * 0, x * 0)
    p_hv = model.line_risk(_seg(1, vclass="HV"), x, x * 30, x * 0, x * 0)
    assert p_hv < p_mv


def test_higher_intercept_more_masts_off_air(sc):
    shares = [calibrate.peak_mast_share(_run(sc, b)[2]) for b in calibrate.INTERCEPT_RANGE]
    assert shares == sorted(shares) and shares[-1] > shares[0]


# --- calibration range -----------------------------------------------------------------------------
@pytest.mark.parametrize("b", calibrate.INTERCEPT_RANGE)
def test_peak_mast_share_plausible(sc, b):
    lo, hi = calibrate.SHARE_BOUNDS
    share = calibrate.peak_mast_share(_run(sc, b)[2])
    assert lo <= share <= hi, share


# --- determinism -----------------------------------------------------------------------------------
def test_simulation_deterministic(sc):
    a, b = _run(sc), _run(sc)
    assert np.array_equal(a[2], b[2])
    assert a[3]["deadline_h"].equals(b[3]["deadline_h"])


# --- plan-effect audit -----------------------------------------------------------------------------
@pytest.fixture(scope="module")
def planned(sc):
    _, T, down, masts = _run(sc)
    served = masts.dropna(subset=["deadline_h"]).sort_values("deadline_h").head(8)
    routes = pd.DataFrame({"mast_id": served["mast_id"],
                           "arrive_h": np.linspace(1.5, 5.0, len(served))})
    return T, down, masts, routes


def test_one_off_air_interval_per_mast_and_sim(planned):
    _, down, _, _ = planned
    starts = (np.diff(down.astype(np.int8), axis=2) == 1).sum(2) + down[:, :, 0]
    assert starts.max() <= 1


def test_infinite_fuel_matches_model_apply_plan(planned):
    T, down, masts, routes = planned
    assert np.array_equal(model.apply_plan(down, T, masts, routes),
                          calibrate.apply_plan_realistic(down, T, masts, routes))


def test_failed_generators_change_nothing(planned):
    T, down, masts, routes = planned
    assert np.array_equal(calibrate.apply_plan_realistic(down, T, masts, routes, gen_fail=1.0), down)


def test_less_fuel_more_silence(planned):
    T, down, masts, routes = planned
    tot = [calibrate.apply_plan_realistic(down, T, masts, routes, fuel_h=f).sum()
           for f in (np.inf, 24, 12, 8, 0)]
    assert tot == sorted(tot)
    assert tot[-1] == down.sum()          # zero fuel = no plan


def test_plan_only_removes_silence_and_headline(sc, planned):
    T, down, masts, routes = planned
    v = _vill(sc, down, T)
    h0 = calibrate.headline(v, sc["covers"], down, model.apply_plan(down, T, masts, routes), T)
    h12 = calibrate.headline(v, sc["covers"], down,
                             calibrate.apply_plan_realistic(down, T, masts, routes, fuel_h=12), T)
    assert h0["peak_plan"] <= h12["peak_plan"] <= h0["peak_no_plan"] + 1e-9
    assert h0["people_hours_avoided_0_36"] >= h12["people_hours_avoided_0_36"] >= 0


def test_silent_window():
    T = np.arange(0, 5.01, 0.5)
    d = np.zeros((2, len(T)), bool)
    d[0, 2:5] = True
    t0, t1 = calibrate.silent_window(d, T)
    assert t0[0] == 1.0 and t1[0] == 2.5 and np.isnan(t0[1])


def test_fuel_uses_exact_per_run_grid_loss():
    import geopandas as gpd
    import pandas as pd
    T = np.arange(12)
    down = np.ones((1, 2, 12), dtype=bool)
    masts = gpd.GeoDataFrame({"mast_id": ["M1"], "battery_h": [5.]})
    masts.attrs["grid_loss_run_h"] = np.array([[1., 4.]])
    result = calibrate.apply_plan_realistic(down, T, masts,
        pd.DataFrame({"mast_id": ["M1"], "arrive_h": [0.]}), fuel_h=4.)
    assert result[0, 0, 6] and not result[0, 1, 6]


def test_calibration_json_schema():
    row = dict(variant="baseline (as shipped)", peak_no_plan=100.0, peak_plan=10.0,
               people_hours_avoided_0_36=50.0, people_kept_connected=5.0, masts_served=3)
    cal = calibrate.calibration_json([row], {"ok": True}, [{"intercept": -5.5, "peak_mast_share": 0.13}])
    assert cal["version"] == 1 and {"params", "metrics", "evidence"} <= set(cal)
    assert cal["params"]["RISK_INTERCEPT"] == -5.5
    assert "proxy" in cal["fit_note"]
    json.dumps(cal)
