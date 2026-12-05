"""Core data model: depots, stops, vehicles and the instance that ties them to a matrix.

Times are minutes from midnight (floats). Distances are kilometres.
Node numbering: depots first (0..D-1), then stops (D..D+S-1).
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

REQUIRED_PENALTY = 1_000_000.0
EPS = 1e-6


class InstanceError(ValueError):
    """Raised when an instance or plan file is malformed or inconsistent."""


@dataclass(frozen=True)
class Depot:
    id: str
    name: str
    lat: float
    lon: float


@dataclass(frozen=True)
class Stop:
    id: str
    name: str
    lat: float
    lon: float
    demand: float = 0.0
    service: float = 0.0
    windows: tuple[tuple[float, float], ...] = ()
    required: bool = True
    penalty: float = 0.0

    @property
    def skip_penalty(self) -> float:
        return REQUIRED_PENALTY if self.required else self.penalty

    @property
    def latest(self) -> float:
        return self.windows[-1][1] if self.windows else math.inf


@dataclass(frozen=True)
class BreakRule:
    """One break of `duration` minutes that must start within [earliest, latest]."""

    duration: float
    earliest: float
    latest: float


@dataclass(frozen=True)
class Vehicle:
    id: str
    depot: str
    capacity: float
    shift_start: float
    shift_end: float
    max_duration: float | None = None
    break_rule: BreakRule | None = None
    cost_km: float = 1.0
    cost_hour: float = 0.0
    fixed_cost: float = 0.0

    def profile(self) -> tuple:
        """Everything except the id: vehicles with equal profiles are interchangeable."""
        return (self.depot, self.capacity, self.shift_start, self.shift_end, self.max_duration,
                self.break_rule, self.cost_km, self.cost_hour, self.fixed_cost)


@dataclass
class Instance:
    name: str
    depots: list[Depot]
    stops: list[Stop]
    vehicles: list[Vehicle]
    dist: list[list[float]]
    time: list[list[float]]
    settings: dict = field(default_factory=dict)

    def __post_init__(self) -> None:
        self._validate()
        self.n_depots = len(self.depots)
        self.node_ids = [d.id for d in self.depots] + [s.id for s in self.stops]
        self.node_index = {nid: i for i, nid in enumerate(self.node_ids)}
        self.vehicle_node = [self.node_index[v.depot] for v in self.vehicles]
        self.vehicle_index = {v.id: i for i, v in enumerate(self.vehicles)}

    @property
    def stop_nodes(self) -> list[int]:
        return list(range(self.n_depots, self.n_depots + len(self.stops)))

    def is_depot(self, node: int) -> bool:
        return node < self.n_depots

    def stop_at(self, node: int) -> Stop:
        return self.stops[node - self.n_depots]

    def latlon(self, node: int) -> tuple[float, float]:
        p = self.depots[node] if node < self.n_depots else self.stop_at(node)
        return p.lat, p.lon

    def name_of(self, node: int) -> str:
        return (self.depots[node] if node < self.n_depots else self.stop_at(node)).name

    def _validate(self) -> None:
        if not self.depots:
            raise InstanceError("instance needs at least one depot")
        if not self.vehicles:
            raise InstanceError("instance needs at least one vehicle")
        seen: set[str] = set()
        for item in [*self.depots, *self.stops]:
            if item.id in seen:
                raise InstanceError(f"duplicate id {item.id!r} (depot and stop ids share one namespace)")
            seen.add(item.id)
            if not (-90 <= item.lat <= 90 and -180 <= item.lon <= 180):
                raise InstanceError(f"{item.id}: lat/lon out of range")
        depot_ids = {d.id for d in self.depots}
        vids: set[str] = set()
        for v in self.vehicles:
            if v.id in vids:
                raise InstanceError(f"duplicate vehicle id {v.id!r}")
            vids.add(v.id)
            if v.depot not in depot_ids:
                raise InstanceError(f"vehicle {v.id}: unknown depot {v.depot!r}")
            if v.capacity < 0:
                raise InstanceError(f"vehicle {v.id}: negative capacity")
            if v.shift_end < v.shift_start:
                raise InstanceError(f"vehicle {v.id}: shift ends before it starts")
            if v.max_duration is not None and v.max_duration <= 0:
                raise InstanceError(f"vehicle {v.id}: max_duration must be positive")
            if v.break_rule is not None:
                b = v.break_rule
                if b.duration < 0 or b.latest < b.earliest:
                    raise InstanceError(f"vehicle {v.id}: bad break rule")
            if min(v.cost_km, v.cost_hour, v.fixed_cost) < 0:
                raise InstanceError(f"vehicle {v.id}: negative cost")
        for s in self.stops:
            if s.demand < 0 or s.service < 0 or s.penalty < 0:
                raise InstanceError(f"stop {s.id}: demand, service and penalty must be >= 0")
            prev_end = -math.inf
            for a, b in s.windows:
                if b < a:
                    raise InstanceError(f"stop {s.id}: window ends before it starts")
                if a < prev_end:
                    raise InstanceError(f"stop {s.id}: windows must be sorted and not overlap")
                prev_end = b
        n = len(self.depots) + len(self.stops)
        for label, m in (("distance", self.dist), ("time", self.time)):
            if len(m) != n or any(len(row) != n for row in m):
                raise InstanceError(f"{label} matrix must be {n}x{n}")
            if any(x < 0 or math.isnan(x) for row in m for x in row):
                raise InstanceError(f"{label} matrix has negative or NaN entries")
