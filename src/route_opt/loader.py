"""Read instances (JSON, TOML or a folder of CSV files) and plans (JSON)."""

from __future__ import annotations

import csv
import json
import tomllib
from pathlib import Path
from typing import Any

from .geo import build_matrices
from .model import BreakRule, Depot, Instance, InstanceError, Stop, Vehicle

DEFAULT_SPEED_KMH = 40.0
DEFAULT_CIRCUITY = 1.3


def parse_time(value: Any) -> float | None:
    """'HH:MM' or a number of minutes. Empty means None."""
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    if isinstance(value, bool):
        raise InstanceError(f"bad time value {value!r}")
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).strip()
    try:
        if ":" in text:
            hh, mm = text.split(":", 1)
            h, m = int(hh), float(mm)
            if h < 0 or not 0 <= m < 60:
                raise ValueError
            return h * 60 + m
        return float(text)
    except ValueError:
        raise InstanceError(f"bad time value {value!r} (use HH:MM or minutes)") from None


def fmt_time(minutes: float) -> str:
    total = int(round(minutes))
    h, m = divmod(total, 60)
    return f"{h:02d}:{m:02d}"


def _num(value: Any, default: float | None = None, what: str = "value") -> float | None:
    if value is None or (isinstance(value, str) and not value.strip()):
        return default
    try:
        return float(value)
    except (TypeError, ValueError):
        raise InstanceError(f"bad number for {what}: {value!r}") from None


def _bool(value: Any, default: bool = True) -> bool:
    if value is None or (isinstance(value, str) and not value.strip()):
        return default
    if isinstance(value, bool):
        return value
    text = str(value).strip().lower()
    if text in {"1", "true", "yes", "y"}:
        return True
    if text in {"0", "false", "no", "n"}:
        return False
    raise InstanceError(f"bad boolean {value!r}")


def _req(d: dict, key: str, where: str) -> Any:
    if key not in d or d[key] in (None, ""):
        raise InstanceError(f"{where}: missing {key!r}")
    return d[key]


def _windows(raw: dict, where: str) -> tuple[tuple[float, float], ...]:
    out: list[tuple[float, float]] = []
    pairs = raw.get("windows")
    if pairs is None and raw.get("window") is not None:
        pairs = [raw["window"]]
    for pair in pairs or []:
        if not isinstance(pair, (list, tuple)) or len(pair) != 2:
            raise InstanceError(f"{where}: each window is [start, end]")
        out.append((parse_time(pair[0]), parse_time(pair[1])))
    for k in (1, 2):
        a, b = parse_time(raw.get(f"window{k}_start")), parse_time(raw.get(f"window{k}_end"))
        if (a is None) != (b is None):
            raise InstanceError(f"{where}: window{k} needs both start and end")
        if a is not None:
            out.append((a, b))
    return tuple(out)


def _depot(raw: dict) -> Depot:
    did = str(_req(raw, "id", "depot"))
    return Depot(did, str(raw.get("name") or did), _num(_req(raw, "lat", did), what="lat"),
                 _num(_req(raw, "lon", did), what="lon"))


def _stop(raw: dict) -> Stop:
    sid = str(_req(raw, "id", "stop"))
    return Stop(
        id=sid, name=str(raw.get("name") or sid),
        lat=_num(_req(raw, "lat", sid), what="lat"), lon=_num(_req(raw, "lon", sid), what="lon"),
        demand=_num(raw.get("demand"), 0.0, "demand"), service=_num(raw.get("service"), 0.0, "service"),
        windows=_windows(raw, sid), required=_bool(raw.get("required"), True),
        penalty=_num(raw.get("penalty"), 0.0, "penalty"),
    )


def _vehicle(raw: dict) -> Vehicle:
    vid = str(_req(raw, "id", "vehicle"))
    brk = raw.get("break")
    if isinstance(brk, dict):
        bd, be, bl = brk.get("duration"), brk.get("earliest"), brk.get("latest")
    else:
        bd, be, bl = raw.get("break_duration"), raw.get("break_earliest"), raw.get("break_latest")
    rule = None
    if _num(bd, 0.0, "break duration"):
        e, la = parse_time(be), parse_time(bl)
        if e is None or la is None:
            raise InstanceError(f"vehicle {vid}: break needs earliest and latest")
        rule = BreakRule(_num(bd, what="break duration"), e, la)
    return Vehicle(
        id=vid, depot=str(_req(raw, "depot", vid)), capacity=_num(_req(raw, "capacity", vid), what="capacity"),
        shift_start=parse_time(_req(raw, "shift_start", vid)), shift_end=parse_time(_req(raw, "shift_end", vid)),
        max_duration=_num(raw.get("max_duration"), None, "max_duration"), break_rule=rule,
        cost_km=_num(raw.get("cost_km"), 1.0, "cost_km"), cost_hour=_num(raw.get("cost_hour"), 0.0, "cost_hour"),
        fixed_cost=_num(raw.get("fixed_cost"), 0.0, "fixed_cost"),
    )


def read_matrix_csv(path: Path, ids: list[str]) -> tuple[list[list[float]], list[list[float]]]:
    """Long format: from,to,km,minutes. Every ordered pair of distinct ids must be present."""
    index = {nid: i for i, nid in enumerate(ids)}
    n = len(ids)
    dist = [[0.0] * n for _ in range(n)]
    time = [[0.0] * n for _ in range(n)]
    seen = set()
    with open(path, newline="", encoding="utf-8-sig") as fh:
        for row in csv.DictReader(fh):
            a, b = row.get("from", "").strip(), row.get("to", "").strip()
            if a not in index or b not in index:
                raise InstanceError(f"matrix row {a!r}->{b!r}: unknown id")
            i, j = index[a], index[b]
            dist[i][j] = _num(row.get("km"), what="km")
            time[i][j] = _num(row.get("minutes"), what="minutes")
            seen.add((i, j))
    missing = [(ids[i], ids[j]) for i in range(n) for j in range(n) if i != j and (i, j) not in seen]
    if missing:
        raise InstanceError(f"matrix is missing {len(missing)} pair(s), first: {missing[0][0]}->{missing[0][1]}")
    return dist, time


def instance_from_dict(data: dict, base_dir: Path | None = None, speed_kmh: float | None = None,
                       circuity: float | None = None) -> Instance:
    settings = dict(data.get("settings") or {})
    depots = [_depot(d) for d in data.get("depots") or []]
    stops = [_stop(s) for s in data.get("stops") or []]
    vehicles = [_vehicle(v) for v in data.get("vehicles") or []]
    if speed_kmh is not None:
        settings["speed_kmh"] = speed_kmh
    if circuity is not None:
        settings["circuity"] = circuity
    ids = [d.id for d in depots] + [s.id for s in stops]
    if settings.get("matrix"):
        mpath = Path(settings["matrix"])
        if not mpath.is_absolute() and base_dir is not None:
            mpath = base_dir / mpath
        dist, time = read_matrix_csv(mpath, ids)
        settings["distance_source"] = "matrix"
    else:
        settings.setdefault("speed_kmh", DEFAULT_SPEED_KMH)
        settings.setdefault("circuity", DEFAULT_CIRCUITY)
        pts = [(d.lat, d.lon) for d in depots] + [(s.lat, s.lon) for s in stops]
        try:
            dist, time = build_matrices(pts, float(settings["speed_kmh"]), float(settings["circuity"]))
        except ValueError as exc:
            raise InstanceError(str(exc)) from None
        settings["distance_source"] = "haversine"
    return Instance(str(data.get("name") or "instance"), depots, stops, vehicles, dist, time, settings)


def _read_csv(path: Path) -> list[dict]:
    with open(path, newline="", encoding="utf-8-sig") as fh:
        return [{k.strip(): (v.strip() if isinstance(v, str) else v) for k, v in row.items() if k}
                for row in csv.DictReader(fh)]


def load_instance(path: str | Path, speed_kmh: float | None = None, circuity: float | None = None) -> Instance:
    p = Path(path)
    if p.is_dir():
        for name in ("depots.csv", "stops.csv", "vehicles.csv"):
            if not (p / name).exists():
                raise InstanceError(f"CSV instance folder needs {name}")
        data: dict = {"name": p.name, "depots": _read_csv(p / "depots.csv"),
                      "stops": _read_csv(p / "stops.csv"), "vehicles": _read_csv(p / "vehicles.csv"),
                      "settings": {}}
        if (p / "settings.csv").exists():
            for row in _read_csv(p / "settings.csv"):
                data["settings"][row["key"]] = row["value"]
        if (p / "matrix.csv").exists():
            data["settings"]["matrix"] = "matrix.csv"
        return instance_from_dict(data, p, speed_kmh, circuity)
    if not p.exists():
        raise InstanceError(f"no such file: {p}")
    suffix = p.suffix.lower()
    if suffix == ".json":
        data = json.loads(p.read_text(encoding="utf-8"))
    elif suffix == ".toml":
        data = tomllib.loads(p.read_text(encoding="utf-8"))
    else:
        raise InstanceError("instance must be .json, .toml or a folder with depots.csv, stops.csv, vehicles.csv")
    return instance_from_dict(data, p.parent, speed_kmh, circuity)


def instance_to_dict(inst: Instance) -> dict:
    """Inverse of instance_from_dict for instances that use haversine distances."""
    def vdict(v: Vehicle) -> dict:
        d = {"id": v.id, "depot": v.depot, "capacity": v.capacity, "shift_start": fmt_time(v.shift_start),
             "shift_end": fmt_time(v.shift_end), "cost_km": v.cost_km, "cost_hour": v.cost_hour,
             "fixed_cost": v.fixed_cost}
        if v.max_duration is not None:
            d["max_duration"] = v.max_duration
        if v.break_rule:
            d["break"] = {"duration": v.break_rule.duration, "earliest": fmt_time(v.break_rule.earliest),
                          "latest": fmt_time(v.break_rule.latest)}
        return d

    settings = {k: v for k, v in inst.settings.items() if k in ("speed_kmh", "circuity")}
    return {
        "name": inst.name, "settings": settings,
        "depots": [{"id": d.id, "name": d.name, "lat": d.lat, "lon": d.lon} for d in inst.depots],
        "stops": [{"id": s.id, "name": s.name, "lat": s.lat, "lon": s.lon, "demand": s.demand,
                   "service": s.service, "windows": [[fmt_time(a), fmt_time(b)] for a, b in s.windows],
                   "required": s.required, "penalty": s.penalty} for s in inst.stops],
        "vehicles": [vdict(v) for v in inst.vehicles],
    }


def load_plan(path: str | Path) -> list[tuple[str, list[str]]]:
    """A plan is JSON with routes: [{"vehicle": id, "stops": [ids]}] (solve --format json writes this)."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise InstanceError(f"cannot read plan: {exc}") from None
    routes = data.get("routes") if isinstance(data, dict) else None
    if not isinstance(routes, list):
        raise InstanceError("plan needs a 'routes' list")
    out = []
    for r in routes:
        if not isinstance(r, dict) or "vehicle" not in r or not isinstance(r.get("stops"), list):
            raise InstanceError("each route needs 'vehicle' and a 'stops' list")
        out.append((str(r["vehicle"]), [str(s) for s in r["stops"]]))
    return out
