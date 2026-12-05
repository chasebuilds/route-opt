import csv
import io
import json

import pytest

from route_opt.api import solve
from route_opt.generate import demo_instance
from route_opt.html_report import render_html
from route_opt.output import CSV_FIELDS, to_csv, to_geojson, to_json, to_markdown, to_text


@pytest.fixture(scope="module")
def plan():
    return solve(demo_instance(), iterations=300, seed=1)


def test_json_structure(plan):
    d = json.loads(to_json(plan))
    assert d["violations"] == []
    assert d["stops_served"] + len(d["unassigned"]) == len(plan.instance.stops)
    r = d["routes"][0]
    assert {"vehicle", "stops", "timeline", "distance_km", "cost", "break"} <= set(r)
    assert len(r["timeline"]) == len(r["stops"])
    assert {u["reason"] for u in d["unassigned"]} == {"capacity", "window_unreachable"}


def is_position(c):
    return (isinstance(c, list) and len(c) == 2 and all(isinstance(x, (int, float)) for x in c)
            and -180 <= c[0] <= 180 and -90 <= c[1] <= 90)


def test_geojson_valid(plan):
    g = json.loads(to_geojson(plan))
    assert g["type"] == "FeatureCollection"
    kinds = {"depot": 0, "stop": 0, "route": 0}
    for f in g["features"]:
        assert f["type"] == "Feature" and isinstance(f["properties"], dict)
        geom = f["geometry"]
        kinds[f["properties"]["kind"]] += 1
        if geom["type"] == "Point":
            assert is_position(geom["coordinates"])
        else:
            assert geom["type"] == "LineString"
            assert len(geom["coordinates"]) >= 3 and all(is_position(c) for c in geom["coordinates"])
            assert geom["coordinates"][0] == geom["coordinates"][-1]  # closed at the depot
    assert kinds == {"depot": 2, "stop": len(plan.instance.stops), "route": len(plan.routes)}


def test_geojson_lon_lat_order(plan):
    g = json.loads(to_geojson(plan))
    d1 = next(f for f in g["features"] if f["properties"].get("id") == "D1")
    lat, lon = plan.instance.depots[0].lat, plan.instance.depots[0].lon
    assert d1["geometry"]["coordinates"] == [round(lon, 6), round(lat, 6)]


def test_csv_route_sheet(plan):
    rows = list(csv.DictReader(io.StringIO(to_csv(plan))))
    assert list(rows[0]) == CSV_FIELDS
    assert len(rows) == sum(len(r.seq) + 2 for r in plan.routes)
    assert rows[0]["seq"] == "0" and rows[0]["stop_id"] == rows[0]["depot"]


def test_text_and_markdown(plan):
    t = to_text(plan)
    assert "No violations." in t and "Unassigned:" in t and "capacity" in t
    m = to_markdown(plan)
    assert m.startswith("# route-opt plan") and "| vehicle |" in m and "not road distance" in m


def test_html_self_contained(plan):
    h = render_html(plan)
    low = h.lower()
    for bad in ("http://", "https://", " src=", "@import", "url(", "<link"):
        assert bad not in low, bad
    assert "prefers-reduced-motion" in h and 'data-theme="dark"' in h and "prefers-color-scheme: dark" in h
    assert "<svg" in h and "plan-data" in h and "<title>" in h


def test_html_escapes_names():
    from route_opt.model import Stop
    inst = demo_instance()
    inst.stops[0] = Stop(**{**inst.stops[0].__dict__, "name": "</script><b>x"})
    h = render_html(solve(inst, iterations=0))
    assert "</script><b>x" not in h
    assert "<\\/script><b>x" in h  # inside the JSON block the closing tag is neutralised
