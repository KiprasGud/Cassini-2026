"""WP00 national run: municipality slugs and the national aggregation (offline, fake area outputs)."""
import json
import sys

import geopandas as gpd
from shapely.geometry import box

import config

sys.path.insert(0, str(config.ROOT / "download"))
import prepare_areas  # noqa: E402
import run_national  # noqa: E402


def test_slugify():
    assert prepare_areas.slugify("Varėnos rajono savivaldybė") == "varenos-r"
    assert prepare_areas.slugify("Vilniaus miesto savivaldybė") == "vilniaus-m"
    assert prepare_areas.slugify("Kazlų Rūdos savivaldybė") == "kazlu-rudos"


def _meta(peak, masts_down, masts):
    series = [peak * min(1, h / 10) for h in range(37)]
    return {"area": "x", "storm": "s", "masts": masts, "people_in_area_model": 1000, "villages": 3,
            "expected_people_without_112": series, "expected_people_without_112_plan": [x / 2 for x in series],
            "peak_people_without_112": {"no_plan": peak, "plan": peak / 2}, "people_kept_connected": 10,
            "expected_masts_down": [masts_down] * 37, "masts_at_risk": 1, "crews": [{}],
            "provenance": {"power_lines": {"status": "REAL"}, "s1_change": {"status": "SIMULATED"}}}


def test_aggregate_sums_municipalities(tmp_path, monkeypatch):
    mun = gpd.GeoDataFrame({"name": ["A savivaldybė", "B savivaldybė", "C savivaldybė"],
                            "slug": ["a", "b", "c"]},
                           geometry=[box(500000, 6000000, 510000, 6010000), box(510000, 6000000, 520000, 6010000),
                                     box(520000, 6000000, 530000, 6010000)], crs=config.METRIC_CRS)
    monkeypatch.setattr(prepare_areas, "municipalities", lambda: mun)
    monkeypatch.setattr(config, "AREAS_ROOT", tmp_path / "areas")
    monkeypatch.setattr(run_national, "WEB", tmp_path / "web")
    for slug, peak, down, masts in (("a", 100, 2.0, 10), ("b", 50, 1.0, 10)):
        d = tmp_path / "areas" / f"lt-{slug}" / "web" / "data"
        d.mkdir(parents=True)
        (d / "meta.json").write_text(json.dumps(_meta(peak, down, masts)), encoding="utf-8")
        (d / "villages.geojson").write_text('{"type": "FeatureCollection", "features": []}', encoding="utf-8")
    nat = run_national.aggregate()
    assert nat["municipalities_run"] == 2 and nat["municipalities_total"] == 3
    assert nat["peak_people_without_112"]["no_plan"] == 150
    assert nat["peak_mast_share"] == 0.15
    assert nat["provenance_by_layer"]["power_lines"] == {"REAL": 2}
    rows = {r["slug"]: r for r in nat["municipalities"]}
    assert rows["c"]["status"] == "not run"
    assert (tmp_path / "web" / "m" / "a" / "villages.geojson").exists()
    g = gpd.read_file(tmp_path / "web" / "municipalities.geojson")
    assert set(g["slug"]) == {"a", "b", "c"} and g.crs.to_epsg() == 4326
