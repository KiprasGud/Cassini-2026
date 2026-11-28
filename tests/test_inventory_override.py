"""Operator-entered depot inventory (serve.py re-plan) in blackout.dispatch.depot_inventory."""
import json

import pandas as pd
import pytest

import config
from blackout import dispatch, sources


@pytest.fixture
def depots():
    return pd.DataFrame({"name": ["A station", "B station"], "crews": [2, 1]})


def test_operator_inventory_accepted(tmp_path, depots, monkeypatch):
    f = tmp_path / "inventory.json"
    f.write_text(json.dumps({"source": "operator input 2026-12-01 10:00 UTC",
                             "depots": [{"name": "A station", "crews": 0, "generators": 0, "connectors": []}]}), encoding="utf-8")
    monkeypatch.setattr(config, "DEPOT_INVENTORY", f, raising=False)
    inv = dispatch.depot_inventory(depots)
    assert inv["A station"] == {"crews": 0, "generators": 0, "connectors": []}
    assert inv["B station"]["crews"] == 1                       # not entered: default
    p = sources.PROVENANCE["depot_inventory"]
    assert p["status"] == "INFERRED" and p["source"] == "operator-entered inventory"
    assert "operator input" in p["detail"]


def test_unknown_depot_rejected(tmp_path, depots, monkeypatch):
    f = tmp_path / "inventory.json"
    f.write_text(json.dumps({"source": "operator input now",
                             "depots": [{"name": "Nowhere", "crews": 1, "generators": 1, "connectors": []}]}), encoding="utf-8")
    monkeypatch.setattr(config, "DEPOT_INVENTORY", f, raising=False)
    with pytest.raises(ValueError, match="unknown"):
        dispatch.depot_inventory(depots)


def test_source_must_be_url_or_operator(tmp_path, depots, monkeypatch):
    f = tmp_path / "inventory.json"
    f.write_text(json.dumps({"source": "my notes", "depots": []}), encoding="utf-8")
    monkeypatch.setattr(config, "DEPOT_INVENTORY", f, raising=False)
    with pytest.raises(ValueError, match="source"):
        dispatch.depot_inventory(depots)


def test_env_override_bounds(monkeypatch):
    monkeypatch.setenv("CASSINI_MOBILISE_H", "3.5")
    assert config._env_float("CASSINI_MOBILISE_H", 0, 12) == 3.5
    monkeypatch.setenv("CASSINI_MOBILISE_H", "40")
    with pytest.raises(SystemExit):
        config._env_float("CASSINI_MOBILISE_H", 0, 12)
    monkeypatch.delenv("CASSINI_MOBILISE_H")
    assert config._env_float("CASSINI_MOBILISE_H", 0, 12) is None
