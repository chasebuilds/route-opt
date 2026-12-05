import json

import pytest

from route_opt.loader import fmt_time, instance_from_dict, instance_to_dict, load_instance, load_plan, parse_time
from route_opt.model import InstanceError


@pytest.mark.parametrize("raw,expected", [("08:30", 510), ("7:05", 425), (90, 90), ("45", 45), ("", None), (None, None)])
def test_parse_time(raw, expected):
    assert parse_time(raw) == expected


@pytest.mark.parametrize("raw", ["8h", "08:75", True, "a:b"])
def test_parse_time_rejects(raw):
    with pytest.raises(InstanceError):
        parse_time(raw)


def test_fmt_time():
    assert fmt_time(510) == "08:30"
    assert fmt_time(59.6) == "01:00"
    assert fmt_time(1500) == "25:00"


def test_toml_and_csv_load_the_same_instance(examples):
    a = load_instance(examples / "small.toml")
    b = load_instance(examples / "csv")
    assert [s.id for s in a.stops] == [s.id for s in b.stops]
    assert a.stops == b.stops
    assert a.vehicles == b.vehicles
    assert [x for row in a.dist for x in row] == pytest.approx([x for row in b.dist for x in row])
    assert a.stops[1].windows == ((510.0, 660.0), (840.0, 960.0))
    assert a.stops[7].required is False and a.stops[7].penalty == 15
    assert a.vehicles[0].break_rule.duration == 30


def test_json_roundtrip(examples, tmp_path):
    a = load_instance(examples / "small.toml")
    p = tmp_path / "x.json"
    p.write_text(json.dumps(instance_to_dict(a)))
    b = load_instance(p)
    assert a.stops == b.stops and a.vehicles == b.vehicles


def test_matrix_csv_used(examples):
    inst = load_instance(examples / "matrix" / "instance.json")
    assert inst.settings["distance_source"] == "matrix"
    i, j = inst.node_index["M1"], inst.node_index["D1"]
    assert inst.dist[i][j] == 2.3 and inst.time[i][j] == 7  # asymmetric entries are kept


def test_matrix_missing_pair(tmp_path):
    (tmp_path / "m.csv").write_text("from,to,km,minutes\nD,S,1,1\n")
    data = {"settings": {"matrix": "m.csv"}, "depots": [{"id": "D", "lat": 0, "lon": 0}],
            "stops": [{"id": "S", "lat": 0, "lon": 0}],
            "vehicles": [{"id": "V", "depot": "D", "capacity": 1, "shift_start": 0, "shift_end": 10}]}
    with pytest.raises(InstanceError, match="missing"):
        instance_from_dict(data, tmp_path)


def _base():
    return {"depots": [{"id": "D", "lat": 37.2, "lon": -101.4}],
            "stops": [{"id": "S", "lat": 37.21, "lon": -101.41, "demand": 1}],
            "vehicles": [{"id": "V", "depot": "D", "capacity": 5, "shift_start": "07:00", "shift_end": "15:00"}]}


@pytest.mark.parametrize("mutate,msg", [
    (lambda d: d["stops"].append({"id": "D", "lat": 0, "lon": 0}), "duplicate"),
    (lambda d: d["vehicles"][0].update(depot="X"), "unknown depot"),
    (lambda d: d["stops"][0].update(windows=[["10:00", "09:00"]]), "window"),
    (lambda d: d["stops"][0].update(windows=[["09:00", "11:00"], ["10:00", "12:00"]]), "overlap"),
    (lambda d: d["stops"][0].update(demand=-1), ">= 0"),
    (lambda d: d["vehicles"][0].update(shift_end="06:00"), "shift"),
    (lambda d: d["stops"][0].update(lat=95), "out of range"),
    (lambda d: d["vehicles"][0].pop("capacity"), "capacity"),
])
def test_validation_errors(mutate, msg):
    d = _base()
    mutate(d)
    with pytest.raises(InstanceError, match=msg):
        instance_from_dict(d)


def test_speed_override_changes_time():
    slow = instance_from_dict(_base(), speed_kmh=20)
    fast = instance_from_dict(_base(), speed_kmh=40)
    assert slow.time[0][1] == pytest.approx(2 * fast.time[0][1])
    assert slow.dist == fast.dist


def test_unknown_extension(tmp_path):
    p = tmp_path / "x.yaml"
    p.write_text("x")
    with pytest.raises(InstanceError):
        load_instance(p)


def test_load_plan(tmp_path):
    p = tmp_path / "plan.json"
    p.write_text(json.dumps({"routes": [{"vehicle": "V", "stops": ["S"]}]}))
    assert load_plan(p) == [("V", ["S"])]
    p.write_text(json.dumps({"nope": 1}))
    with pytest.raises(InstanceError):
        load_plan(p)
