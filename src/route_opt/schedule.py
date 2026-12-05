"""Route simulation: timeline, load, break placement, violations and cost.

`simulate` follows one fixed departure time and break position and records every
rule it breaks. `evaluate` picks the departure time and break position, so a
route sequence maps to one deterministic cost. `SlackState` holds forward time
slack for a cheap necessary-condition test before a full evaluation.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from .model import EPS, Instance

Seq = tuple[int, ...]


@dataclass
class Visit:
    node: int
    arrive: float
    wait: float
    start: float
    depart: float
    load_after: float
    window: int  # index into stop.windows, -1 when the stop has no window


@dataclass
class BreakTaken:
    position: int  # visits finished before the break; len(seq) + 1 means after the return to the depot
    start: float
    end: float


@dataclass
class RouteResult:
    vehicle: int
    seq: Seq
    visits: list[Visit]
    depart: float
    returned: float
    end: float
    distance: float
    load: float
    cost: float
    brk: BreakTaken | None
    violations: list[str]

    @property
    def feasible(self) -> bool:
        return not self.violations

    @property
    def duration(self) -> float:
        return self.end - self.depart if self.seq else 0.0


def choose_window(windows: tuple[tuple[float, float], ...], arrive: float) -> tuple[float, int] | None:
    """Earliest feasible service start and the window used, or None if every window has closed."""
    if not windows:
        return arrive, -1
    for i, (a, b) in enumerate(windows):
        if arrive <= b + EPS:
            return max(arrive, a), i
    return None


def route_cost(inst: Instance, vi: int, distance: float, duration: float, used: bool) -> float:
    if not used:
        return 0.0
    v = inst.vehicles[vi]
    return v.fixed_cost + v.cost_km * distance + v.cost_hour * duration / 60.0


def simulate(inst: Instance, vi: int, seq: Seq, depart: float, break_pos: int | None = None) -> RouteResult:
    from .loader import fmt_time

    v = inst.vehicles[vi]
    depot = inst.vehicle_node[vi]
    T, D = inst.time, inst.dist
    rule = v.break_rule
    total = sum(inst.stop_at(n).demand for n in seq)
    viol: list[str] = []
    if total > v.capacity + EPS:
        viol.append(f"capacity: load {total:g} exceeds {v.capacity:g}")
    if depart < v.shift_start - EPS:
        viol.append(f"shift: departs {fmt_time(depart)} before shift start {fmt_time(v.shift_start)}")
    brk: BreakTaken | None = None

    def take_break(pos: int, t: float) -> BreakTaken:
        s = max(t, rule.earliest)
        if s > rule.latest + EPS:
            viol.append(f"break: cannot start by {fmt_time(rule.latest)} (earliest {fmt_time(s)})")
        return BreakTaken(pos, s, s + rule.duration)

    t = depart
    if rule and break_pos == 0:
        brk = take_break(0, t)
        t = brk.end
    prev, dist, load = depot, 0.0, total
    visits: list[Visit] = []
    for k, node in enumerate(seq, 1):
        stop = inst.stop_at(node)
        arrive = t + T[prev][node]
        dist += D[prev][node]
        chosen = choose_window(stop.windows, arrive)
        if chosen is None:
            viol.append(f"window: {stop.id} reached {fmt_time(arrive)}, after its last window closed "
                        f"{fmt_time(stop.latest)}")
            start, w = arrive, -1
        else:
            start, w = chosen
        load -= stop.demand
        visits.append(Visit(node, arrive, start - arrive, start, start + stop.service, load, w))
        t = start + stop.service
        if rule and break_pos == k:
            brk = take_break(k, t)
            t = brk.end
        prev = node
    returned = t + T[prev][depot]
    dist += D[prev][depot]
    end = returned
    if rule and seq and break_pos == len(seq) + 1:
        brk = take_break(len(seq) + 1, returned)
        end = brk.end
    if seq:
        if end > v.shift_end + EPS:
            viol.append(f"shift: ends {fmt_time(end)} after shift end {fmt_time(v.shift_end)}")
        if v.max_duration is not None and end - depart > v.max_duration + EPS:
            viol.append(f"duration: {end - depart:.0f} min exceeds max {v.max_duration:g}")
        if rule and brk is None and end > rule.earliest + EPS:
            viol.append("break: required break not taken")
    else:
        returned = end = depart
    cost = route_cost(inst, vi, dist, end - depart, bool(seq))
    return RouteResult(vi, tuple(seq), visits, depart, returned, end, dist, total, cost, brk, viol)


def _departure_delay(inst: Instance, vi: int, base: RouteResult) -> float:
    """How far departure can slide later to cut waiting without breaking a window (forward slack at the depot)."""
    v = inst.vehicles[vi]
    total_wait = sum(x.wait for x in base.visits)
    if total_wait <= EPS:
        return 0.0
    slack, cum = math.inf, 0.0
    for x in base.visits:
        cum += x.wait
        w = inst.stop_at(x.node).windows
        latest = w[x.window][1] if x.window >= 0 else math.inf
        slack = min(slack, cum + latest - x.start)
    slack = min(slack, total_wait + v.shift_end - base.returned)
    return max(0.0, min(slack, total_wait))


def _break_positions(inst: Instance, vi: int, base: RouteResult) -> list[int]:
    """Candidate break positions. Positions reached before the window opens are dominated by the last such one."""
    rule = inst.vehicles[vi].break_rule
    times = [base.depart] + [x.depart for x in base.visits] + [base.returned]
    before = [p for p, t in enumerate(times) if t <= rule.earliest + EPS]
    inside = [p for p, t in enumerate(times) if rule.earliest + EPS < t <= rule.latest + EPS]
    return ([before[-1]] if before else []) + inside


def evaluate(inst: Instance, vi: int, seq: Seq, strict: bool = True) -> RouteResult | None:
    """Best schedule for a fixed sequence. strict: None when no feasible schedule exists."""
    v = inst.vehicles[vi]
    seq = tuple(seq)
    if not seq:
        return simulate(inst, vi, seq, v.shift_start)
    if strict and sum(inst.stop_at(n).demand for n in seq) > v.capacity + EPS:
        return None
    best: RouteResult | None = None
    fallback: RouteResult | None = None
    departs = [v.shift_start]
    first = simulate(inst, vi, seq, v.shift_start)
    delay = _departure_delay(inst, vi, first)
    if delay > EPS:
        departs.append(v.shift_start + delay)
    for dep in departs:
        base = first if dep == v.shift_start else simulate(inst, vi, seq, dep)
        rule = v.break_rule
        if rule and base.end > rule.earliest + EPS:
            cands = [simulate(inst, vi, seq, dep, p) for p in _break_positions(inst, vi, base)] or [base]
        else:
            cands = [base]
        for r in cands:
            if r.feasible:
                if best is None or r.cost < best.cost - EPS or (r.cost <= best.cost + EPS and r.end < best.end - EPS):
                    best = r
            elif fallback is None or len(r.violations) < len(fallback.violations):
                fallback = r
    if best is not None or strict:
        return best
    return fallback


class Evaluator:
    """Caches evaluate() by (vehicle, sequence)."""

    def __init__(self, inst: Instance, cache_size: int = 60_000):
        self.inst = inst
        self.cache: dict[tuple[int, Seq], RouteResult | None] = {}
        self.cache_size = cache_size
        self.calls = 0

    def route(self, vi: int, seq: Seq) -> RouteResult | None:
        key = (vi, tuple(seq))
        hit = self.cache.get(key, False)
        if hit is not False:
            return hit
        self.calls += 1
        if len(self.cache) >= self.cache_size:
            self.cache.clear()
        r = evaluate(self.inst, vi, key[1])
        self.cache[key] = r
        return r

    def cost(self, vi: int, seq: Seq) -> float:
        r = self.route(vi, seq)
        return math.inf if r is None else r.cost


class SlackState:
    """Break-free schedule from shift start plus forward time slack per position.

    Break-free earliest times are lower bounds for every real schedule (breaks and
    later departures only push times later), so `can_insert` returning False is a
    proof of infeasibility. True only means "worth a full evaluation".
    Slack uses each stop's last window end, which keeps the test valid with two windows.
    """

    def __init__(self, inst: Instance, vi: int, seq: Seq):
        self.inst, self.vi, self.seq = inst, vi, tuple(seq)
        v = inst.vehicles[vi]
        self.depot = inst.vehicle_node[vi]
        self.load = sum(inst.stop_at(n).demand for n in seq)
        T = inst.time
        t, prev = v.shift_start, self.depot
        self.dep = [t]
        self.arr: list[float] = [t]
        starts, waits, latest = [], [], []
        for node in self.seq:
            s = inst.stop_at(node)
            a = t + T[prev][node]
            ch = choose_window(s.windows, a)
            st = a if ch is None else ch[0]
            self.arr.append(a)
            starts.append(st)
            waits.append(st - a)
            latest.append(s.latest)
            t = st + s.service
            self.dep.append(t)
            prev = node
        ret = t + T[prev][self.depot]
        n = len(self.seq)
        self.slack = [0.0] * (n + 2)
        self.slack[n + 1] = v.shift_end - ret
        for k in range(n, 0, -1):
            self.slack[k] = waits[k - 1] + min(latest[k - 1] - starts[k - 1], self.slack[k + 1])

    def node_at(self, p: int) -> int:
        return self.depot if p == 0 or p > len(self.seq) else self.seq[p - 1]

    def can_insert(self, p: int, u: int) -> bool:
        """Insert u after position p (0 = right after leaving the depot)."""
        inst = self.inst
        stop = inst.stop_at(u)
        if self.load + stop.demand > inst.vehicles[self.vi].capacity + EPS:
            return False
        T = inst.time
        a, b = self.node_at(p), self.node_at(p + 1)
        arr_u = self.dep[p] + T[a][u]
        ch = choose_window(stop.windows, arr_u)
        if ch is None:
            return False
        new_arr_b = ch[0] + stop.service + T[u][b]
        old_arr_b = self.dep[p] + T[a][b]
        return new_arr_b - old_arr_b <= self.slack[p + 1] + EPS
