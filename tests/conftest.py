from __future__ import annotations

from pathlib import Path

import pytest

from route_opt.model import BreakRule, Depot, Instance, Stop, Vehicle

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "examples"


def line_instance(stops: list[Stop], vehicles: list[Vehicle], positions: list[float] | None = None) -> Instance:
    """Depot at x=0, stop k at positions[k] km on a line; 1 km takes 1 minute, so times are easy to hand-check."""
    positions = positions or [float(i + 1) for i in range(len(stops))]
    xs = [0.0, *positions]
    n = len(xs)
    dist = [[abs(xs[i] - xs[j]) for j in range(n)] for i in range(n)]
    time = [row[:] for row in dist]
    depot = Depot("DEPOT", "Depot", 0.0, 0.0)
    placed = [Stop(s.id, s.name, 0.0, x / 111.0, s.demand, s.service, s.windows, s.required, s.penalty)
              for s, x in zip(stops, positions, strict=True)]
    return Instance("line", [depot], placed, vehicles, dist, time, {"distance_source": "matrix"})


def van(vid: str = "V1", capacity: float = 10, start: float = 0, end: float = 1000, max_duration=None,
        brk: BreakRule | None = None, cost_km: float = 1.0, cost_hour: float = 0.0, fixed: float = 0.0) -> Vehicle:
    return Vehicle(vid, "DEPOT", capacity, start, end, max_duration, brk, cost_km, cost_hour, fixed)


def stop(sid: str, demand: float = 1, service: float = 0, windows=(), required: bool = True,
         penalty: float = 0.0) -> Stop:
    return Stop(sid, f"Stop {sid}", 0.0, 0.0, demand, service, tuple(windows), required, penalty)


@pytest.fixture
def examples() -> Path:
    return EXAMPLES
