"""Run the full Mobile Signal Blackout Forecaster pipeline and write the web map data.

    python run_pipeline.py

Uses whatever is in data/raw/; every missing input falls back to a labelled simulation, and
web/data/meta.json records which layers are REAL / PARTIAL / INFERRED / SIMULATED.
"""
import json
import os
import sys
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if "--scenario" in sys.argv:  # must be set before config is imported (config reads CASSINI_SCENARIO)
    _i = sys.argv.index("--scenario")
    if _i + 1 < len(sys.argv):
        os.environ["CASSINI_SCENARIO"] = sys.argv[_i + 1]
import time

import numpy as np
import pandas as pd
import geopandas as gpd

import config
from blackout import sources as src
from blackout import model, dispatch, alerts, s1_change

PLAN_PARAM_KEYS = {"RISK_INTERCEPT": "RISK_INTERCEPT", "MOBILISE_H": "MOBILISE_H",
                   "B_FOREST": "B_FOREST", "B_GUST": "B_GUST", "B_SOIL": "B_SOIL",
                   "B_ELEV": "B_ELEV", "RESTORE_MEDIAN_H": "RESTORE_MEDIAN_H",
                   "TRAVEL_MULT": "PLAN_TRAVEL_MULT", "GEN_FAIL": "PLAN_GEN_FAIL",
                   "REFUEL": "PLAN_REFUEL", "FUEL_H": "PLAN_FUEL_H",
                   "STORM_FAILURE_CORRELATION": "STORM_FAILURE_CORRELATION",
                   "STORM_SPATIAL_CORRELATION": "STORM_SPATIAL_CORRELATION"}


def apply_calibration():
    """Contract C06: data/processed/calibration.json (WP06) overrides config parameters."""
    f = config.PROCESSED / "calibration.json"
    if not f.exists():
        return None
    cal = json.loads(f.read_text(encoding="utf-8"))
    params = cal.get("params", {})
    overrides = []
    for k, attr in PLAN_PARAM_KEYS.items():
        if k in params:
            overrides.append(f"{k}: {getattr(config, attr)} -> {params[k]}")
            setattr(config, attr, params[k])
    if isinstance(params.get("RISK_SLOPES"), dict):  # fitted slopes (WP06 calibrate.fit_line_risk)
        overrides.append(f"RISK_SLOPES -> {params['RISK_SLOPES']}")
        model.set_slopes(params["RISK_SLOPES"])
    dispatch.MOBILISE_H = config.MOBILISE_H
    src.note("calibration", "INFERRED", "WP06 calibration.json applied",
             "; ".join(overrides))
    return cal


def apply_operator_overrides():
    """serve.py re-plan: operator-entered mobilisation delay / fuel hours win over config and calibration."""
    ov = getattr(config, "OPERATOR_OVERRIDES", {})
    if not ov:
        return
    for attr, v in ov.items():
        setattr(config, attr, v)
    dispatch.MOBILISE_H = config.MOBILISE_H
    src.note("operator_input", "INFERRED", "operator-entered plan parameters",
             "; ".join(f"{k} = {v:g}" for k, v in ov.items()))


def apply_nodes(masts):
    """Contract C08 (WP08): a live village node on battery fixes battery_h of the masts it sits under."""
    from node import load_nodes
    nodes = load_nodes()  # None if data/processed/nodes.json is absent; registers provenance itself
    live = [n for n in (nodes or []) if not n.get("simulated", False) and not n.get("mains", True)]
    if live:
        from shapely.geometry import Point
        pts = gpd.GeoSeries([Point(n["lon"], n["lat"]) for n in live],
                            crs="EPSG:4326").to_crs(config.METRIC_CRS)
        masts["battery_fixed"] = False
        for n, pt in zip(live, pts):
            est_h = max(0.5, round(config.BATTERY_H[1] * n["battery_pct"] / 100.0, 1))
            distances = masts.geometry.distance(pt)
            if len(distances) and distances.min() <= 100:
                nearest = distances.idxmin()
                masts.loc[nearest, "battery_h"] = est_h
                masts.loc[nearest, "battery_fixed"] = True
    return nodes


def apply_grid_topology(masts, seg, feeders):
    """WP04 (blackout/grid.py): substation-to-mast feeder paths where the OSM grid connects them;
    k-nearest segments otherwise."""
    from blackout import grid
    if "feeder_id" in seg and seg["feeder_id"].notna().any() and hasattr(grid, "eso_feeders"):
        eso = grid.eso_feeders(masts, seg)
        n_eso = sum(1 for t in eso if t)
        feeders = [t if t else f for t, f in zip(eso, feeders)]
        masts["feeder_mapped"] = [len(f) > 0 for f in feeders]
        src.note("feeders", "REAL", "ESO feeder IDs (LINIJOS_ID): a mast depends on every segment of its feeder",
                 f"{n_eso} of {len(masts)} masts on an ESO feeder; k-nearest segments for the rest")
        return feeders
    topo = grid.feeders(masts, seg)
    if topo is None:
        return feeders
    n_topo = sum(1 for t in topo if t)
    old_lengths = [sum(float(seg.geometry.iloc[i].length) for i in f) for f in feeders if f]
    feeders = [t if t else f for t, f in zip(topo, feeders)]
    new_lengths = [sum(float(seg.geometry.iloc[i].length) for i in f) for f in feeders if f]
    masts["feeder_mapped"] = [len(f) > 0 for f in feeders]
    src.note("feeders", "INFERRED", "OSM grid topology (substation to mast) with k-nearest fallback",
             f"{n_topo} of {len(masts)} masts on a topological feeder path; "
             f"median k-nearest length {np.median(old_lengths) if old_lengths else 0:.0f} m, "
             f"median combined topology length {np.median(new_lengths) if new_lengths else 0:.0f} m")
    return feeders


def apply_backhaul_links(masts, path=None):
    """Load optional declared/inferred hub links; no missing link is assumed healthy."""
    path = path or config.RAW / "osm" / "backhaul_links.json"
    if not path.exists():
        src.note("backhaul", "PARTIAL", "no backhaul topology supplied", "dependencies unknown; no links modelled")
        return masts
    data = json.loads(path.read_text(encoding="utf-8"))
    source, links = data.get("source"), data.get("links")
    if not isinstance(source, str) or not source.startswith(("https://", "http://")) or not isinstance(links, list):
        raise ValueError("backhaul links require a source URL and links list")
    ids = set(masts["mast_id"])
    parents = {}
    for row in links:
        child, parent = row.get("child"), row.get("parent")
        if child not in ids or parent not in ids or child in parents:
            raise ValueError("backhaul links contain unknown or duplicate mast IDs")
        parents[child] = parent
    masts = masts.copy()
    masts["backhaul_parent"] = masts["mast_id"].map(parents)
    # Detect cycles before the Monte Carlo run.
    model.apply_backhaul_dependencies(np.zeros((len(masts), 1, 1), dtype=bool), masts)
    src.note("backhaul", "INFERRED", source, f"{len(parents)} supplied links; topology not independently validated")
    return masts


def fuel_runtime():
    """Use measured tank/consumption when both are provided, otherwise the stated runtime assumption."""
    tank, consumption = config.PLAN_TANK_L, config.PLAN_CONSUMPTION_LPH
    if tank is None and consumption is None:
        return float(config.PLAN_FUEL_H)
    if tank is None or consumption is None or not np.isfinite(tank) or not np.isfinite(consumption) or tank <= 0 or consumption <= 0:
        raise ValueError("fuel tank and consumption must both be positive finite values")
    return float(tank / consumption)


def to_web(gdf, name, cols):
    config.WEB_DATA.mkdir(parents=True, exist_ok=True)
    out = gdf[cols + ["geometry"]].to_crs("EPSG:4326")
    for c in cols:  # list columns -> JSON text (the web map parses them back)
        if len(out) and isinstance(out[c].iloc[0], (list, tuple, np.ndarray)):
            out[c] = out[c].apply(lambda v: json.dumps([round(float(x), 3) for x in v]))
    out.to_file(config.WEB_DATA / f"{name}.geojson", driver="GeoJSON", COORDINATE_PRECISION=5)
    print(f"  wrote {config.WEB_DATA.name}/{name}.geojson ({len(out)})")


def in_area(gdf):
    """Rows whose representative point lies in the municipality polygon (all rows without area.gpkg).
    Buffer-zone lines, masts and roads are modelled but exported only by the area that contains them."""
    area = src._osm("area")
    if area is None or not len(gdf):
        return np.ones(len(gdf), dtype=bool)
    return gdf.geometry.representative_point().within(area.union_all()).values


def build_model_state():
    """Load and simulate the same model inputs for the pipeline and calibration."""
    seg = src.power_segments()
    # WP02 (blackout/environment.py): CLMS tree cover and ERA5 storm forcing; old loaders as fallback
    from blackout import environment
    forest = environment.forest_fraction(seg)
    if forest is None:
        forest = src.forest_exposure(seg)
    forcing = environment.storm_forcing(seg)
    if forcing is not None:
        gust, onset, soil = forcing["gust_ms"], forcing["onset_h"], forcing["soil_z"]
    else:
        gust, onset = src.wind(seg)
        soil = src.soil_wetness(seg)
    observed_onset = environment.storm_onset_utc()
    if observed_onset is not None:
        difference = abs((pd.to_datetime(observed_onset, utc=True) - pd.to_datetime(config.STORM_START_UTC, utc=True)).total_seconds()) / 3600
        if difference >= 1:
            print(f"WARNING: model T+0 {config.STORM_START_UTC} differs from observed onset {observed_onset} by {difference:g} h")
    src.note("storm_time_used", "INFERRED", "configured model T+0", f"{config.STORM_START_UTC} UTC; {'forecast' if config.SCENARIO else 'observed'} onset: {observed_onset or 'unavailable'}")
    elev = src.elevation_z(seg)

    ch = None if config.SCENARIO == "today" else s1_change.change_raster()
    if config.SCENARIO == "today":
        src.note("s1_change", "SIMULATED", "not used for a forecast",
                 "Sentinel-1 needs a pass after the storm; there is no satellite image of the future")
        s1_damage = None
    elif ch is None:
        if not (config.RAW / "s1" / "pre.tif").exists() or not (config.RAW / "s1" / "post.tif").exists():
            src.note("s1_change", "SIMULATED", "not used", "run download/get_s1.py for post-storm correction")
        s1_damage = None
    else:
        s1_damage = s1_change.fraction_changed(seg, ch)

    masts = src.masts()
    villages = src.villages()
    fac = src.facilities()
    nodes = apply_nodes(masts)
    masts = apply_backhaul_links(masts)

    print("Modelling:")
    p_seg = model.line_risk(seg, forest, gust, soil, elev, s1_damage)
    if s1_damage is not None:
        baseline_p = model.line_risk(seg, forest, gust, soil, elev)
        src.note("s1_lines", "INFERRED", "dilated Sentinel-1 forest change near power lines",
                 f"{int((p_seg > baseline_p).sum())} segments raised; candidates require field validation")
    p10, p90 = model.risk_band(p_seg)
    terms = {k: np.round(v, 2) for k, v in model.risk_terms(forest, gust, soil, elev, seg).items()}
    seg = seg.assign(p_fail=p_seg.round(3), p_fail_p10=np.round(p10, 3), p_fail_p90=np.round(p90, 3),
                     forest=forest.round(2), gust=np.round(gust, 1), onset_h=np.round(onset, 1), **terms)
    # per-segment covariates for WP06's slope fit (calibrate.fit_line_risk), one table per area
    config.PROCESSED.mkdir(parents=True, exist_ok=True)
    pd.DataFrame({"vclass": seg["vclass"].values, "length_m": seg.length.values.round(1),
                  "forest": np.asarray(forest, float), "gust": np.asarray(gust, float),
                  "soil": np.asarray(soil, float), "elev": np.asarray(elev, float),
                  "age_old": seg["age_old"].values if "age_old" in seg else False,
                  "eso_flag": seg["eso_flag"].values if "eso_flag" in seg else False,
                  "in_area": in_area(seg), "p_fail": p_seg}).to_parquet(config.PROCESSED / (
                      "segments_plan.parquet" if getattr(config, "DEPOT_INVENTORY", None)  # serve.py re-plan
                      else "segments.parquet" if not config.SCENARIO else f"segments_{config.SCENARIO}.parquet"))
    masts, feeders = model.map_masts_to_feeders(masts, seg)
    feeders = apply_grid_topology(masts, seg, feeders)
    T, down, masts = model.simulate(seg, p_seg, onset, masts, feeders)
    vill, covers = model.village_silence(villages, masts, down, T, fac)
    return dict(seg=seg, forest=forest, gust=gust, onset=onset, soil=soil, elev=elev, ch=ch,
                s1_damage=s1_damage, masts=masts, villages=villages, fac=fac, nodes=nodes,
                p_seg=p_seg, feeders=feeders, T=T, down=down, vill=vill, covers=covers)


def main():
    t0 = time.time()
    print(f"== {config.AREA_NAME} | {config.STORM_NAME} ==")
    print("Loading inputs:")
    cal = apply_calibration()
    apply_operator_overrides()
    state = build_model_state()
    seg, forest, gust, onset, soil, elev = (state[k] for k in ("seg", "forest", "gust", "onset", "soil", "elev"))
    ch, s1_damage, masts, villages, fac, nodes = (state[k] for k in ("ch", "s1_damage", "masts", "villages", "fac", "nodes"))
    p_seg, feeders, T, down, vill, covers = (state[k] for k in ("p_seg", "feeders", "T", "down", "vill", "covers"))
    hours = np.arange(0, 37)
    masts["p_down_series"] = [list(np.round(down[m][:, np.searchsorted(T, hours)].mean(0), 2))
                              for m in range(len(masts))]

    print("Dispatch:")
    G = src.load_roads_graph()
    forest_gdf = src._osm("forest")
    block = dispatch.blocked_edges(G, seg, p_seg, forest_gdf, ch, gust=gust, soil=soil)
    depots = src.depots(fac, vill)
    from blackout import calibrate
    dispatch.MOBILISE_H = config.MOBILISE_H
    G_plan = calibrate.scale_travel_time(G, config.PLAN_TRAVEL_MULT)
    routes, crews = dispatch.dispatch(G_plan, masts, vill, covers, depots, block, down=down, T=T)

    # Plan effect: re-run the village forecast with generators powering the served masts
    # (WP06 realism: generator failures, fuel unless crews refuel, OSNMA-failed crews excluded)
    eff, n_excluded = routes, 0
    if len(routes) and config.PLAN_EXCLUDE_UNVERIFIED_CREWS:
        bad = ~routes["osnma"].astype(str).str.startswith("AUTHENTICATED")
        eff, n_excluded = routes[~bad], int(bad.sum())
    n_excluded_crews = sum(not str(c["osnma"]).startswith("AUTHENTICATED") for c in crews) if config.PLAN_EXCLUDE_UNVERIFIED_CREWS else 0
    fuel_h = fuel_runtime()
    refuel_visits, refuel_events = ({}, [])
    if config.PLAN_REFUEL:
        H = dispatch.routing_graph(G_plan, block)
        refuel_visits, refuel_events = dispatch.schedule_refuels(H, eff, crews, masts, fuel_h, float(T[-1]))
    down_plan = calibrate.apply_plan_realistic(down, T, masts, eff, fuel_h=fuel_h,
                                               gen_fail=config.PLAN_GEN_FAIL, refuel_visits=refuel_visits)
    p_plan, p24_plan, any_np, any_p = model.plan_effect(vill, covers, down, down_plan, T)
    vill["p_series_plan"] = [list(np.round(x, 2)) for x in p_plan]
    vill["p_silent_24h_plan"] = p24_plan.round(3)
    masts["p_down_series_plan"] = [list(np.round(down_plan[m][:, np.searchsorted(T, hours)].mean(0), 2))
                                   for m in range(len(masts))]
    n_late = int((~routes["on_time"].astype(bool)).sum()) if len(routes) else 0
    src.note("dispatch_effect", "INFERRED",
             "model re-run with generators powering served masts from crew arrival",
             f"{len(routes)} masts served ({n_late} after battery deadline); "
             + f"fuel {fuel_h:.0f} h; {len(refuel_events)} scheduled refuel visits"
             + f"; {config.PLAN_GEN_FAIL:.0%} of generators fail; crews leave at T+{config.MOBILISE_H:g} h; "
             f"travel x{config.PLAN_TRAVEL_MULT:g}; {n_excluded_crews} unauthenticated crews excluded")
    alert_list = alerts.build_alerts(vill, fac, routes=eff, covers=covers, masts=masts)
    n_eta = sum(a.get("alert_type") == "reachable_eta" for a in alert_list)
    src.note("ewss_alerts", "SIMULATED", "village alerts with CAMF fields (EWSS not operational)",
             f"{len(alert_list)} village alerts ({n_eta} reachable with crew ETA, "
             f"{len(alert_list) - n_eta} unreachable with nearest help point)")
    # WP07 (blackout/ewss.py): each alert also encoded as a 122-bit CAMF Issue 1.2 message (structured
    # draft: provider ID and library version are placeholders; no official test vector exists)
    from blackout import ewss
    ll = vill.set_index("village_id").geometry.to_crs("EPSG:4326")
    for a in alert_list:
        p = ll.get(a["area"]["village_id"])
        if p is not None:
            a["lon"], a["lat"] = round(float(p.x), 6), round(float(p.y), 6)
    ewss.annotate(alert_list, sent_utc=config.STORM_START_UTC)  # adds a["camf_hex"], notes ewss_camf

    print("Export:")
    line_cols = ["seg_id", "vclass", "class_inferred", "voltage", "p_fail", "p_fail_p10", "p_fail_p90",
                 "forest", "gust", "onset_h", "c_forest", "c_gust", "c_soil", "c_elev", "c_age", "c_eso",
                 "feeder_id", "age_old", "eso_flag"]
    to_web(seg[(seg.p_fail >= config.LINES_EXPORT_MIN_P).values & in_area(seg)], "lines", [c for c in line_cols if c in seg])
    masts_in = in_area(masts)
    to_web(masts[masts_in], "masts", ["mast_id", "operator", "source", "n_cells", "coverage_m", "battery_h",
                            "p_grid_loss",
                            "p_silent_any", "deadline_h", "feeder_mapped", "p_down_series",
                            "p_down_series_plan"])
    to_web(vill, "villages", ["village_id", "name", "place", "population", "n_masts_covering",
                              "baseline_no_coverage", "p_silent_12h", "p_silent_24h",
                              "median_silent_start_h", "expected_silent_h", "vulnerability",
                              "priority", "p_series", "p_series_plan", "p_silent_24h_plan"])
    if not len(routes):
        (config.WEB_DATA / "routes.geojson").write_text('{"type": "FeatureCollection", "features": []}',
                                                        encoding="utf-8")
    else:
        to_web(routes, "routes", ["crew", "depot", "seq", "mast_id", "operator", "depart_h",
                                  "arrive_h", "deadline_h", "on_time", "people_value", "osnma",
                                  "avoided_blocks", "avoided_p_max", "avoided_ids", "detour_min", "crossed_ids"])
    # detours (C09 optional): the naive fastest path a crew did NOT take because it crosses likely blocked roads
    det = routes[routes["naive_coords"].notna()] if len(routes) and "naive_coords" in routes else routes.iloc[0:0]
    if len(det):
        from shapely.geometry import LineString as _LS
        det = gpd.GeoDataFrame(det.drop(columns="geometry").assign(
            geometry=[_LS(c) for c in det["naive_coords"]]), geometry="geometry", crs=routes.crs)
        to_web(det, "detours", ["crew", "mast_id", "avoided_blocks", "avoided_p_max", "avoided_ids", "detour_min"])
    else:
        (config.WEB_DATA / "detours.geojson").write_text('{"type": "FeatureCollection", "features": []}',
                                                         encoding="utf-8")
    to_web(depots.assign(name=depots["name"].astype(str)), "depots",
           ["name", "kind", "municipality", "source", "crews"])
    if len(block):
        e = block[in_area(block)].reset_index()
        # one feature per road and kind: a two-way road is two directed graph edges (u->v, v->u)
        key = e.apply(lambda r: (frozenset((r["u"], r["v"])), r["kind"]), axis=1)
        e = e[~key.duplicated()]
        e = e.assign(blocked=e["kind"].isin(dispatch.HARD_KINDS),
                     p_block=e["p_block"].astype(float).round(2),
                     cleared_by_h=e["cleared_by_h"].astype(float).round(1),
                     reason=e["reason"] if "reason" in e else None,
                     block_id=[dispatch.block_pair_id(u, v) for u, v in zip(e["u"], e["v"])])
        to_web(e, "blocked_roads", ["block_id", "kind", "p_block", "cleared_by_h", "blocked", "reason"])
    else:  # never leave a previous run's blocked roads on the map
        (config.WEB_DATA / "blocked_roads.geojson").write_text(
            '{"type": "FeatureCollection", "features": []}', encoding="utf-8")
    s1_images = None
    empty_fc = '{"type": "FeatureCollection", "features": []}'
    if ch is not None:
        to_web(s1_change.changed_points(ch).to_crs(config.METRIC_CRS).assign(c=1), "s1_change", ["c"])
        # national runs: only the detailed area gets its own images; the others use the national
        # Sentinel-1 overview (web/data/s1_lt/, download/get_s1_national.py) to keep web/data small
        if os.environ.get("CASSINI_S1_PNG", "1") != "0":
            s1_images = s1_change.render_pngs(config.WEB_DATA, config.BBOX)
    else:  # no Sentinel-1 scenes for this area: an empty layer, so the page gets no 404
        (config.WEB_DATA / "s1_change.geojson").write_text(empty_fc, encoding="utf-8")
    (config.WEB_DATA / "alerts.json").write_text(json.dumps(alert_list, ensure_ascii=False, indent=1),
                                                 encoding="utf-8")
    # contract C08; always written ([] without nodes) so the page gets no 404 for the optional layer
    (config.WEB_DATA / "nodes.json").write_text(json.dumps(nodes or [], ensure_ascii=False, indent=1),
                                                encoding="utf-8")
    osnma = dispatch.load_osnma_status()
    track = config.PROCESSED / "osnma_track.geojson"  # contract C01
    if track.exists():
        (config.WEB_DATA / "osnma_track.geojson").write_text(track.read_text(encoding="utf-8"),
                                                              encoding="utf-8")

    pop = vill["population"].values
    # unrounded no-plan series, same precision as the plan series (WP06 bug B1)
    series = model._silence_stats(down, covers, T)[0]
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
        "people_hours_avoided_0_36": int(round(np.trapezoid(no_plan - with_plan, dx=1))),
        "people_kept_connected": int(round((pop * (any_np - any_p)).sum())),
        "headline_intervals": model.headline_intervals(vill, covers, down, down_plan, T),
        "villages": int(len(vill)), "masts": int(masts_in.sum()), "line_segments": int(len(seg)),
        "masts_modelled": int(len(masts)),
        # expected number of masts off air per hour, masts inside the area (national mast share = sum / sum)
        "expected_masts_down": [round(float(x), 2) for x in
                                down[masts_in][:, :, np.searchsorted(T, hours)].mean(axis=1).sum(axis=0)],
        "masts_at_risk": int((masts.loc[masts_in, "p_silent_any"] >= 0.2).sum()),
        "people_in_area_model": int(pop.sum()),
        "baseline_no_coverage_villages": int(vill["baseline_no_coverage"].sum()),
        # people in villages with no mapped mast within coverage: unknown, NOT counted in the series
        "people_without_mapped_coverage": int(pop[vill["baseline_no_coverage"].values].sum()),
        "plan_assumptions": {"refuel": bool(config.PLAN_REFUEL),
                             "depot_inventory": src.PROVENANCE.get("depot_inventory"),
                             "fuel_h": fuel_h, "tank_l": config.PLAN_TANK_L,
                             "consumption_l_per_h": config.PLAN_CONSUMPTION_LPH, "refuel_visits": refuel_events,
                             "generator_failure": config.PLAN_GEN_FAIL, "mobilise_h": config.MOBILISE_H,
                             "travel_mult": config.PLAN_TRAVEL_MULT,
                             "crews_by_station_kind": config.CREWS_BY_KIND,
                             "road_clear_median_h": config.ROAD_CLEAR_MEDIAN_H,
                             "forecast_block_delay": f"travel time x min(1/(1-p_block), {dispatch.MAX_SLOWDOWN:g})",
                             "osnma_failed_crews_excluded": bool(config.PLAN_EXCLUDE_UNVERIFIED_CREWS)},
        "osnma_unauthenticated_crews_excluded": n_excluded_crews,
        "plan_range": (cal or {}).get("metrics", {}).get("peak_people_plan_range"),
        "osnma": osnma,
        "crews": [{k: c[k] for k in ("crew", "depot", "osnma", "return_h")} for c in crews],
        "blocked_roads_by_kind": {str(k): int(v) for k, v in
                                  (block.reset_index().assign(r=lambda d: d.apply(
                                      lambda x: frozenset((x["u"], x["v"])), axis=1))
                                   .drop_duplicates(["r", "kind"])["kind"].value_counts().items()
                                   if len(block) else [])},
        "s1_images": s1_images,
        "scenario": ({"kind": "forecast", **config.FORECAST_META} if config.SCENARIO == "today" else None),
        "detours": {"legs": int((routes["avoided_blocks"] > 0).sum()) if len(routes) and "avoided_blocks" in routes else 0,
                    "blocks_avoided": int(len({i for ids in (routes["avoided_ids"] if len(routes) and "avoided_ids" in routes else [])
                                               for i in str(ids).split(",") if i})),
                    "crossed": int(len({i for ids in (routes["crossed_ids"] if len(routes) and "crossed_ids" in routes else [])
                                        for i in str(ids).split(",") if i})),
                    "min_p_block": dispatch.DETOUR_MIN_P},
        # the page loads national.json / municipalities.geojson only when this is set (C09 v2)
        "national": "national.json" if (config.WEB_DATA / "national.json").exists() else None,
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
    print("Open the map:  python serve.py   ->  http://127.0.0.1:8765  (static: python -m http.server 8000 --directory web)")


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description="Mobile Signal Blackout Forecaster pipeline")
    ap.add_argument("--scope", choices=["district", "national"], default="district",
                    help="district: config.py / CASSINI_PROFILE area (default); national: all 60 "
                         "municipalities via run_national.py")
    ap.add_argument("--workers", type=int, default=4, help="parallel municipality runs (national)")
    ap.add_argument("--scenario", choices=["forecast", "today"], help="forecast (alias today): run on "
                    "<RAW>/forecast (download/get_forecast.py) and write <WEB_DATA>/scenarios/today/")
    a = ap.parse_args()
    if a.scope == "national":
        import run_national
        run_national.main(["--workers", str(a.workers)])
    else:
        main()
