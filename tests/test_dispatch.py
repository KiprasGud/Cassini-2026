"""WP00 dispatch: road counting, OSNMA crew trust flags and the greedy crew assignment."""
import json

import geopandas as gpd
import networkx as nx
import numpy as np
import pandas as pd
import pytest
from shapely.geometry import Point

import config
from blackout import dispatch, sources

CRS = config.METRIC_CRS
SAMPLE_STATUS = {  # docs/handoff/WP01.md, output of `osnma/run_osnma.py --sample`
    "input": "OSNMAlib sample (Septentrio SBF)", "subframes": 155, "authenticated": True,
    "max_authenticated_satellites": 11, "ttfaf_s": 90, "osnmalib_final_state": "STARTED",
    "status_log": "osnma/logs/x/status_log.json", "source_kind": "osnmalib_sample_sbf",
    "crew_device": False,
    "label": "OSNMAlib bundled Septentrio SBF recording (real Galileo signal, not a crew device)",
    "recording_start_utc": "2025-12-12T13:21:12Z", "recording_end_utc": "2025-12-12T14:38:12Z",
    "nma_status": "OPERATIONAL"}


@pytest.fixture
def processed(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "PROCESSED", tmp_path)
    sources.PROVENANCE.clear()
    yield tmp_path
    sources.PROVENANCE.clear()


def _write_status(d, **over):
    (d / "osnma_status.json").write_text(json.dumps({**SAMPLE_STATUS, **over}), encoding="utf-8")


# --------------------------------------------------------------------------- n_roads
def test_n_roads_counts_two_way_roads_once():
    assert dispatch.n_roads([]) == 0
    assert dispatch.n_roads([(1, 2, 0), (2, 1, 0)]) == 1
    assert dispatch.n_roads([(1, 2, 0), (2, 1, 0), (2, 3, 0)]) == 2
    assert dispatch.n_roads(pd.MultiIndex.from_tuples([(1, 2, 0), (3, 4, 0), (4, 3, 0)])) == 2


# --------------------------------------------------------------------------- OSNMA crew status
def test_osnma_without_file_is_simulated(processed):
    s = dispatch.osnma_crew_status(1)
    assert s == ["AUTHENTICATED (simulated)"]
    assert sources.PROVENANCE["osnma"]["status"] == "SIMULATED"
    assert "osnma_spoof_demo" not in sources.PROVENANCE          # only one crew: no C2


def test_osnma_sample_recording_is_partial(processed):
    _write_status(processed)
    s = dispatch.osnma_crew_status(3)
    assert sources.PROVENANCE["osnma"]["status"] == "PARTIAL"
    assert "not crew device" in s[0] and s[0].startswith("AUTHENTICATED")
    assert s[2] == s[0]


def test_osnma_crew_device_is_real(processed):
    _write_status(processed, crew_device=True, source_kind="gnsslogger")
    s = dispatch.osnma_crew_status(1)
    assert s == ["AUTHENTICATED"]
    assert sources.PROVENANCE["osnma"]["status"] == "REAL"


def test_osnma_crew_device_not_authenticated_is_not_real(processed):
    _write_status(processed, crew_device=True, authenticated=False)
    s = dispatch.osnma_crew_status(1)
    assert s[0].startswith("NOT AUTHENTICATED")
    assert sources.PROVENANCE["osnma"]["status"] != "REAL"


def test_unauthenticated_crews_do_not_get_assignments(processed, monkeypatch):
    monkeypatch.setattr(config, "PLAN_EXCLUDE_UNVERIFIED_CREWS", True)
    monkeypatch.setattr(dispatch, "osnma_crew_status", lambda n: ["NOT AUTHENTICATED"] * n)
    G, masts, villages, covers, depots = _setup(3, [1])
    T = np.arange(10)
    down = np.ones((1, 2, len(T)), dtype=bool)
    routes, crews = dispatch.dispatch(G, masts, villages, covers, depots, [], down=down, T=T)
    assert len(routes) == 0 and crews[0]["jobs"] == 0


def test_s1_candidate_roads_are_retained_and_slowed(processed, monkeypatch):
    from blackout import s1_change
    G = _line_graph(2)
    monkeypatch.setattr(s1_change, "road_fractions", lambda cand, change: (np.ones(len(cand)), np.ones(len(cand))))
    monkeypatch.setattr(sources, "_osm", lambda name: None)
    change = (np.zeros((2, 2), dtype=bool), __import__("rasterio").transform.from_origin(0, 0, 20, 20),
              __import__("rasterio").crs.CRS.from_epsg(3346), np.ones((2, 2), dtype=bool))
    block = dispatch.blocked_edges(G, None, None, None, change)
    assert set(block["kind"]) == {"s1_candidate"} and len(block) == G.number_of_edges()
    assert (block["reason"] == "residential street").all()
    assert not block["kind"].isin(dispatch.HARD_KINDS).any()           # retained, not removed
    H = dispatch.routing_graph(G, block)
    assert H.number_of_edges() == G.number_of_edges()
    assert all(d["travel_time"] == 5400 for *_, d in H.edges(data=True))  # slowed 1.5x


def test_osnma_c2_spoofing_is_labelled_simulated(processed):
    _write_status(processed, crew_device=True)
    s = dispatch.osnma_crew_status(2)
    assert s[1].startswith("FAILED") and "simulated" in s[1]
    assert sources.PROVENANCE["osnma_spoof_demo"]["status"] == "SIMULATED"
    assert s[0] == "AUTHENTICATED"                               # C1 keeps the real verdict


# --------------------------------------------------------------------------- greedy dispatch
def _line_graph(n, tt_s=3600.0, spacing=1000.0):
    """Two-way chain 0-1-...-(n-1) along y=0; every hop takes tt_s seconds."""
    G = nx.MultiDiGraph(crs=CRS)
    for i in range(n):
        G.add_node(i, x=i * spacing, y=0.0)
    for i in range(n - 1):
        G.add_edge(i, i + 1, 0, travel_time=tt_s, highway="residential")
        G.add_edge(i + 1, i, 0, travel_time=tt_s, highway="residential")
    return G


def _setup(n_nodes, mast_nodes, deadline=100.0, depot_nodes=(0,), pop=1000):
    masts = gpd.GeoDataFrame({"mast_id": [f"M{i}" for i in mast_nodes], "operator": "unknown",
                              "deadline_h": float(deadline)},
                             geometry=[Point(i * 1000.0, 50.0) for i in mast_nodes], crs=CRS)
    # one village per mast, covered only by that mast
    villages = gpd.GeoDataFrame({"population": [pop] * len(mast_nodes), "vulnerability": 1.0,
                                 "p_silent_24h": 1.0},
                                geometry=[Point(i * 1000.0, 0.0) for i in mast_nodes], crs=CRS)
    covers = np.eye(len(mast_nodes), dtype=bool)
    depots = gpd.GeoDataFrame({"name": [f"D{i}" for i in depot_nodes]},
                              geometry=[Point(i * 1000.0, -50.0) for i in depot_nodes], crs=CRS)
    return _line_graph(n_nodes), masts, villages, covers, depots


def test_dispatch_greedy_respects_max_jobs(processed, monkeypatch):
    monkeypatch.setattr(dispatch, "MOBILISE_H", 2.0)
    monkeypatch.setattr(config, "SETUP_H", 0.5)
    monkeypatch.setattr(config, "CREWS_PER_DEPOT", 1)
    G, masts, villages, covers, depots = _setup(6, [1, 2, 3, 4, 5])
    routes, crews = dispatch.dispatch(G, masts, villages, covers, depots, block=[])

    assert len(crews) == 1 and crews[0]["jobs"] == dispatch.MAX_JOBS_PER_CREW
    assert len(routes) == dispatch.MAX_JOBS_PER_CREW              # 5 targets, one crew of 3 jobs
    assert routes.crs.to_string() == CRS
    # equal values -> nearest first, then chained from the last mast: 1 h per hop + 0.5 h set-up
    assert routes["mast_id"].tolist() == ["M1", "M2", "M3"]
    assert routes["seq"].tolist() == [1, 2, 3]
    assert routes["arrive_h"].tolist() == [3.5, 5.0, 6.5]
    assert routes["depart_h"].tolist() == [2.0, 3.5, 5.0]
    assert routes["on_time"].all()
    assert routes["people_value"].tolist() == [1000.0] * 3
    assert routes["osnma"].iloc[0] == "AUTHENTICATED (simulated)"


def test_dispatch_two_crews_split_work_and_blocked_road(processed, monkeypatch):
    monkeypatch.setattr(dispatch, "MOBILISE_H", 2.0)
    monkeypatch.setattr(config, "SETUP_H", 0.5)
    monkeypatch.setattr(config, "CREWS_PER_DEPOT", 1)
    G, masts, villages, covers, depots = _setup(7, [1, 5], depot_nodes=(0, 6))
    # block the road between nodes 0 and 1 both ways: C1 can no longer reach anything
    routes, crews = dispatch.dispatch(G, masts, villages, covers, depots,
                                      block=[(0, 1, 0), (1, 0, 0)])
    assert len(crews) == 2
    assert set(routes["mast_id"]) == {"M1", "M5"}
    assert set(routes["crew"]) == {"C2"}                           # only the crew from node 6
    assert (routes.groupby("crew").size() <= dispatch.MAX_JOBS_PER_CREW).all()
    # C2 is the spoofing demo crew: flagged FAILED (and run_pipeline excludes it from the plan)
    assert routes["osnma"].str.startswith("FAILED").all()


def test_dispatch_prefers_on_time_arrival(processed, monkeypatch):
    monkeypatch.setattr(dispatch, "MOBILISE_H", 2.0)
    monkeypatch.setattr(config, "SETUP_H", 0.5)
    monkeypatch.setattr(config, "CREWS_PER_DEPOT", 1)
    G, masts, villages, covers, depots = _setup(4, [1, 3])
    # M3 is three hops away but its battery dies at 7 h; M1's already died at 3 h (late anyway)
    masts["deadline_h"] = [3.0, 7.0]
    routes, _ = dispatch.dispatch(G, masts, villages, covers, depots, block=[])
    assert routes["mast_id"].tolist()[0] == "M3"
    assert routes.set_index("mast_id").loc["M3", "on_time"]
    assert not routes.set_index("mast_id").loc["M1", "on_time"]


def test_dispatch_without_candidates(processed):
    G, masts, villages, covers, depots = _setup(3, [1, 2])
    villages["p_silent_24h"] = 0.0                                 # nobody at risk
    routes, crews = dispatch.dispatch(G, masts, villages, covers, depots, block=[])
    assert len(routes) == 0 and crews == []
    assert sources.PROVENANCE["osnma"]["status"] == "SIMULATED"
