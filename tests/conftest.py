"""Shared pytest setup: make the repo importable and offer a tiny, offline pipeline area."""
import importlib.util
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

FIXTURE_WP00 = ROOT / "tests" / "fixtures" / "wp00"


def _fixture_bbox():
    spec = importlib.util.spec_from_file_location("make_fixture", FIXTURE_WP00 / "make_fixture.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.FIXTURE_BBOX


@pytest.fixture
def tiny_area(tmp_path, monkeypatch):
    """Point config at the committed ~10 x 10 km OSM crop; outputs go to tmp_path.

    No DEM, GHSL, Sentinel-1, ERA5, OpenCelliD or OSNMA files are present, so every one of those
    layers must take its labelled fallback.
    """
    import config
    from blackout import sources

    monkeypatch.setattr(config, "RAW", FIXTURE_WP00)
    monkeypatch.setattr(config, "PROCESSED", tmp_path / "processed")
    monkeypatch.setattr(config, "WEB_DATA", tmp_path / "web_data")
    monkeypatch.setattr(config, "BBOX", _fixture_bbox())
    monkeypatch.setattr(config, "N_SIMULATIONS", 40)
    from blackout import masts as wp03  # WP03 resolves its default paths at import time
    monkeypatch.setattr(wp03, "CELLS_PATH", FIXTURE_WP00 / "cells" / "246.csv.gz")
    monkeypatch.setattr(wp03, "OSM_MASTS_PATH", FIXTURE_WP00 / "osm" / "masts.gpkg")
    from blackout import environment  # WP02 also binds its paths at import (ERA5 + LHMT station file)
    monkeypatch.setattr(environment, "ERA5_DIR", FIXTURE_WP00 / "era5")
    monkeypatch.setattr(environment, "CLMS_DIR", FIXTURE_WP00 / "clms")
    sources.PROVENANCE.clear()
    yield tmp_path
    sources.PROVENANCE.clear()
