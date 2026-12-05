"""Synthetic instance generator (made-up names, coordinates in an arbitrary empty area).

Layouts: "random" (uniform), "clustered" (stops around a few centres) and "mixed"
(half and half). These echo the layout families commonly used for VRPTW test sets,
but every instance here is generated locally; no benchmark data is downloaded.
"""

from __future__ import annotations

import math
import random

from .geo import build_matrices
from .model import BreakRule, Depot, Instance, Stop, Vehicle

CENTER = (37.20, -101.40)  # an arbitrary point used only as a coordinate origin
_ADJ = ["Amber", "Birch", "Cobalt", "Dune", "Ember", "Fern", "Granite", "Harbor", "Iris", "Juniper", "Kestrel",
        "Linden", "Maple", "Nettle", "Onyx", "Prairie", "Quartz", "Russet", "Sable", "Thistle", "Umber",
        "Violet", "Willow", "Yarrow", "Zephyr"]
_NOUN = ["Bakery", "Clinic", "Depot", "Florist", "Garage", "Grocer", "Hardware", "Kiosk", "Library", "Market",
         "Pharmacy", "Print Shop", "School", "Studio", "Tailor", "Workshop"]


def _offset(lat: float, lon: float, dx_km: float, dy_km: float) -> tuple[float, float]:
    return (round(lat + dy_km / 111.195, 6),
            round(lon + dx_km / (111.195 * math.cos(math.radians(lat))), 6))


def _names(rng: random.Random, n: int) -> list[str]:
    pool = [f"{a} {b}" for a in _ADJ for b in _NOUN]
    rng.shuffle(pool)
    return [pool[i % len(pool)] + ("" if i < len(pool) else f" {i // len(pool) + 1}") for i in range(n)]


def generate_instance(n_stops: int = 20, n_vehicles: int = 3, seed: int = 0, layout: str = "random",
                      windows: str = "wide", n_depots: int = 1, radius_km: float = 12.0,
                      two_window_share: float = 0.15, optional_share: float = 0.1, breaks: bool = True,
                      capacity_slack: float = 1.25, speed_kmh: float = 35.0, circuity: float = 1.3,
                      name: str | None = None) -> Instance:
    if layout not in ("random", "clustered", "mixed"):
        raise ValueError("layout must be random, clustered or mixed")
    if windows not in ("none", "wide", "tight"):
        raise ValueError("windows must be none, wide or tight")
    rng = random.Random(seed)
    lat0, lon0 = CENTER
    depots = []
    for d in range(n_depots):
        ang = 2 * math.pi * d / max(1, n_depots)
        dx, dy = (0.0, 0.0) if n_depots == 1 else (radius_km * 0.45 * math.cos(ang), radius_km * 0.45 * math.sin(ang))
        lat, lon = _offset(lat0, lon0, dx, dy)
        depots.append(Depot(f"D{d + 1}", f"{['North', 'South', 'East', 'West'][d % 4]} Yard", lat, lon))
    centres = [(rng.uniform(-radius_km, radius_km) * 0.7, rng.uniform(-radius_km, radius_km) * 0.7)
               for _ in range(max(2, n_stops // 8))]
    names = _names(rng, n_stops)
    shift_start, shift_end = 7 * 60.0, 17 * 60.0
    pts = []
    for i in range(n_stops):
        clustered = layout == "clustered" or (layout == "mixed" and i % 2 == 0)
        if clustered:
            cx, cy = rng.choice(centres)
            dx, dy = cx + rng.gauss(0, radius_km * 0.08), cy + rng.gauss(0, radius_km * 0.08)
        else:
            r, a = radius_km * math.sqrt(rng.random()), rng.uniform(0, 2 * math.pi)
            dx, dy = r * math.cos(a), r * math.sin(a)
        pts.append(_offset(lat0, lon0, dx, dy))
    stops = []
    total_demand = 0.0
    for i, (lat, lon) in enumerate(pts):
        demand = float(rng.randint(1, 6))
        total_demand += demand
        service = float(rng.choice((5, 8, 10, 12, 15)))
        near = min(math.hypot((lat - d.lat) * 111.195, (lon - d.lon) * 111.195 * math.cos(math.radians(lat)))
                   for d in depots)
        reach = shift_start + near * circuity / speed_kmh * 60 + 5
        win: tuple[tuple[float, float], ...] = ()
        if windows != "none":
            width = rng.choice((60, 90, 120)) if windows == "tight" else rng.choice((180, 240, 300))
            a = rng.uniform(reach, shift_end - width - 60)
            a = float(int(a // 15 * 15))
            win = ((a, a + width),)
            if rng.random() < two_window_share and a + width + 90 < shift_end - 60:
                a2 = float(int(rng.uniform(a + width + 30, shift_end - 90) // 15 * 15))
                b2 = min(shift_end - 30.0, a2 + width)
                if a2 > a + width and b2 > a2:
                    win = (win[0], (a2, b2))
        optional = rng.random() < optional_share
        stops.append(Stop(f"S{i + 1:02d}", names[i], lat, lon, demand, service, win,
                          required=not optional, penalty=float(rng.choice((40, 60, 90))) if optional else 0.0))
    cap = float(max(8, math.ceil(total_demand / max(1, n_vehicles) * capacity_slack)))
    vehicles = []
    for k in range(n_vehicles):
        rule = BreakRule(30.0, 11 * 60.0 + 30, 13 * 60.0 + 30) if breaks else None
        vehicles.append(Vehicle(f"V{k + 1}", depots[k % n_depots].id, cap, shift_start, shift_end,
                                max_duration=9 * 60.0, break_rule=rule, cost_km=0.55, cost_hour=24.0,
                                fixed_cost=35.0))
    latlon = [(d.lat, d.lon) for d in depots] + [(s.lat, s.lon) for s in stops]
    dist, time = build_matrices(latlon, speed_kmh, circuity)
    settings = {"speed_kmh": speed_kmh, "circuity": circuity, "distance_source": "haversine", "generator": {
        "n_stops": n_stops, "n_vehicles": n_vehicles, "seed": seed, "layout": layout, "windows": windows}}
    return Instance(name or f"{layout}-{n_stops}-s{seed}", depots, stops, vehicles, dist, time, settings)


def demo_instance() -> Instance:
    """The instance behind `route-opt demo` and docs/example-report.html."""
    base = generate_instance(n_stops=26, n_vehicles=4, seed=7, layout="mixed", windows="wide", n_depots=2,
                             two_window_share=0.2, optional_share=0.12, name="demo-mixed-28")
    lat0, lon0 = CENTER
    cap = max(v.capacity for v in base.vehicles)
    extra = [  # two stops that cannot be served, so the report shows unassigned reasons
        Stop("S27", "Granite Quarry Office", *_offset(lat0, lon0, 3.0, -4.0), demand=cap + 15, service=20,
             windows=((600.0, 840.0),)),
        Stop("S28", "Far Ridge Farm Stand", *_offset(lat0, lon0, -15.0, 9.0), demand=2, service=10,
             windows=((420.0, 440.0),)),
    ]
    stops = base.stops + extra
    latlon = [(d.lat, d.lon) for d in base.depots] + [(s.lat, s.lon) for s in stops]
    dist, time = build_matrices(latlon, base.settings["speed_kmh"], base.settings["circuity"])
    return Instance(base.name, base.depots, stops, base.vehicles, dist, time, base.settings)
