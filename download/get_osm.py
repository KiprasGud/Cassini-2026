"""Download OpenStreetMap layers for the study area (no account needed).

Writes data/raw/osm/{power,masts,facilities,places,forest}.gpkg and roads.graphml
Usage:  python download/get_osm.py
"""
import sys
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import osmnx as ox
import config

OUT = config.RAW / "osm"
OUT.mkdir(parents=True, exist_ok=True)
ox.settings.use_cache = True
ox.settings.cache_folder = str(config.RAW / "osm" / "_cache")
ox.settings.requests_timeout = 300

W, S, E, N = config.BBOX
BBOX = (W, S, E, N)  # osmnx 2.x order: left, bottom, right, top

LAYERS = {
    "power": {"power": ["line", "minor_line", "cable", "substation"]},
    "masts": {"man_made": ["mast", "tower", "communications_tower"]},
    "facilities": {"amenity": ["hospital", "clinic", "nursing_home", "social_facility",
                               "community_centre", "fire_station", "police", "townhall", "school"]},
    "places": {"place": ["town", "village", "hamlet", "isolated_dwelling"]},
    "forest": {"landuse": "forest", "natural": "wood"},
}
KEEP = ["power", "voltage", "operator", "man_made", "tower:type", "communication:mobile_phone",
        "communication:television", "communication:radio", "location",
        "amenity", "social_facility", "place", "name", "population", "landuse", "natural"]


def area_boundary():
    """Official boundary of the study municipality (keeps Belarus villages out of the model)."""
    try:
        gdf = ox.geocode_to_gdf(config.AREA_OSM_QUERY)
        gdf[["geometry"]].to_file(OUT / "area.gpkg", driver="GPKG")
        print(f"[osm] area boundary: {config.AREA_OSM_QUERY}")
    except Exception as e:
        print(f"[osm] could not geocode area boundary ({e}); the full BBOX will be used")


def main():
    area_boundary()
    for name, tags in LAYERS.items():
        print(f"[osm] {name} ...", flush=True)
        try:
            gdf = ox.features_from_bbox(BBOX, tags)
        except Exception as e:  # osmnx raises when nothing is found
            print(f"   none found ({e.__class__.__name__})")
            continue
        gdf = gdf.reset_index()
        cols = ["geometry"] + [c for c in KEEP if c in gdf.columns]
        gdf = gdf[cols]
        for c in cols:
            if c != "geometry":
                gdf[c] = gdf[c].astype("string")
        gdf.to_file(OUT / f"{name}.gpkg", driver="GPKG")
        print(f"   {len(gdf)} features -> {OUT / (name + '.gpkg')}")
        if name == "power":
            lines = gdf[gdf.geometry.geom_type.isin(["LineString", "MultiLineString"])]
            km = lines.to_crs(config.METRIC_CRS).length.sum() / 1000
            print(f"   power line length mapped: {km:.0f} km "
                  f"(if this is tiny, rural lines are not mapped here - pick another district)")

    print("[osm] drivable road graph ...", flush=True)
    G = ox.graph_from_bbox(BBOX, network_type="drive")
    ox.save_graphml(G, OUT / "roads.graphml")
    print(f"   {G.number_of_nodes()} nodes, {G.number_of_edges()} edges")


if __name__ == "__main__":
    main()
