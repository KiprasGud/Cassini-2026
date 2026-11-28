"""Detours: the dispatch reports when a crew's route avoids a likely blocked road (dispatch.detour_info)."""
import networkx as nx
import pandas as pd

from blackout import dispatch


def _graph():
    """Square 1-2-4 (fast, 2 x 60 s) and 1-3-4 (slow, 2 x 90 s), both directions."""
    G = nx.MultiDiGraph()
    for i, (x, y) in {1: (0, 0), 2: (1, 0), 3: (0, 1), 4: (1, 1)}.items():
        G.add_node(i, x=x, y=y)
    for u, v, t in [(1, 2, 60), (2, 4, 60), (1, 3, 90), (3, 4, 90)]:
        G.add_edge(u, v, 0, travel_time=t)
        G.add_edge(v, u, 0, travel_time=t)
    return G


def _block(p, kind="forecast"):
    return pd.DataFrame({"kind": [kind, kind], "p_block": [p, p]},
                        index=pd.MultiIndex.from_tuples([(2, 4, 0), (4, 2, 0)], names=["u", "v", "key"]))


def test_route_around_a_likely_block_is_reported():
    G = _graph()
    block = _block(0.8)
    H = dispatch.routing_graph(G, block)
    path = nx.shortest_path(H, 1, 4, weight="travel_time")
    assert path == [1, 3, 4]  # the slowed road makes the other way faster
    d = dispatch.detour_info(G, path, block)
    assert d["avoided_blocks"] == 1
    assert d["avoided_ids"] == ["2-4"]
    assert d["avoided_p_max"] == 0.8
    assert d["detour_min"] == 1.0  # 180 s instead of 120 s
    assert d["naive_path"] == [1, 2, 4]


def test_no_detour_when_route_is_the_fastest_or_block_is_unlikely():
    G = _graph()
    assert dispatch.detour_info(G, [1, 2, 4], _block(0.8)) is None           # route did not avoid it
    assert dispatch.detour_info(G, [1, 3, 4], _block(0.1)) is None           # below DETOUR_MIN_P
    assert dispatch.detour_info(G, [1, 3, 4], None) is None


def test_hard_closure_counts_with_full_probability():
    G = _graph()
    d = dispatch.detour_info(G, [1, 3, 4], [(2, 4, 0), (4, 2, 0)])
    assert d["avoided_blocks"] == 1 and d["avoided_p_max"] == 1.0


def test_crossed_blocks_lists_likely_blocks_on_the_chosen_route():
    assert dispatch.crossed_blocks([1, 2, 4], _block(0.8)) == ["2-4"]
    assert dispatch.crossed_blocks([1, 2, 4], _block(0.1)) == []
    assert dispatch.crossed_blocks([1, 3, 4], _block(0.8)) == []
