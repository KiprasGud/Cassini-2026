"""Regenerate the tiny WP03 fixtures (synthetic, real file formats). Run from the repo root:
    python tests/fixtures/wp03/make_fixtures.py
246.csv.gz  - OpenCelliD export format (header row, 14 columns), 20 rows near Varena.
246_noheader.csv.gz - the same rows without header (OpenCelliD exports are seen both ways).
masts.gpkg  - OSM masts with the tag columns get_osm.py keeps plus communication:television/radio.
"""
import gzip
from pathlib import Path

import geopandas as gpd
from shapely.geometry import Point

HERE = Path(__file__).resolve().parent
HEADER = "radio,mcc,net,area,cell,unit,lon,lat,range,samples,changeable,created,updated,averageSignal"

# site A (24.5700, 54.2100): Telia 3 cells + Bite 2 cells + Tele2 2 cells, all on one OSM mast
# site B (24.7000, 54.3000): Telia 2 cells, spread ~150 m (single-linkage -> one site); no OSM mast
# site C (24.4000, 54.1000): Tele2 3 cells, ranges 800 m -> clipped to 1500 m
# site D (24.9000, 54.4000): Bite 2 cells, ranges 20000 m -> clipped to 10000 m
# site E (24.7000, 54.3060): Telia 1 cell ~670 m from B -> separate site
# noise: net 5 (non-public), mcc 247, outside bbox
ROWS = [
    ("LTE", 246, 1, 100, 1, 0, 24.5700, 54.2100, 4000, 50),
    ("LTE", 246, 1, 100, 2, 0, 24.5702, 54.2101, 5000, 40),
    ("GSM", 246, 1, 100, 3, 0, 24.5698, 54.2099, 6000, 30),
    ("LTE", 246, 2, 200, 11, 0, 24.5701, 54.2102, 3000, 20),
    ("UMTS", 246, 2, 200, 12, 0, 24.5699, 54.2098, 3500, 15),
    ("LTE", 246, 3, 300, 21, 0, 24.5703, 54.2100, 7000, 12),
    ("NR", 246, 3, 300, 22, 0, 24.5697, 54.2101, 7000, 5),
    ("LTE", 246, 1, 101, 4, 0, 24.7000, 54.3000, 2500, 8),
    ("LTE", 246, 1, 101, 5, 0, 24.7020, 54.3005, 3500, 9),
    ("LTE", 246, 3, 301, 23, 0, 24.4000, 54.1000, 800, 7),
    ("LTE", 246, 3, 301, 24, 0, 24.4001, 54.1001, 800, 6),
    ("GSM", 246, 3, 301, 25, 0, 24.4002, 54.0999, 0, 4),
    ("LTE", 246, 2, 201, 13, 0, 24.9000, 54.4000, 20000, 3),
    ("LTE", 246, 2, 201, 14, 0, 24.9001, 54.4001, 20000, 3),
    ("LTE", 246, 1, 102, 6, 0, 24.7000, 54.3060, 4000, 2),
    ("LTE", 246, 5, 500, 31, 0, 24.6000, 54.2500, 1000, 2),
    ("LTE", 247, 1, 600, 41, 0, 24.6000, 54.2500, 1000, 2),
    ("LTE", 246, 1, 103, 7, 0, 21.1000, 55.7000, 3000, 2),
    ("GSM", 246, 2, 202, 15, 0, 25.5000, 54.6000, 3000, 2),
    ("LTE", 246, 3, 302, 26, 0, 23.0000, 54.0000, 3000, 2),
]


def _lines():
    return [",".join(map(str, r)) + ",1,1500000000,1700000000,0" for r in ROWS]


def main():
    with gzip.open(HERE / "246.csv.gz", "wt", newline="\n") as f:
        f.write(HEADER + "\n" + "\n".join(_lines()) + "\n")
    with gzip.open(HERE / "246_noheader.csv.gz", "wt", newline="\n") as f:
        f.write("\n".join(_lines()) + "\n")
    osm = [  # man_made, tower:type, mobile, tv, radio, operator, lon, lat, expectation
        ("mast", "communication", None, None, None, None, 24.5710, 54.2105),      # merges with site A
        ("mast", "communication", "yes", None, None, "Telia", 24.8000, 54.2000),  # OSM-only, Telia tag
        ("mast", None, None, None, None, None, 24.8500, 54.2500),                 # OSM-only unknown
        ("tower", "communication", None, "yes", None, None, 24.6500, 54.1500),    # TV tower -> drop
        ("mast", "communication", None, None, "yes", None, 24.6600, 54.1600),     # radio -> drop
        ("tower", "communication", None, None, None, "Telecentras", 24.6700, 54.1700),  # broadcaster
        ("tower", "observation", None, None, None, None, 24.6800, 54.1800),       # not a candidate type
        ("mast", "lighting", None, None, None, None, 24.6900, 54.1900),           # lighting -> drop
        ("mast", "communication", None, None, None, "MTS;VELCOM", 24.1000, 53.9500),  # Belarus -> drop
    ]
    g = gpd.GeoDataFrame(
        [{"man_made": a, "tower:type": b, "communication:mobile_phone": c,
          "communication:television": d, "communication:radio": e, "operator": o, "name": None}
         for a, b, c, d, e, o, *_ in osm],
        geometry=[Point(x, y) for *_, x, y in osm], crs="EPSG:4326")
    g.to_file(HERE / "masts.gpkg", driver="GPKG")


if __name__ == "__main__":
    main()
