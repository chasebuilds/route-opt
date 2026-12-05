"""Plans: solved or user-supplied routes with timelines, unassigned stops and their reasons."""

from __future__ import annotations

from dataclasses import dataclass, field

from .construct import Solution, best_insertion
from .model import EPS, Instance, InstanceError
from .schedule import Evaluator, RouteResult, choose_window, evaluate, simulate
from .verify import verify_route

REASONS = {
    "capacity": "demand is larger than every vehicle's capacity",
    "window_unreachable": "no vehicle can reach the stop before its last window closes",
    "shift_too_short": "a direct out-and-back trip does not fit any vehicle's shift, duration limit or break rule",
    "fleet_full": "servable alone, but no vehicle had room (capacity or time) once other stops were routed",
    "not_worth_serving": "optional stop: the cheapest insertion costs more than its skip penalty",
    "not_in_plan": "the checked plan does not visit this stop",
}


@dataclass
class Unassigned:
    node: int
    stop_id: str
    name: str
    required: bool
    reason: str
    detail: str


@dataclass
class Plan:
    instance: Instance
    routes: list[RouteResult]  # vehicles that leave the depot
    unassigned: list[Unassigned]
    violations: list[str] = field(default_factory=list)
    meta: dict = field(default_factory=dict)

    @property
    def routing_cost(self) -> float:
        return sum(r.cost for r in self.routes)

    @property
    def penalty(self) -> float:
        return sum(self.instance.stop_at(u.node).skip_penalty for u in self.unassigned)

    @property
    def optional_penalty(self) -> float:
        return sum(self.instance.stop_at(u.node).penalty for u in self.unassigned if not u.required)

    @property
    def required_unserved(self) -> int:
        return sum(1 for u in self.unassigned if u.required)

    @property
    def objective(self) -> float:
        """Search objective: routing cost + skip penalties (each required stop left out counts REQUIRED_PENALTY)."""
        return self.routing_cost + self.penalty

    @property
    def distance(self) -> float:
        return sum(r.distance for r in self.routes)

    @property
    def served(self) -> int:
        return sum(len(r.seq) for r in self.routes)


def diagnose(inst: Instance, ev: Evaluator, sol: Solution, u: int) -> tuple[str, str]:
    from .loader import fmt_time

    stop = inst.stop_at(u)
    nv = len(inst.vehicles)
    caps = [v.capacity for v in inst.vehicles]
    if stop.demand > max(caps) + EPS:
        return "capacity", f"demand {stop.demand:g} > largest capacity {max(caps):g}"
    fits = [vi for vi in range(nv) if stop.demand <= caps[vi] + EPS]
    reach = []
    for vi in fits:
        v = inst.vehicles[vi]
        arrive = v.shift_start + inst.time[inst.vehicle_node[vi]][u]
        if choose_window(stop.windows, arrive) is not None:
            reach.append(vi)
    if not reach:
        best = min(inst.vehicles[vi].shift_start + inst.time[inst.vehicle_node[vi]][u] for vi in fits)
        return "window_unreachable", f"earliest arrival {fmt_time(best)}, last window closes {fmt_time(stop.latest)}"
    if all(ev.route(vi, (u,)) is None for vi in reach):
        r = simulate(inst, reach[0], (u,), inst.vehicles[reach[0]].shift_start)
        why = "; ".join(x for x in r.violations if not x.startswith("window")) or "no feasible schedule"
        return "shift_too_short", why
    ins = best_insertion(ev, sol, u)
    if not stop.required and ins is not None:
        return "not_worth_serving", f"cheapest insertion {ins[0]:.2f} vs skip penalty {stop.penalty:g}"
    return "fleet_full", "no feasible insertion in the final routes"


def build_plan(inst: Instance, sol: Solution, ev: Evaluator | None = None, meta: dict | None = None) -> Plan:
    ev = ev or Evaluator(inst)
    routes = []
    for vi, seq in enumerate(sol.routes):
        if not seq:
            continue
        r = ev.route(vi, seq)
        if r is None:
            raise AssertionError(f"solver produced an infeasible route for {inst.vehicles[vi].id}")
        errs = verify_route(inst, r)
        if errs:
            raise AssertionError(f"route {inst.vehicles[vi].id} failed verification: {errs}")
        routes.append(r)
    un = []
    for u in sorted(sol.unassigned):
        reason, detail = diagnose(inst, ev, sol, u)
        s = inst.stop_at(u)
        un.append(Unassigned(u, s.id, s.name, s.required, reason, detail))
    return Plan(inst, routes, un, [], dict(meta or {}))


def check_plan(inst: Instance, assignments: list[tuple[str, list[str]]]) -> Plan:
    """Validate a given plan. Rule breaks are reported as violations instead of raising."""
    violations: list[str] = []
    seen_v: set[str] = set()
    seen_s: dict[str, str] = {}
    routes: list[RouteResult] = []
    used_nodes: set[int] = set()
    for vid, stop_ids in assignments:
        if vid not in inst.vehicle_index:
            raise InstanceError(f"plan uses unknown vehicle {vid!r}")
        if vid in seen_v:
            violations.append(f"{vid}: vehicle used by more than one route")
        seen_v.add(vid)
        seq = []
        for sid in stop_ids:
            node = inst.node_index.get(sid)
            if node is None or inst.is_depot(node):
                raise InstanceError(f"plan uses unknown stop {sid!r}")
            if sid in seen_s:
                violations.append(f"{sid}: visited by {seen_s[sid]} and {vid}")
            seen_s[sid] = vid
            seq.append(node)
            used_nodes.add(node)
        if not seq:
            continue
        vi = inst.vehicle_index[vid]
        r = evaluate(inst, vi, tuple(seq), strict=False)
        violations.extend(f"{vid}: {x}" for x in r.violations)
        routes.append(r)
    un = []
    for u in inst.stop_nodes:
        if u in used_nodes:
            continue
        s = inst.stop_at(u)
        un.append(Unassigned(u, s.id, s.name, s.required, "not_in_plan", REASONS["not_in_plan"]))
        if s.required:
            violations.append(f"{s.id}: required stop not visited")
    return Plan(inst, routes, un, violations, {"mode": "check"})
