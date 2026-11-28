"""Smoke test: the whole pipeline runs offline on the tiny fixture area and meets contract C09."""
import json

import geopandas as gpd
import numpy as np

import run_pipeline

C09_META_KEYS = {"area", "bbox", "storm", "storm_start_utc", "simulations", "hours",
                 "expected_people_without_112", "villages", "masts", "crews", "provenance"}
C09_VILLAGE_FIELDS = {"village_id", "name", "place", "population", "n_masts_covering",
                      "baseline_no_coverage", "p_silent_12h", "p_silent_24h", "median_silent_start_h",
                      "expected_silent_h", "vulnerability", "priority", "p_series"}
C09_MAST_FIELDS = {"mast_id", "operator", "coverage_m", "battery_h", "p_grid_loss", "p_silent_any",
                   "deadline_h", "feeder_mapped", "p_down_series"}
STATUSES = {"REAL", "PARTIAL", "INFERRED", "SIMULATED"}


def test_calibration_baseline_matches_pipeline(tiny_area):
    from blackout import calibrate
    run_pipeline.main()
    meta = json.loads((tiny_area / "web_data" / "meta.json").read_text(encoding="utf-8"))
    state = calibrate.build_state()
    result = calibrate.run_variant(state, calibrate.variants(quick=True)[0])
    assert round(result["peak_no_plan"]) == meta["peak_people_without_112"]["no_plan"]
    assert round(result["peak_plan"]) == meta["peak_people_without_112"]["plan"]


def test_calibration_applies_and_reports_all_c06_parameters(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(run_pipeline.config, "PROCESSED", tmp_path)
    for key in ("B_FOREST", "B_GUST", "B_SOIL", "B_ELEV", "RESTORE_MEDIAN_H"):
        monkeypatch.setattr(run_pipeline.config, key, 1.0)
    params = {key: 2.0 for key in ("B_FOREST", "B_GUST", "B_SOIL", "B_ELEV", "RESTORE_MEDIAN_H")}
    (tmp_path / "calibration.json").write_text(json.dumps({"params": params}), encoding="utf-8")
    run_pipeline.apply_calibration()
    assert all(getattr(run_pipeline.config, key) == 2.0 for key in params)
    output = capsys.readouterr().out
    assert all(key in output for key in params)
    from blackout.sources import PROVENANCE
    assert all(key in PROVENANCE["calibration"]["detail"] for key in params)


def test_road_proxy_ignores_reverse_direction(monkeypatch):
    from shapely.geometry import LineString
    from blackout import sources
    roads = gpd.GeoDataFrame({"u": [1, 2], "v": [2, 1], "key": [0, 0], "highway": ["tertiary", "tertiary"]},
        geometry=[LineString([(0, 0), (1000, 0)]), LineString([(1000, 0), (0, 0)])], crs=run_pipeline.config.METRIC_CRS)
    monkeypatch.setattr(sources, "_osm", lambda name: None)
    monkeypatch.setattr(sources, "load_roads_gdf", lambda: roads)
    monkeypatch.setattr(sources, "_with_eso", lambda lines: lines)  # ignore a local ESO download
    seg = sources.power_segments()
    assert len(seg) == 1 and seg.vclass.tolist() == ["proxy"]


def test_onset_provenance_reports_model_time(tiny_area, monkeypatch, capsys):
    from blackout import environment, sources
    monkeypatch.setattr(environment, "storm_onset_utc", lambda: "2026-08-22T01:00:00")
    run_pipeline.build_model_state()
    assert "WARNING: model T+0" in capsys.readouterr().out
    assert run_pipeline.config.STORM_START_UTC in sources.PROVENANCE["storm_time_used"]["detail"]


def test_node_battery_applies_only_to_nearest_mast(monkeypatch):
    import node
    from shapely.geometry import Point
    masts = gpd.GeoDataFrame({"mast_id": ["a", "b"], "battery_h": [1., 2.], "coverage_m": [5000., 5000.]},
                              geometry=[Point(24.1, 54.1), Point(24.11, 54.1)], crs=4326).to_crs(run_pipeline.config.METRIC_CRS)
    monkeypatch.setattr(node, "load_nodes", lambda: [{"simulated": False, "mains": False, "lon": 24.1, "lat": 54.1, "battery_pct": 50}])
    run_pipeline.apply_nodes(masts)
    assert masts.battery_h.tolist() == [run_pipeline.config.BATTERY_H[1] * .5, 2.]
    assert masts.battery_fixed.tolist() == [True, False]


def test_depot_inventory_validates_and_preserves_unknowns(tmp_path, monkeypatch):
    from blackout import dispatch, sources
    import pytest
    monkeypatch.setattr(dispatch.config, "RAW", tmp_path)
    depots = gpd.GeoDataFrame({"name": ["A", "B"]})
    inventory = dispatch.depot_inventory(depots)
    assert inventory["A"]["generators"] == dispatch.MAX_JOBS_PER_CREW * dispatch.config.CREWS_PER_DEPOT
    assert sources.PROVENANCE["depot_inventory"]["status"] == "SIMULATED"
    path = tmp_path / "inventory.json"
    path.write_text(json.dumps({"source": "https://example.org/inventory", "depots": [
        {"name": "A", "crews": 2, "generators": 3, "connectors": ["type-x"]}]}), encoding="utf-8")
    inventory = dispatch.depot_inventory(depots, path)
    assert inventory["A"]["generators"] == 3 and inventory["A"]["connectors"] == ["type-x"]
    assert sources.PROVENANCE["depot_inventory"]["status"] == "INFERRED"
    path.write_text(json.dumps({"source": "https://example.org", "depots": [
        {"name": "A", "crews": -1, "generators": 1, "connectors": []}]}), encoding="utf-8")
    with pytest.raises(ValueError, match="nonnegative"):
        dispatch.depot_inventory(depots, path)


def test_marginal_value_avoids_double_counting_served_redundancy():
    from blackout.dispatch import marginal_people_value
    covers = np.array([[True, True], [True, False]])
    down = np.ones((2, 4, 5), dtype=bool)
    population, vulnerability = np.array([100, 20]), np.ones(2)
    assert marginal_people_value(0, covers, down, population, vulnerability, {}, 1) == 120
    assert marginal_people_value(1, covers, down, population, vulnerability, {0: 0}, 1) == 0
    # A later delivery does not remove the value of earlier avoidable silence.
    assert marginal_people_value(1, covers, down, population, vulnerability, {0: 3}, 1) == 100


def test_marginal_dispatch_improves_on_static_greedy(tmp_path, monkeypatch):
    import networkx as nx
    from shapely.geometry import Point
    from blackout import dispatch
    monkeypatch.setattr(dispatch.config, "RAW", tmp_path)
    monkeypatch.setattr(dispatch.config, "CREWS_PER_DEPOT", 1)
    monkeypatch.setattr(dispatch, "MAX_JOBS_PER_CREW", 1)
    G = nx.MultiDiGraph(crs=dispatch.config.METRIC_CRS)
    G.add_node(1, x=500000.0, y=6000000.0)
    pt = Point(500000, 6000000)
    masts = gpd.GeoDataFrame({"mast_id": ["a", "b", "c"], "deadline_h": [4., 4., 4.],
                              "operator": ["unknown"] * 3}, geometry=[pt] * 3, crs=dispatch.config.METRIC_CRS)
    villages = gpd.GeoDataFrame({"population": [120, 100], "vulnerability": [1., 1.],
                                 "p_silent_24h": [1., 1.]}, geometry=[pt, pt], crs=dispatch.config.METRIC_CRS)
    depots = gpd.GeoDataFrame({"name": ["A"]}, geometry=[pt], crs=dispatch.config.METRIC_CRS)
    covers = np.array([[True, True, False], [False, False, True]])
    T = np.arange(6)
    down = np.zeros((3, 3, 6), dtype=bool)
    down[:, :, 3:] = True
    greedy, _ = dispatch.dispatch(G, masts, villages, covers, depots, [])
    marginal, crews = dispatch.dispatch(G, masts, villages, covers, depots, [], down=down, T=T)
    assert greedy.iloc[0]["mast_id"] == "c"
    assert marginal.iloc[0]["mast_id"] in ("a", "b")
    assert marginal.iloc[0]["people_value"] == 120
    assert crews[0]["return_h"] is not None


def test_fuel_runtime_and_refuel_visits_consume_crew_time(monkeypatch):
    import networkx as nx
    import pandas as pd
    from shapely.geometry import Point
    from blackout import dispatch
    from blackout.calibrate import apply_plan_realistic
    monkeypatch.setattr(run_pipeline.config, "PLAN_TANK_L", 24.)
    monkeypatch.setattr(run_pipeline.config, "PLAN_CONSUMPTION_LPH", 2.)
    assert run_pipeline.fuel_runtime() == 12
    monkeypatch.setattr(run_pipeline.config, "PLAN_CONSUMPTION_LPH", None)
    import pytest
    with pytest.raises(ValueError, match="both"):
        run_pipeline.fuel_runtime()
    G = nx.MultiDiGraph(crs=dispatch.config.METRIC_CRS)
    G.add_node(1, x=500000., y=6000000.)
    G.add_node(2, x=501000., y=6000000.)
    G.add_edge(1, 2, travel_time=3600.)
    G.add_edge(2, 1, travel_time=3600.)
    masts = gpd.GeoDataFrame({"mast_id": ["a"], "battery_h": [1.]}, geometry=[Point(501000, 6000000)], crs=dispatch.config.METRIC_CRS)
    routes = pd.DataFrame({"crew": ["C1"], "mast_id": ["a"], "arrive_h": [2.]})
    crews = [{"crew": "C1", "t": 2., "node": 2, "home_node": 1}]
    visits, events = dispatch.schedule_refuels(G, routes, crews, masts, fuel_h=4., horizon=15.)
    assert visits["a"] == [6., 10., 14.]
    assert events[0]["depart_h"] == 3.5 and crews[0]["return_h"] == 15.
    T = np.arange(16)
    baseline = np.ones((1, 1, 16), dtype=bool)
    without = apply_plan_realistic(baseline, T, masts, routes, fuel_h=4.)
    with_visits = apply_plan_realistic(baseline, T, masts, routes, fuel_h=4., refuel_visits=visits)
    assert without[0, 0, 8] and not with_visits[0, 0, 8]


def test_shared_storm_failure_factor_preserves_marginals_and_widens_tail():
    from blackout.model import _segment_failures
    p = np.full(80, 0.13)
    independent = _segment_failures(p, 20000, np.random.default_rng(42), 0)
    correlated = _segment_failures(p, 20000, np.random.default_rng(42), 0.15)
    assert abs(correlated.mean() - 0.13) < 0.004
    assert abs(correlated.mean() - independent.mean()) < 0.004
    assert np.percentile(correlated.sum(axis=0), 90) > np.percentile(independent.sum(axis=0), 90)


def test_shared_storm_factor_rejects_invalid_inputs():
    import pytest
    from blackout.model import _segment_failures
    with pytest.raises(ValueError):
        _segment_failures([0.2], 10, np.random.default_rng(1), 1.0)
    with pytest.raises(ValueError):
        _segment_failures([float('nan')], 10, np.random.default_rng(1), 0.1)


def test_shared_storm_factor_widens_simulated_peak_silence(monkeypatch):
    import config
    from blackout.model import simulate
    monkeypatch.setattr(config, "N_SIMULATIONS", 3000)
    masts = gpd.GeoDataFrame({"battery_h": [3.0] * 30, "battery_fixed": [True] * 30})
    probabilities, onset = np.full(30, 0.13), np.zeros(30)
    feeders = [[i] for i in range(30)]
    monkeypatch.setattr(config, "STORM_FAILURE_CORRELATION", 0.0)
    _, a, _ = simulate(range(30), probabilities, onset, masts, feeders)
    monkeypatch.setattr(config, "STORM_FAILURE_CORRELATION", 0.15)
    _, b, _ = simulate(range(30), probabilities, onset, masts, feeders)
    assert abs(a.mean() - b.mean()) < 0.01
    assert np.percentile(b.sum(axis=0).max(axis=1), 90) > np.percentile(a.sum(axis=0).max(axis=1), 90)


def test_backhaul_dependency_and_plan_respects_hub():
    import pandas as pd
    from blackout.model import apply_backhaul_dependencies, apply_plan
    from blackout.calibrate import apply_plan_realistic
    masts = gpd.GeoDataFrame({"mast_id": ["hub", "child", "leaf"], "backhaul_parent": [None, "hub", "child"], "battery_h": [2, 2, 2]})
    local = np.zeros((3, 1, 4), dtype=bool)
    local[0, 0, 1:3] = True
    baseline = apply_backhaul_dependencies(local, masts)
    assert baseline[:, 0, 1].tolist() == [True, True, True]
    assert not baseline[:, 0, 0].any()
    masts.attrs["local_mast_down"] = local
    routes = pd.DataFrame({"mast_id": ["hub"], "arrive_h": [2]})
    T = np.arange(4)
    for planned in (apply_plan(baseline, T, masts, routes), apply_plan_realistic(baseline, T, masts, routes)):
        assert planned[:, 0, 1].all()
        assert not planned[:, 0, 2].any()


def test_backhaul_rejects_invalid_topology():
    import pytest
    from blackout.model import apply_backhaul_dependencies
    down = np.zeros((2, 1, 2), dtype=bool)
    cyclic = gpd.GeoDataFrame({"mast_id": ["a", "b"], "backhaul_parent": ["b", "a"]})
    with pytest.raises(ValueError, match="cycle"):
        apply_backhaul_dependencies(down, cyclic)
    cyclic["backhaul_parent"] = [None, "missing"]
    with pytest.raises(ValueError, match="unknown backhaul"):
        apply_backhaul_dependencies(down, cyclic)


def test_pipeline_loads_sourced_backhaul_links(tmp_path):
    from blackout import sources
    masts = gpd.GeoDataFrame({"mast_id": ["hub", "child"]})
    path = tmp_path / "links.json"
    path.write_text(json.dumps({"source": "https://example.org/network", "links": [{"child": "child", "parent": "hub"}]}), encoding="utf-8")
    linked = run_pipeline.apply_backhaul_links(masts, path)
    assert linked.loc[1, "backhaul_parent"] == "hub"
    assert sources.PROVENANCE["backhaul"]["status"] == "INFERRED"
    assert sources.PROVENANCE["backhaul"]["source"] == "https://example.org/network"


def test_area_profile_isolates_all_output_paths(tmp_path):
    import os
    import subprocess
    import sys
    profile = {"id": "example_district", "area_name": "Example", "area_osm_query": "Example, Lithuania",
               "bbox": [23.0, 54.0, 24.0, 55.0], "storm_name": "Example storm",
               "storm_start_utc": "2025-08-22T09:00:00Z", "s1_early": ["2025-08-14", "2025-08-14"], "s1_pre": ["2025-08-20", "2025-08-20"],
               "s1_post": ["2025-08-26", "2025-08-26"], "s1_relative_orbit": 153, "era5_year": "2025", "era5_month": "08", "era5_days": ["21", "22"]}
    path = tmp_path / "area.json"
    path.write_text(json.dumps(profile), encoding="utf-8")
    env = {**os.environ, "CASSINI_PROFILE": str(path)}
    result = subprocess.run([sys.executable, "-c", "import config,json; print(json.dumps([str(config.RAW),str(config.PROCESSED),str(config.WEB_DATA),config.AREA_NAME,config.S1_PRE]))"],
                            cwd=run_pipeline.config.ROOT, env=env, capture_output=True, text=True, check=True)
    raw, processed, web, name, pre = json.loads(result.stdout)
    assert all("example_district" in p for p in (raw, processed, web))
    assert web != str(run_pipeline.config.ROOT / "web" / "data")
    assert name == "Example" and pre == ["2025-08-20", "2025-08-20"]
    profile["id"] = "../unsafe"
    path.write_text(json.dumps(profile), encoding="utf-8")
    result = subprocess.run([sys.executable, "-c", "import config"], cwd=run_pipeline.config.ROOT,
                            env=env, capture_output=True, text=True)
    assert result.returncode != 0


def test_pipeline_runs_offline_and_meets_c09(tiny_area):
    run_pipeline.main()
    web = tiny_area / "web_data"
    meta = json.loads((web / "meta.json").read_text(encoding="utf-8"))

    assert C09_META_KEYS <= meta.keys()
    assert len(meta["hours"]) == len(meta["expected_people_without_112"]) == 37
    for key in ("peak_no_plan", "peak_plan", "people_hours_avoided_0_36", "people_kept_connected"):
        q = meta["headline_intervals"][key]
        assert q["p10"] <= q["p50"] <= q["p90"]

    v = gpd.read_file(web / "villages.geojson")
    m = gpd.read_file(web / "masts.geojson")
    assert C09_VILLAGE_FIELDS <= set(v.columns)
    assert C09_MAST_FIELDS <= set(m.columns)
    assert len(v) == meta["villages"] > 0 and len(m) == meta["masts"] > 0
    # written as JSON text (contract C09); some GDAL versions parse it back into arrays
    assert all(len(json.loads(s) if isinstance(s, str) else s) == 37 for s in v["p_series"])
    assert v.crs.to_epsg() == 4326

    # probabilities are probabilities
    for col in ("p_silent_12h", "p_silent_24h"):
        assert v[col].between(0, 1).all()
    assert (v["p_silent_12h"] <= v["p_silent_24h"] + 1e-9).all()

    # plan v2 (C09 v2): named depots with a kind, blockages with a kind, line risk bands
    d = gpd.read_file(web / "depots.geojson")
    assert {"name", "kind", "crews"} <= set(d.columns)
    assert not d["name"].astype(str).str.lower().isin(["fire_station", "fire station"]).any()
    b = gpd.read_file(web / "blocked_roads.geojson")
    if len(b):
        assert b["kind"].isin(["forecast", "s1_candidate", "s1_confirmed", "reported", "manual"]).all()
    lines = gpd.read_file(web / "lines.geojson")
    if len(lines):
        assert (lines["p_fail_p10"] <= lines["p_fail"] + 1e-9).all()
        assert (lines["p_fail"] <= lines["p_fail_p90"] + 1e-9).all()
        assert (lines.loc[lines["vclass"] == "UG", "p_fail"] < 0.05).all()


def test_plan_never_worse_than_no_plan(tiny_area, monkeypatch):
    import config
    monkeypatch.setattr(config, "FALLBACK_GUST_MS", 60.0)  # severe storm so masts actually go silent
    run_pipeline.main()
    meta = json.loads((tiny_area / "web_data" / "meta.json").read_text(encoding="utf-8"))
    assert max(meta["expected_people_without_112"]) > 0, "storm too weak to test the plan"
    assert "expected_people_without_112_plan" in meta
    a = np.array(meta["expected_people_without_112"])
    b = np.array(meta["expected_people_without_112_plan"])
    assert (b <= a).all()
    assert meta["peak_people_without_112"]["plan"] <= meta["peak_people_without_112"]["no_plan"]
    assert meta["people_kept_connected"] >= 0


def test_headline_intervals_are_paired_run_values():
    import pandas as pd
    from blackout.model import headline_intervals
    T = np.arange(37)
    villages = pd.DataFrame({"population": [10, 20]})
    covers = np.eye(2, dtype=bool)
    down = np.zeros((2, 2, 37), dtype=bool)
    down[0, 0, 1:3] = True
    down[1, 1, 2:4] = True
    plan = down.copy()
    plan[0, 0, :] = False
    result = headline_intervals(villages, covers, down, plan, T)
    assert result["peak_no_plan"]["p50"] == 15
    assert result["people_hours_avoided_0_36"]["p50"] == 10
    assert result["people_kept_connected"]["p50"] == 5


def test_web_page_references_only_committed_files():
    """Every local src/href in web/index.html (and web/report.html) must exist in the repo."""
    import re
    from pathlib import Path
    web = Path(run_pipeline.__file__).resolve().parent / "web"
    missing = []
    for page in ("index.html", "report.html"):
        p = web / page
        if not p.exists():
            continue
        for ref in re.findall(r'(?:src|href)="([^"#?]+)', p.read_text(encoding="utf-8")):
            if not re.match(r"[a-z]+:|//", ref) and not (web / ref).exists():
                missing.append(f"{page} -> {ref}")
    assert not missing, f"missing files (not committed?): {missing}"


def test_missing_inputs_are_never_labelled_real(tiny_area):
    """The fixture has no DEM, Sentinel-1, ERA5, OpenCelliD or OSNMA file: none may claim REAL."""
    run_pipeline.main()
    prov = json.loads((tiny_area / "web_data" / "meta.json").read_text(encoding="utf-8"))["provenance"]
    assert {p["status"] for p in prov.values()} <= STATUSES
    for layer in ("wind", "soil", "dem", "s1_change", "osnma", "battery", "ewss_alerts"):
        assert prov[layer]["status"] != "REAL", layer
    assert prov["population"]["status"] != "REAL"  # no GHSL raster in the fixture
