"""Download OpenStreetMap layers for the study area (no account needed).

Writes data/raw/osm/{power,masts,facilities,places,forest}.gpkg and roads.graphml
Usage:  python download/get_osm.py            # study area, Overpass (slow, 5-20 min)
        python download/get_osm.py --pbf      # all of Lithuania from the Geofabrik extract (one file)

--pbf reads data/raw/osm_lt/lithuania-latest.osm.pbf (downloaded if missing, ~225 MB, ODbL) and writes the
same layers for the whole country to data/raw/osm_lt/, plus municipalities.gpkg (admin_level=5, 60),
eldership.gpkg (admin_level=8) and the drivable road network as roads_nodes.parquet / roads_edges.parquet.
download/prepare_areas.py crops these per municipality.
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
    "places": {"place": ["city", "town", "village", "hamlet", "isolated_dwelling"]},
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


PBF_URL = "https://download.geofabrik.de/europe/lithuania-latest.osm.pbf"
LT = config.ROOT / "data" / "raw" / "osm_lt"


def _strings(gdf):
    gdf = gdf.reset_index(drop=True)
    cols = ["geometry"] + [c for c in KEEP if c in gdf.columns]
    gdf = gdf[cols].copy()
    for c in cols[1:]:
        gdf[c] = gdf[c].astype("string")
    return gdf


def main_pbf(only=None):
    import requests
    from pyrosm import OSM
    LT.mkdir(parents=True, exist_ok=True)
    pbf = LT / "lithuania-latest.osm.pbf"
    if not pbf.exists():
        print(f"[pbf] downloading {PBF_URL}", flush=True)
        with requests.get(PBF_URL, stream=True, timeout=300) as r:
            r.raise_for_status()
            with open(pbf, "wb") as f:
                for chunk in r.iter_content(1 << 22):
                    f.write(chunk)
    osm = OSM(str(pbf))
    b = osm.get_boundaries(boundary_type="administrative")
    for lvl, name in (() if only else (("5", "municipalities"), ("8", "eldership"))):
        g = b[b["admin_level"] == lvl][["id", "name", "geometry"]].reset_index(drop=True)
        g.to_file(LT / f"{name}.gpkg", driver="GPKG")
        print(f"[pbf] {name}: {len(g)}")
    for name, tags in LAYERS.items():
        if only and name not in only:
            continue
        flt = {k: (v if isinstance(v, list) else [v]) for k, v in tags.items()}
        gdf = osm.get_data_by_custom_criteria(custom_filter=flt, tags_as_columns=KEEP,
                                              keep_relations=name in ("forest", "facilities"))
        if gdf is None or not len(gdf):
            print(f"[pbf] {name}: none")
            continue
        gdf = _strings(gdf)
        gdf.to_file(LT / f"{name}.gpkg", driver="GPKG")
        print(f"[pbf] {name}: {len(gdf)} features", flush=True)
    if only and "roads" not in only:
        return
    nodes, edges = osm.get_network(network_type="driving", nodes=True)
    keep_e = [c for c in ("u", "v", "id", "highway", "maxspeed", "oneway", "name", "length", "geometry")
              if c in edges.columns]
    edges = edges[keep_e].copy()
    for c in ("highway", "maxspeed", "oneway", "name"):
        if c in edges:
            edges[c] = edges[c].astype("string")
    nodes[["id", "lon", "lat", "geometry"]].to_parquet(LT / "roads_nodes.parquet")
    edges.to_parquet(LT / "roads_edges.parquet")
    print(f"[pbf] roads: {len(nodes)} nodes, {len(edges)} edges")


if __name__ == "__main__":
    if "--pbf" in sys.argv[1:]:
        only = [a.split("=", 1)[1] for a in sys.argv[1:] if a.startswith("--only=")]
        main_pbf(only[0].split(",") if only else None)
    else:
        main()
