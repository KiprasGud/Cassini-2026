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
    monkeypatch.setattr(config, "FALLBACK_GUST_MS", 40.0)  # severe storm so masts actually go silent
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
