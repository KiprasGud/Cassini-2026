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


def test_pipeline_runs_offline_and_meets_c09(tiny_area):
    run_pipeline.main()
    web = tiny_area / "web_data"
    meta = json.loads((web / "meta.json").read_text(encoding="utf-8"))

    assert C09_META_KEYS <= meta.keys()
    assert len(meta["hours"]) == len(meta["expected_people_without_112"]) == 37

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
