"""WP00: the pipeline is reproducible - same inputs and seed give the same outputs."""
import json

import pytest

import config
import run_pipeline
from blackout import masts as wp03

OUTPUTS = ("villages.geojson", "masts.geojson", "lines.geojson", "depots.geojson", "alerts.json")


@pytest.fixture
def tiny(tiny_area, monkeypatch):
    """tiny_area, plus WP03's input paths, which blackout/masts.py binds at import time from config.RAW
    (if the module was imported before config.RAW was patched they point at the real data/raw)."""
    monkeypatch.setattr(wp03, "CELLS_PATH", config.RAW / "cells" / "246.csv.gz")
    monkeypatch.setattr(wp03, "OSM_MASTS_PATH", config.RAW / "osm" / "masts.gpkg")
    return tiny_area


def _run(monkeypatch, out_dir):
    monkeypatch.setattr(config, "WEB_DATA", out_dir)
    run_pipeline.main()
    meta = json.loads((out_dir / "meta.json").read_text(encoding="utf-8"))
    meta.pop("generated_utc")
    return meta


@pytest.mark.parametrize("gust", [None, 40.0], ids=["default", "severe"])
def test_pipeline_twice_gives_identical_outputs(tiny, monkeypatch, gust):
    if gust is not None:
        monkeypatch.setattr(config, "FALLBACK_GUST_MS", gust)  # severe storm -> non-zero silence
    a = _run(monkeypatch, tiny / "run_a")
    b = _run(monkeypatch, tiny / "run_b")
    assert a == b
    optional = ("routes.geojson", "blocked_roads.geojson")
    for name in OUTPUTS + tuple(n for n in optional if (tiny / "run_a" / n).exists()):
        assert (tiny / "run_a" / name).read_bytes() == (tiny / "run_b" / name).read_bytes(), name
    if gust is not None:
        assert max(a["expected_people_without_112"]) > 0


@pytest.mark.xfail(strict=True, reason="BUG: run_pipeline.py:173 exports a 'source' mast column that the "
                   "sources.masts() fallbacks (OSM tower layer sources.py:233-238, synthetic layout "
                   "sources.py:294) never set -> KeyError whenever WP03 load_masts() returns None")
def test_pipeline_runs_when_wp03_masts_unavailable(tiny, monkeypatch):
    monkeypatch.setattr(wp03, "load_masts", lambda *a, **k: None)
    run_pipeline.main()
    assert (tiny / "web_data" / "masts.geojson").exists()
