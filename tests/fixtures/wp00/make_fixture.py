"""Build the tiny pipeline smoke-test area from the real OSM layers in data/raw/osm.

    python tests/fixtures/wp00/make_fixture.py

Crops every OSM layer to FIXTURE_BBOX (~10 x 10 km around Varena town) and writes them to
tests/fixtures/wp00/osm/. The output is committed so tests run without network or the full data.
Data (c) OpenStreetMap contributors, ODbL 1.0.
"""
import sys
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
import geopandas as gpd
import osmnx as ox
from shapely.geometry import box

import config

FIXTURE_BBOX = (24.50, 54.17, 24.66, 54.26)  # lon_min, lat_min, lon_max, lat_max
OUT = Path(__file__).resolve().parent / "osm"
KEEP_COLS = {
    "places": ["name", "place", "population"],
    "power": ["power", "voltage"],
    "masts": ["man_made", "tower:type", "communication:mobile_phone"],
    "facilities": ["name", "amenity"],
    "forest": [],
    "area": ["name"],
}


def main():
    src = config.RAW / "osm"
    OUT.mkdir(parents=True, exist_ok=True)
    clip = gpd.GeoSeries([box(*FIXTURE_BBOX)], crs="EPSG:4326")
    for name, cols in KEEP_COLS.items():
        g = gpd.read_file(src / f"{name}.gpkg")
        g = g[[c for c in cols if c in g.columns] + ["geometry"]]
        g = gpd.clip(g, clip.to_crs(g.crs)).explode(index_parts=False).reset_index(drop=True)
        if name == "forest":
            g["geometry"] = g.geometry.simplify(10 if g.crs.is_projected else 0.0001)
        g.to_file(OUT / f"{name}.gpkg", driver="GPKG")
        print(f"{name}: {len(g)}")
    G = ox.load_graphml(src / "roads.graphml")
    G = ox.truncate.truncate_graph_bbox(G, FIXTURE_BBOX)
    G = ox.truncate.largest_component(G)
    ox.save_graphml(G, OUT / "roads.graphml")
    print(f"roads: {len(G)} nodes, {G.number_of_edges()} edges")
    total = sum(p.stat().st_size for p in OUT.iterdir())
    print(f"total {total / 1e6:.2f} MB")


if __name__ == "__main__":
    main()
