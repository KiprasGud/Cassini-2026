"""Run the full 112 Blackout Forecaster pipeline and write the web map data.

    python run_pipeline.py

Uses whatever is in data/raw/; every missing input falls back to a labelled simulation, and
web/data/meta.json records which layers are REAL / PARTIAL / INFERRED / SIMULATED.
"""
import json
import sys
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
import time

import numpy as np
import pandas as pd
import geopandas as gpd

import config
from blackout import sources as src
from blackout import model, dispatch, alerts, s1_change


def to_web(gdf, name, cols):
    config.WEB_DATA.mkdir(parents=True, exist_ok=True)
    out = gdf[cols + ["geometry"]].to_crs("EPSG:4326")
    for c in cols:  # list columns -> JSON text (the web map parses them back)
        if len(out) and isinstance(out[c].iloc[0], (list, tuple, np.ndarray)):
            out[c] = out[c].apply(lambda v: json.dumps([round(float(x), 3) for x in v]))
    out.to_file(config.WEB_DATA / f"{name}.geojson", driver="GeoJSON", COORDINATE_PRECISION=5)
    print(f"  wrote web/data/{name}.geojson ({len(out)})")


def main():
    t0 = time.time()
    print(f"== {config.AREA_NAME} | {config.STORM_NAME} ==")
    print("Loading inputs:")
    seg = src.power_segments()
    forest = src.forest_exposure(seg)
    gust, onset = src.wind(seg)
    soil = src.soil_wetness(seg)
    elev = src.elevation_z(seg)

    ch = s1_change.change_raster()
    if ch is None:
        src.note("s1_change", "SIMULATED", "not used", "run download/get_s1.py for post-storm correction")
        s1_damage = None
    else:
        s1_damage = s1_change.fraction_changed(seg, ch)

    masts = src.masts()
    villages = src.villages()
    fac = src.facilities()

    print("Modelling:")
    p_seg = model.line_risk(seg, forest, gust, soil, elev, s1_damage)
    seg = seg.assign(p_fail=p_seg.round(3), forest=forest.round(2), gust=np.round(gust, 1),
                     onset_h=np.round(onset, 1))
    masts, feeders = model.map_masts_to_feeders(masts, seg)
    T, down, masts = model.simulate(seg, p_seg, onset, masts, feeders)
    vill, covers = model.village_silence(villages, masts, down, T, fac)
    hours = np.arange(0, 37)
    masts["p_down_series"] = [list(np.round(down[m][:, np.searchsorted(T, hours)].mean(0), 2))
                              for m in range(len(masts))]

    print("Dispatch:")
    G = src.load_roads_graph()
    forest_gdf = src._osm("forest")
    block = dispatch.blocked_edges(G, seg, p_seg, forest_gdf, ch)
    depots = None
    if fac is not None and "amenity" in fac:
        depots = fac[fac["amenity"] == "fire_station"]
    if depots is None or not len(depots):
        depots = vill[vill["place"] == "town"].assign(name=lambda d: d["name"] + " (depot)")
        src.note("depots", "SIMULATED", "town centres used as crew depots")
    else:
        src.note("depots", "REAL", "OpenStreetMap fire stations as crew depots")
    routes, crews = dispatch.dispatch(G, masts, vill, covers, depots, block)

    # Plan effect: re-run the village forecast with generators powering the served masts
    down_plan = model.apply_plan(down, T, masts, routes)
    p_plan, p24_plan, any_np, any_p = model.plan_effect(vill, covers, down, down_plan, T)
    vill["p_series_plan"] = [list(np.round(x, 2)) for x in p_plan]
    vill["p_silent_24h_plan"] = p24_plan.round(3)
    masts["p_down_series_plan"] = [list(np.round(down_plan[m][:, np.searchsorted(T, hours)].mean(0), 2))
                                   for m in range(len(masts))]
    n_late = int((~routes["on_time"].astype(bool)).sum()) if len(routes) else 0
    src.note("dispatch_effect", "INFERRED",
             "model re-run with generators powering served masts from crew arrival",
             f"{len(routes)} masts served ({n_late} after battery deadline); fuel assumed to last 36 h")
    alert_list = alerts.build_alerts(vill, fac)
    src.note("ewss_alerts", "SIMULATED", "CAMF-like JSON (EWSS not operational)",
             f"{len(alert_list)} village alerts")

    print("Export:")
    to_web(seg[seg.p_fail >= 0.02], "lines", ["seg_id", "vclass", "p_fail", "forest", "gust", "onset_h"])
    to_web(masts, "masts", ["mast_id", "operator", "coverage_m", "battery_h", "p_grid_loss",
                            "p_silent_any", "deadline_h", "feeder_mapped", "p_down_series",
                            "p_down_series_plan"])
    to_web(vill, "villages", ["village_id", "name", "place", "population", "n_masts_covering",
                              "baseline_no_coverage", "p_silent_12h", "p_silent_24h",
                              "median_silent_start_h", "expected_silent_h", "vulnerability",
                              "priority", "p_series", "p_series_plan", "p_silent_24h_plan"])
    if len(routes):
        to_web(routes, "routes", ["crew", "depot", "seq", "mast_id", "operator", "depart_h",
                                  "arrive_h", "deadline_h", "on_time", "people_value", "osnma"])
    to_web(depots.assign(name=depots["name"].astype(str)), "depots", ["name"])
    if block:
        import osmnx as ox
        e = ox.graph_to_gdfs(G, nodes=False).loc[block].reset_index()[["geometry"]]
        to_web(e.assign(blocked=True), "blocked_roads", ["blocked"])
    s1_images = None
    if ch is not None:
        to_web(s1_change.changed_points(ch).to_crs(config.METRIC_CRS).assign(c=1), "s1_change", ["c"])
        s1_images = s1_change.render_pngs(config.WEB_DATA, config.BBOX)
    (config.WEB_DATA / "alerts.json").write_text(json.dumps(alert_list, ensure_ascii=False, indent=1),
                                                 encoding="utf-8")

    pop = vill["population"].values
    series = np.array(vill["p_series"].tolist())
    no_plan = (series * pop[:, None]).sum(0)
    with_plan = (p_plan * pop[:, None]).sum(0)
    meta = {
        "area": config.AREA_NAME, "bbox": config.BBOX, "storm": config.STORM_NAME,
        "storm_start_utc": config.STORM_START_UTC, "simulations": config.N_SIMULATIONS,
        "hours": list(range(37)),
        "expected_people_without_112": [int(round(x)) for x in no_plan],
        # with the dispatch plan applied (model output, see docs/MODEL.md "4b. Plan effect")
        "expected_people_without_112_plan": [int(round(x)) for x in with_plan],
        "peak_people_without_112": {"no_plan": int(round(no_plan.max())),
                                    "plan": int(round(with_plan.max()))},
        "people_hours_avoided_0_36": int(round((no_plan - with_plan).sum())),
        "people_kept_connected": int(round((pop * (any_np - any_p)).sum())),
        "villages": int(len(vill)), "masts": int(len(masts)), "line_segments": int(len(seg)),
        "people_in_area_model": int(pop.sum()),
        "baseline_no_coverage_villages": int(vill["baseline_no_coverage"].sum()),
        "crews": [{k: c[k] for k in ("crew", "depot", "osnma")} for c in crews],
        "s1_images": s1_images,
        "provenance": src.PROVENANCE,
        "generated_utc": pd.Timestamp.now("UTC").isoformat(),
    }
    (config.WEB_DATA / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1),
                                               encoding="utf-8")
    print(f"Done in {time.time() - t0:.0f} s. Peak expected people without 112: "
          f"{max(meta['expected_people_without_112'])}")
    print(f"With the dispatch plan: peak {meta['peak_people_without_112']['plan']}, "
          f"{meta['people_hours_avoided_0_36']} people-hours without 112 avoided (0-36 h), "
          f"{meta['people_kept_connected']} people kept connected")
    print("Open the map:  python -m http.server 8000 --directory web   ->  http://localhost:8000")


if __name__ == "__main__":
    main()
