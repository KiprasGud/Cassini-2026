"""WP00 core model on hand-made inputs: line risk, Monte Carlo, village silence, plan effect."""
import numpy as np
import pandas as pd
import geopandas as gpd
import pytest
from hypothesis import given, settings, strategies as st
from shapely.geometry import LineString, Point

import config
from blackout import calibrate, model

CRS = config.METRIC_CRS


def _segs(classes, length=1000.0):
    """Horizontal segments side by side along y=0, one per voltage class."""
    geoms = [LineString([(i * 1000.0, 0.0), (i * 1000.0 + length, 0.0)]) for i in range(len(classes))]
    return gpd.GeoDataFrame({"seg_id": range(len(classes)), "vclass": classes}, geometry=geoms, crs=CRS)


def _masts(xy, coverage=5000.0, **cols):
    df = {"mast_id": [f"M{i + 1}" for i in range(len(xy))], "operator": "unknown",
          "coverage_m": float(coverage)}
    df.update(cols)
    return gpd.GeoDataFrame(df, geometry=[Point(x, y) for x, y in xy], crs=CRS)


def _villages(xy, pop=None):
    n = len(xy)
    return gpd.GeoDataFrame({"village_id": [f"V{i + 1}" for i in range(n)],
                             "name": [f"v{i + 1}" for i in range(n)], "place": "village",
                             "population": pop if pop is not None else [100] * n},
                            geometry=[Point(x, y) for x, y in xy], crs=CRS)


def _T():
    return np.arange(0, config.HORIZON_H + 1e-9, config.STEP_H)


# --------------------------------------------------------------------------- line_risk
def _risk(n, vclass="LV/MV", forest=0.5, gust=28.0, soil=0.0, elev=0.0, s1=None, length=1000.0):
    seg = _segs([vclass] * n, length=length)
    f = np.broadcast_to(np.asarray(forest, float), (n,)).copy()
    g = np.broadcast_to(np.asarray(gust, float), (n,)).copy()
    return model.line_risk(seg, f, g, np.full(n, soil), np.full(n, elev), s1)


def test_line_risk_monotone_in_forest():
    p = _risk(6, forest=np.linspace(0, 1, 6))
    assert (np.diff(p) > 0).all()
    assert ((p >= 0) & (p <= 0.95)).all()


def test_line_risk_monotone_in_gust():
    p = _risk(6, gust=np.linspace(10, 35, 6))
    assert (np.diff(p) > 0).all()


def test_full_window_silence_is_exact_duration():
    T = np.arange(0, 48.5, 0.5)
    down = np.ones((1, 2, len(T)), dtype=bool)
    result = model._silence_stats(down, np.array([[True]]), T)
    assert result[4][0] == 48.0


def test_parameterized_forest_slope(monkeypatch):
    monkeypatch.setattr(config, "B_FOREST", 0.0)
    before = _risk(1, forest=1)[0]
    monkeypatch.setattr(config, "B_FOREST", 3.0)
    assert _risk(1, forest=1)[0] > before


@given(st.floats(min_value=-20, max_value=80, allow_nan=False, allow_infinity=False),
       st.floats(min_value=0, max_value=40, allow_nan=False, allow_infinity=False))
@settings(max_examples=40, deadline=None)
def test_line_risk_property_bounds_and_gust(gust, increase):
    p = _risk(2, gust=[gust, gust + increase])
    assert 0 <= p[0] <= p[1] <= 1


def test_feeder_mapping_empty_and_hv_only():
    masts = _masts([(0, 0)])
    mapped, feeders = model.map_masts_to_feeders(masts, _segs([]))
    assert feeders == [[]] and not mapped.feeder_mapped.iloc[0]
    mapped, feeders = model.map_masts_to_feeders(_masts([]), _segs(["HV"]))
    assert len(mapped) == 0 and feeders == []
    mapped, feeders = model.map_masts_to_feeders(masts, _segs(["HV"]), k=1)
    assert feeders == [[0]] and mapped.feeder_mapped.iloc[0]


@given(st.integers(min_value=0, max_value=24), st.integers(min_value=0, max_value=24))
@settings(max_examples=25, deadline=None)
def test_simulation_determinism_battery_and_plan_properties(battery_a, battery_b):
    seg = _segs(["LV/MV"])
    low, high = sorted((battery_a, battery_b))
    masts = _masts([(0, 0)], battery_h=[float(low)], battery_fixed=[True])
    T, down, _ = model.simulate(seg, np.array([0.7]), np.array([1.]), masts, [[0]])
    assert np.array_equal(down, model.simulate(seg, np.array([0.7]), np.array([1.]), masts, [[0]])[1])
    longer = masts.assign(battery_h=float(high))
    other = model.simulate(seg, np.array([0.7]), np.array([1.]), longer, [[0]])[1]
    assert np.all(other <= down)
    plan = model.apply_plan(down, T, masts, pd.DataFrame({"mast_id": ["M1"], "arrive_h": [2.]}))
    assert np.all(plan <= down)


def test_line_risk_hv_factor_and_unknown_class():
    base = _risk(1, "LV/MV")[0]
    assert _risk(1, "HV")[0] == pytest.approx(0.25 * base)
    assert _risk(1, "EHV")[0] == pytest.approx(0.1 * base)
    assert _risk(1, "MV")[0] == pytest.approx(0.9 * base)
    assert _risk(1, "weird")[0] == pytest.approx(0.8 * base)  # fillna(0.8)


def test_line_risk_length_is_split_invariant():
    base = _risk(1)[0]
    assert (1 - _risk(1, length=100.0)[0]) ** 10 == pytest.approx(1 - base)
    assert (1 - _risk(1, length=500.0)[0]) ** 2 == pytest.approx(1 - base)


def test_underground_risk_does_not_depend_on_trees_or_s1():
    np.testing.assert_allclose(_risk(1, "UG", forest=0), _risk(1, "UG", forest=1, s1=np.array([1.])))


def test_cables_and_underground_locations_are_classed_underground():
    from blackout.sources import _voltage_class
    assert _voltage_class({"power": "cable", "voltage": "10000"}) == "UG"
    assert _voltage_class({"power": "line", "location": "underground"}) == "UG"


def test_underground_cable_is_low_risk():
    assert _risk(1, "UG", forest=1.0, gust=35.0)[0] < 0.05


def test_voltage_class_rules():
    from blackout.sources import _voltage_class
    assert _voltage_class({"power": "cable", "voltage": "10000"}) == "UG"
    assert _voltage_class({"power": "line", "location": "underground"}) == "UG"
    assert _voltage_class({"power": "line", "voltage": "400"}) == "LV/MV"
    assert _voltage_class({"power": "line", "voltage": "10000"}) == "MV"
    assert _voltage_class({"power": "line", "voltage": "110000"}) == "HV"
    assert _voltage_class({"power": "line", "voltage": "330000;110000"}) == "EHV"
    assert _voltage_class({"power": "line"}) == "MV?"


def test_untagged_line_takes_parallel_class():
    from blackout.sources import _infer_untagged
    g = gpd.GeoDataFrame({"vclass": ["HV", "MV?", "MV?"]},
                         geometry=[LineString([(0, 0), (1000, 0)]), LineString([(0, 20), (1000, 20)]),
                                   LineString([(0, 5000), (1000, 5000)])], crs=CRS)
    out = _infer_untagged(g)
    assert list(out["vclass"]) == ["HV", "HV", "MV"]
    assert list(out["class_inferred"]) == [False, True, True]


def test_risk_terms_sum_to_logit():
    t = model.risk_terms(np.array([0.5]), np.array([25.0]), np.array([1.0]), np.array([-1.0]))
    z = config.RISK_INTERCEPT + sum(v[0] for v in t.values())
    assert _risk(1, forest=0.5, gust=25.0, soil=1.0, elev=-1.0)[0] == pytest.approx(1 / (1 + np.exp(-z)))


def test_risk_band_brackets_p():
    p = np.array([0.01, 0.1, 0.5])
    lo, hi = model.risk_band(p, 0.3, 0.2)
    assert (lo < p).all() and (hi > p).all()
    lo0, hi0 = model.risk_band(p, 0.0, 0.0)
    np.testing.assert_allclose(lo0, p) and np.testing.assert_allclose(hi0, p)


def test_spatial_storm_field_keeps_marginals():
    from blackout.model import _segment_failures
    p = np.full(40, 0.1)
    cells = np.repeat(np.arange(4), 10)
    f = _segment_failures(p, 20000, np.random.default_rng(1), 0.2, cells, 0.3)
    assert abs(f.mean() - 0.1) < 0.01
    same = np.corrcoef(f[0], f[1])[0, 1]
    other = np.corrcoef(f[0], f[15])[0, 1]
    assert same > other > 0
    with pytest.raises(ValueError):
        _segment_failures(p, 10, np.random.default_rng(1), 0.6, cells, 0.5)


def test_coverage_radius_query_matches_dense_rule():
    vill = _villages([(0, 0), (4000, 0), (9000, 0), (20000, 0)])
    masts = _masts([(0, 0), (8000, 0)], coverage=5000.0)
    T = _T()
    _, covers = model.village_silence(vill, masts, np.zeros((2, 2, len(T)), bool), T)
    d = np.hypot(vill.geometry.x.values[:, None] - masts.geometry.x.values[None],
                 vill.geometry.y.values[:, None] - masts.geometry.y.values[None])
    np.testing.assert_array_equal(covers, d <= 5000.0)


def test_line_risk_s1_override():
    s1 = np.array([0.0, 0.3, 0.31, 0.9])
    p0 = _risk(4, forest=0.0, gust=15.0)
    p = _risk(4, forest=0.0, gust=15.0, s1=s1)
    assert p0.max() < 0.1
    np.testing.assert_allclose(p[:2], p0[:2])           # <= 30 % changed: untouched
    assert (p[2:] == 0.8).all()                         # > 30 %: at least 0.8
    # override never lowers a risk that is already above 0.8
    hi = _risk(2, forest=1.0, gust=100.0, s1=np.array([0.9, 0.0]))
    assert hi[0] == pytest.approx(hi[1]) and (hi <= 1).all()


# --------------------------------------------------------------------------- simulate
@pytest.fixture
def toy(monkeypatch):
    """3 segments, 2 masts: M1 fed by segment 0 (always fails), M2 by segments 1, 2 (never fail)."""
    monkeypatch.setattr(config, "N_SIMULATIONS", 200)
    seg = _segs(["LV/MV", "LV/MV", "MV"])
    p = np.array([1.0, 0.0, 0.0])
    onset = np.array([5.0, 5.0, 5.0])
    masts = _masts([(500, 100), (2000, 100)])
    return seg, p, onset, masts, [[0], [1, 2]]


def test_simulate_shapes_and_no_failing_feeder(toy):
    seg, p, onset, masts, feeders = toy
    T, down, out = model.simulate(seg, p, onset, masts, feeders)
    assert down.shape == (2, config.N_SIMULATIONS, len(T)) and down.dtype == bool
    np.testing.assert_allclose(T, _T())
    assert not down[1].any()                       # no feeder segment can fail -> never off air
    assert out.loc[1, "p_grid_loss"] == 0 and out.loc[1, "p_silent_any"] == 0
    assert np.isnan(out.loc[1, "deadline_h"])
    assert out.loc[0, "p_grid_loss"] == 1.0
    assert 0 < out.loc[0, "p_silent_any"] <= 1
    # one contiguous off-air interval per run, never before grid loss + minimum battery
    t0, t1 = calibrate.silent_window(down[0], T)
    hit = ~np.isnan(t0)
    assert hit.any()
    assert (t0[hit] >= onset[0] + config.BATTERY_H[0] - 1e-9).all()
    assert (down[0].sum(1)[hit] * config.STEP_H == pytest.approx(t1[hit] - t0[hit]))


def test_simulate_battery_drawn_per_run(toy):
    seg, p, onset, masts, feeders = toy
    T, down, out = model.simulate(seg, p, onset, masts, feeders)
    lo, hi = config.BATTERY_H
    assert ((out["battery_h"] >= lo) & (out["battery_h"] <= hi)).all()
    t0, _ = calibrate.silent_window(down[0], T)
    gap = t0[~np.isnan(t0)] - onset[0]            # = onset jitter (0-1 h) + battery of that run
    assert gap.min() >= lo - 1e-9 and gap.max() <= hi + 1.0 + config.STEP_H
    assert np.ptp(gap) > 5, "battery looks fixed per mast, not drawn per run"
    # median over runs: with ~uniform 2-12 h the median is near 7 h, not an extreme single draw
    assert abs(out.loc[0, "battery_h"] - 7.0) < 1.5


def test_simulate_battery_fixed_column_respected(toy):
    seg, p, onset, masts, feeders = toy
    masts = masts.assign(battery_h=[3.0, np.nan], battery_fixed=[True, False])
    T, down, out = model.simulate(seg, p, onset, masts, feeders)
    assert out.loc[0, "battery_h"] == 3.0
    assert config.BATTERY_H[0] <= out.loc[1, "battery_h"] <= config.BATTERY_H[1]
    t0, _ = calibrate.silent_window(down[0], T)
    t0 = t0[~np.isnan(t0)]
    assert len(t0) > 0.9 * config.N_SIMULATIONS   # 3 h battery vs ~20 h restoration
    assert (t0 >= onset[0] + 3.0 - 1e-9).all() and (t0 <= onset[0] + 1.0 + 3.0 + config.STEP_H).all()


def test_simulate_is_seeded(toy):
    seg, p, onset, masts, feeders = toy
    a = model.simulate(seg, p, onset, masts, feeders)[1]
    b = model.simulate(seg, p, onset, masts, feeders)[1]
    assert (a == b).all()


# --------------------------------------------------------------------------- village silence
def _window(T, a, b, n_runs=4):
    return np.broadcast_to((T >= a) & (T < b), (n_runs, len(T))).copy()


def test_silence_stats_requires_all_covering_masts_down():
    T = _T()
    down = np.stack([_window(T, 5, 10), _window(T, 7, 12)])        # (2 masts, 4 runs, T)
    covers = np.array([[True, True], [True, False], [False, False]])
    ps, p12, p24, med, exp_h, any36 = model._silence_stats(down, covers, T)
    assert ps.shape == (3, 37)
    # V1 (both masts): silent only in the overlap 7-10 h
    assert ps[0].tolist() == [1.0 if 7 <= h < 10 else 0.0 for h in range(37)]
    assert med[0] == 7 and exp_h[0] == pytest.approx(3.0)
    # V2 (mast 1 only): 5-10 h
    assert ps[1].tolist() == [1.0 if 5 <= h < 10 else 0.0 for h in range(37)]
    assert med[1] == 5 and exp_h[1] == pytest.approx(5.0)
    assert (p12[:2] == 1).all() and (p24[:2] == 1).all() and (any36[:2] == 1).all()
    # V3: uncovered -> zero everywhere, no start
    assert not ps[2].any() and p12[2] == p24[2] == any36[2] == 0 and np.isnan(med[2])


def test_silence_stats_partial_runs_and_late_start():
    T = _T()
    down = np.zeros((1, 4, len(T)), bool)
    down[0, 0] = (T >= 20) & (T < 30)          # one run of four, starts after 12 h
    ps, p12, p24, med, exp_h, any36 = model._silence_stats(down, np.array([[True]]), T)
    assert p12[0] == 0 and p24[0] == 0.25 and any36[0] == 0.25
    assert ps[0, 25] == 0.25 and med[0] == 20
    assert exp_h[0] == pytest.approx(10 / 4)


def test_village_silence_uncovered_village():
    T = _T()
    masts = _masts([(0, 0), (1000, 0)], coverage=2000.0)
    vill = _villages([(500, 0), (50_000, 0)])
    down = np.stack([_window(T, 5, 10), _window(T, 7, 12)])
    out, covers = model.village_silence(vill, masts, down, T)
    assert covers.tolist() == [[True, True], [False, False]]
    assert out["n_masts_covering"].tolist() == [2, 0]
    assert out["baseline_no_coverage"].tolist() == [False, True]
    assert out.loc[1, "p_silent_24h"] == 0 and max(out.loc[1, "p_series"]) == 0
    assert out.loc[0, "p_silent_24h"] == 1 and out.loc[0, "median_silent_start_h"] == 7
    assert len(out.loc[0, "p_series"]) == 37
    assert out["vulnerability"].tolist() == [1.0, 1.0]
    assert out.loc[0, "priority"] == pytest.approx(100 * 1 * 1 / 7, abs=0.01)


def test_village_silence_one_mast_up_keeps_village_connected():
    T = _T()
    masts = _masts([(0, 0), (1000, 0)], coverage=2000.0)
    vill = _villages([(500, 0)])
    down = np.stack([_window(T, 0, 48.5), np.zeros((4, len(T)), bool)])  # mast 2 never down
    out, _ = model.village_silence(vill, masts, down, T)
    assert out.loc[0, "p_silent_24h"] == 0 and out.loc[0, "expected_silent_h"] == 0


def test_village_silence_care_facility_doubles_vulnerability():
    T = _T()
    masts = _masts([(0, 0)])
    vill = _villages([(0, 0), (10_000, 0)])
    fac = gpd.GeoDataFrame({"amenity": ["hospital", "school"], "name": ["h", "s"]},
                           geometry=[Point(100, 0), Point(10_000, 0)], crs=CRS)
    out, _ = model.village_silence(vill, masts, np.zeros((1, 4, len(T)), bool), T, fac)
    assert out["vulnerability"].tolist() == [2.0, 1.0]


def test_village_silence_zero_villages():
    T = _T()
    masts = _masts([(0, 0)])
    vill = _villages([])
    out, covers = model.village_silence(vill, masts, np.zeros((1, 4, len(T)), bool), T)
    assert len(out) == 0 and covers.shape == (0, 1)


# regression test (bug fixed on wp/00-integrator)
def test_village_silence_facilities_without_amenity():
    T = _T()
    masts = _masts([(0, 0)])
    vill = _villages([(0, 0)])
    fac = gpd.GeoDataFrame({"name": ["x"]}, geometry=[Point(0, 0)], crs=CRS)
    out, _ = model.village_silence(vill, masts, np.zeros((1, 4, len(T)), bool), T, fac)
    assert out["vulnerability"].tolist() == [1.0]


# --------------------------------------------------------------------------- feeders
def test_map_masts_to_feeders_prefers_distribution():
    seg = _segs(["HV"] * 3 + ["LV/MV"] * 5 + ["EHV"])
    masts = _masts([(500, 0), (100_000, 0)])
    out, feeders = model.map_masts_to_feeders(masts, seg)
    assert len(feeders) == 2
    assert feeders[0] and all(seg.loc[i, "vclass"] == "LV/MV" for i in feeders[0])
    assert feeders[1] == []                                   # > MAST_FEED_MAX_M away: synthetic
    assert out["feeder_mapped"].tolist() == [True, False]


# regression test (bug fixed on wp/00-integrator)
def test_map_masts_to_feeders_single_segment():
    seg = _segs(["MV"])
    masts = _masts([(500, 100), (1500, 100)])
    out, feeders = model.map_masts_to_feeders(masts, seg)
    assert feeders == [[0], [0]]
    assert out["feeder_mapped"].tolist() == [True, True]


# regression test (bug fixed on wp/00-integrator)
def test_map_masts_to_feeders_one_distribution_segment_ignores_hv():
    seg = _segs(["MV", "HV", "HV"])
    masts = _masts([(500, 100), (1500, 100)])
    _, feeders = model.map_masts_to_feeders(masts, seg)
    assert [list(map(int, f)) for f in feeders] == [[0], [0]]


# --------------------------------------------------------------------------- plan effect
def _plan_case(n_runs=20):
    """Mast 1 off air 5-40 h in every run (grid lost at 1 h, 4 h battery); mast 2 never."""
    T = _T()
    down = np.zeros((2, n_runs, len(T)), bool)
    down[0] = (T >= 5) & (T < 40)
    masts = pd.DataFrame({"mast_id": ["M1", "M2"], "battery_h": [4.0, 7.0]})
    routes = pd.DataFrame({"mast_id": ["M1"], "arrive_h": [3.0]})
    vill = pd.DataFrame({"population": [100, 50]})
    covers = np.array([[True, False], [True, True]])
    return T, down, masts, routes, vill, covers


def test_apply_plan_realistic_never_worse_and_plan_effect_ok():
    T, down, masts, routes, vill, covers = _plan_case()
    out = calibrate.apply_plan_realistic(down, T, masts, routes, gen_fail=0.2)
    assert not (out & ~down).any()                    # never adds off-air time
    assert out.sum() < down.sum()
    pp, p24p, any0, any1 = model.plan_effect(vill, covers, down, out, T)
    ps = model._silence_stats(down, covers, T)[0]
    assert (pp <= ps + 1e-12).all() and (any1 <= any0).all()
    assert 0.6 < 1 - any1[0] < 0.95                   # ~80 % of generators start


def test_apply_plan_realistic_ideal_equals_apply_plan():
    T, down, masts, routes, *_ = _plan_case()
    ideal = calibrate.apply_plan_realistic(down, T, masts, routes)
    assert (ideal == model.apply_plan(down, T, masts, routes)).all()
    assert not ideal[0].any()                          # arrived before the battery ran out


def test_apply_plan_realistic_all_generators_fail_has_no_effect():
    T, down, masts, routes, vill, covers = _plan_case()
    out = calibrate.apply_plan_realistic(down, T, masts, routes, gen_fail=1.0)
    assert (out == down).all()
    pp, _, any0, any1 = model.plan_effect(vill, covers, down, out, T)
    np.testing.assert_array_equal(any0, any1)


def test_apply_plan_realistic_finite_fuel_limits_effect():
    T, down, masts, routes, *_ = _plan_case()
    inf = calibrate.apply_plan_realistic(down, T, masts, routes)
    fin = calibrate.apply_plan_realistic(down, T, masts, routes, fuel_h=10.0)
    assert not (fin & ~down).any()
    assert fin.sum() > inf.sum()
    # fuel starts at max(arrival 3 h, grid loss 1 h) = 3 h, runs out at 13 h: back off air until 40 h
    on = fin[0, 0]
    assert not on[(T >= 5) & (T < 13)].any() and on[(T >= 13) & (T < 40)].all()


def test_plan_effect_raises_on_worse_plan():
    T, down, masts, routes, vill, covers = _plan_case()
    worse = down.copy()
    worse[1, :, (T >= 5) & (T < 6)] = True             # village 2 (both masts) now silent at 5 h
    with pytest.raises(RuntimeError, match="worse"):
        model.plan_effect(vill, covers, down, worse, T)


def test_apply_plan_unknown_or_empty_routes():
    T, down, masts, *_ = _plan_case()
    assert (calibrate.apply_plan_realistic(down, T, masts, None) == down).all()
    assert (model.apply_plan(down, T, masts, pd.DataFrame(columns=["mast_id", "arrive_h"])) == down).all()
