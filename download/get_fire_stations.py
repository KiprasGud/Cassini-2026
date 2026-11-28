"""National fire-station list for Lithuania -> data/raw/fire/fire_stations.gpkg (PLAN_V2 C1).

    python download/get_fire_stations.py [--no-geocode]

1. OSM amenity=fire_station for all of Lithuania (Overpass, ODbL), centroids.
2. Municipalities (OSM admin_level=5) to tag each station with its municipality.
3. PAGD units from the PAGD incidents dataset (data.gov.lt 2793, CC BY 4.0). Its `pagd_padalinys` field
   names the municipal unit ("Utenos r. sav."), not individual stations, so matching is per municipality:
   a station in a municipality that PAGD lists gets source "osm+pagd".
4. A municipality with no OSM station gets its PAGD unit geocoded with Nominatim (1 request/s, generic
   User-Agent) and source "geocoded". Every geocoded row is printed for a human check (docs/DATA.md).
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import geopandas as gpd
import pandas as pd
import requests
from shapely.geometry import Point, shape

import config
from blackout.sources import station_kind

UA = {"User-Agent": "112-blackout-forecaster/0.2 (CASSINI hackathon research prototype)"}
OVERPASS = "https://overpass-api.de/api/interpreter"
PAGD_API = "https://get.data.gov.lt/datasets/gov/pagd/ivykiu_suvestine/Ivykis"
OUT = config.ROOT / "data" / "raw" / "fire" / "fire_stations.gpkg"
MUNI_OUT = config.ROOT / "data" / "raw" / "osm_lt" / "municipalities.gpkg"


def overpass(q: str) -> list[dict]:
    for attempt in range(4):
        r = requests.post(OVERPASS, data={"data": q}, headers=UA, timeout=600)
        if r.status_code == 200:
            return r.json()["elements"]
        time.sleep(30 * (attempt + 1))
    r.raise_for_status()


def osm_stations() -> gpd.GeoDataFrame:
    el = overpass('[out:json][timeout:300];area["ISO3166-1"="LT"][admin_level=2]->.lt;'
                  'nwr["amenity"="fire_station"](area.lt);out center tags;')
    rows = []
    for e in el:
        lat, lon = (e["lat"], e["lon"]) if "lat" in e else (e["center"]["lat"], e["center"]["lon"])
        t = e.get("tags", {})
        rows.append({"osm_id": f"{e['type']}/{e['id']}", "name": t.get("name"),
                     "addr_city": t.get("addr:city"), "geometry": Point(lon, lat)})
    return gpd.GeoDataFrame(rows, crs="EPSG:4326")


def municipalities() -> gpd.GeoDataFrame:
    """OSM admin_level=5 (savivaldybės), 60 polygons; cached in data/raw/osm_lt/."""
    if MUNI_OUT.exists():
        return gpd.read_file(MUNI_OUT)
    import osmnx as ox
    ox.settings.requests_timeout = 600
    g = ox.features_from_place("Lithuania", {"boundary": "administrative", "admin_level": "5"})
    g = g[g.geom_type.isin(["Polygon", "MultiPolygon"])].reset_index()
    g = g[["name", "geometry"]].copy()
    MUNI_OUT.parent.mkdir(parents=True, exist_ok=True)
    g.to_file(MUNI_OUT, driver="GPKG")
    return g


def pagd_units() -> set[str]:
    """Distinct PAGD municipal units seen on 22 Aug 2026 (storm day)."""
    units, url = set(), f"{PAGD_API}?korteles_data='2026-08-22'&select(pagd_padalinys)&limit(5000)"
    while url:
        r = requests.get(url, headers=UA, timeout=120)
        r.raise_for_status()
        js = r.json()
        units |= {d["pagd_padalinys"] for d in js["_data"] if d.get("pagd_padalinys")}
        nxt = js.get("_page", {}).get("next")
        url = f"{PAGD_API}?korteles_data='2026-08-22'&select(pagd_padalinys)&limit(5000)&page('{nxt}')" if nxt else None
    return units


def _muni_key(name: str) -> str:
    """'Varėnos rajono savivaldybė' and 'Varėnos r. sav.' -> 'varėnos r'."""
    n = str(name).lower().replace("rajono", "r.").replace("savivaldybė", "").replace("sav.", "")
    return n.replace("miesto", "m.").replace(".", "").strip()


def geocode(q: str):
    r = requests.get("https://nominatim.openstreetmap.org/search", headers=UA, timeout=60,
                     params={"q": q, "format": "jsonv2", "limit": 1, "countrycodes": "lt"})
    time.sleep(1.1)
    js = r.json() if r.status_code == 200 else []
    return (float(js[0]["lon"]), float(js[0]["lat"])) if js else None


def main(no_geocode: bool = False):
    st = osm_stations()
    print(f"OSM fire stations: {len(st)} ({st['name'].notna().sum()} named)")
    mun = municipalities().to_crs("EPSG:4326")
    st = gpd.sjoin(st, mun.rename(columns={"name": "municipality"}), how="left",
                   predicate="within").drop(columns="index_right")
    st = st[~st.index.duplicated()]
    try:
        units = pagd_units()
    except requests.RequestException as e:
        print(f"PAGD API unavailable ({e}); municipality matching skipped")
        units = set()
    keys = {_muni_key(u): u for u in units}
    st["pagd_unit"] = st["municipality"].map(lambda m: keys.get(_muni_key(m)) if pd.notna(m) else None)
    st["source"] = ["osm+pagd" if u else "osm" for u in st["pagd_unit"]]
    st["kind"] = st["name"].map(station_kind)
    covered = set(st["municipality"].dropna())
    extra = []
    for m in sorted(set(mun["name"]) - covered):
        unit = keys.get(_muni_key(m))
        stem = m.replace(" savivaldybė", "").replace(" rajono", "").replace(" miesto", "")
        ll, how = None, ""
        for q, how in ((f"{stem} priešgaisrinė gelbėjimo tarnyba", "station"),
                       (f"{stem} ugniagesių komanda", "station"), (m, "municipal centre, approximate")):
            ll = None if no_geocode else geocode(q)
            if ll is not None:
                break
        if ll is None:
            print(f"  no station and no geocode for {m}")
            continue
        extra.append({"osm_id": None, "name": f"{stem} PGT (geocoded: {how})",
                      "addr_city": None, "municipality": m, "pagd_unit": unit, "source": "geocoded",
                      "kind": "PGT", "geometry": Point(*ll)})
        print(f"  geocoded (check by hand): {extra[-1]['name']} -> {ll[1]:.5f}, {ll[0]:.5f}")
    if extra:
        st = pd.concat([st, gpd.GeoDataFrame(extra, crs="EPSG:4326")], ignore_index=True)
    st["crews"] = st["kind"].map(config.CREWS_BY_KIND).fillna(config.CREWS_PER_DEPOT).astype(int)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    st.to_crs(config.METRIC_CRS).to_file(OUT, driver="GPKG")
    n_mun = st["municipality"].nunique()
    print(f"wrote {OUT.relative_to(config.ROOT)}: {len(st)} stations in {n_mun} of {len(mun)} municipalities; "
          + ", ".join(f"{k} {v}" for k, v in st["kind"].value_counts().items()))


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--no-geocode", action="store_true", help="skip Nominatim for uncovered municipalities")
    main(ap.parse_args().no_geocode)
