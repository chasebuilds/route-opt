"""Construction heuristics: parallel Clarke-Wright savings and nearest insertion."""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from .model import EPS
from .schedule import Evaluator, Seq, SlackState


@dataclass
class Solution:
    routes: list[Seq]  # one sequence per vehicle (may be empty)
    unassigned: set[int] = field(default_factory=set)

    def copy(self) -> Solution:
        return Solution(list(self.routes), set(self.unassigned))


def objective(ev: Evaluator, sol: Solution) -> float:
    inst = ev.inst
    return (sum(ev.cost(vi, seq) for vi, seq in enumerate(sol.routes))
            + sum(inst.stop_at(u).skip_penalty for u in sol.unassigned))


def servable(ev: Evaluator) -> tuple[list[int], list[int]]:
    """Split stops into (can be served alone by some vehicle, cannot)."""
    ok, bad = [], []
    for u in ev.inst.stop_nodes:
        (ok if any(ev.route(vi, (u,)) is not None for vi in range(len(ev.inst.vehicles))) else bad).append(u)
    return ok, bad


def best_insertion(ev: Evaluator, sol: Solution, u: int, states: dict[int, SlackState] | None = None,
                   ) -> tuple[float, int, int] | None:
    """Cheapest feasible (delta, vehicle, position) for u over all vehicles, or None."""
    inst = ev.inst
    best: tuple[float, int, int] | None = None
    for vi, seq in enumerate(sol.routes):
        st = states.get(vi) if states is not None else None
        if st is None or st.seq != seq:
            st = SlackState(inst, vi, seq)
            if states is not None:
                states[vi] = st
        base = ev.cost(vi, seq)
        for p in range(len(seq) + 1):
            if not st.can_insert(p, u):
                continue
            c = ev.cost(vi, seq[:p] + (u,) + seq[p:])
            if c < math.inf and (best is None or c - base < best[0] - EPS):
                best = (c - base, vi, p)
    return best


def repair(ev: Evaluator, sol: Solution, pool: list[int], only_if_worth: bool = True) -> None:
    """Insert pool stops at their cheapest place, most expensive-to-skip first."""
    inst = ev.inst
    states: dict[int, SlackState] = {}
    order = sorted(pool, key=lambda u: (-inst.stop_at(u).skip_penalty, -inst.stop_at(u).demand, u))
    for u in order:
        ins = best_insertion(ev, sol, u, states)
        if ins is not None and (not only_if_worth or ins[0] < inst.stop_at(u).skip_penalty - EPS):
            _, vi, p = ins
            seq = sol.routes[vi]
            sol.routes[vi] = seq[:p] + (u,) + seq[p:]
            sol.unassigned.discard(u)
        else:
            sol.unassigned.add(u)


def savings(ev: Evaluator) -> Solution:
    """Parallel Clarke-Wright per depot, then routes are matched to concrete vehicles."""
    inst = ev.inst
    nv = len(inst.vehicles)
    sol = Solution([() for _ in range(nv)])
    ok, bad = servable(ev)
    sol.unassigned.update(bad)
    by_depot: dict[int, list[int]] = {}
    for u in ok:
        feas = [vi for vi in range(nv) if ev.route(vi, (u,)) is not None]
        dnode = min({inst.vehicle_node[vi] for vi in feas}, key=lambda d: (inst.dist[d][u], d))
        by_depot.setdefault(dnode, []).append(u)
    leftovers: list[int] = []
    for dnode, stops in sorted(by_depot.items()):
        vehicles = [vi for vi in range(nv) if inst.vehicle_node[vi] == dnode]
        profiles: list[int] = []
        seen = set()
        for vi in vehicles:
            if inst.vehicles[vi].profile() not in seen:
                seen.add(inst.vehicles[vi].profile())
                profiles.append(vi)

        def feasible(seq: Seq, profiles=profiles) -> bool:
            return any(ev.route(vi, seq) is not None for vi in profiles)

        route_of: dict[int, list[int]] = {u: [u] for u in stops if feasible((u,))}
        leftovers.extend(u for u in stops if u not in route_of)
        D = inst.dist
        pairs = []
        members = sorted(route_of)
        for a in range(len(members)):
            for b in range(a + 1, len(members)):
                i, j = members[a], members[b]
                s = D[dnode][i] + D[dnode][j] - D[i][j]
                if s > EPS:
                    pairs.append((-s, i, j))
        pairs.sort()
        for _, i, j in pairs:
            ri, rj = route_of[i], route_of[j]
            if ri is rj:
                continue
            options = []
            if ri[-1] == i and rj[0] == j:
                options.append(ri + rj)
            if rj[-1] == j and ri[0] == i:
                options.append(rj + ri)
            if ri[-1] == i and rj[-1] == j:
                options.append(ri + rj[::-1])
            if ri[0] == i and rj[0] == j:
                options.append(ri[::-1] + rj)
            for merged in options:
                if feasible(tuple(merged)):
                    for u in merged:
                        route_of[u] = merged
                    break
        routes: list[list[int]] = []
        for r in route_of.values():
            if not any(r is x for x in routes):
                routes.append(r)
        load = lambda r: sum(inst.stop_at(u).demand for u in r)  # noqa: E731
        routes.sort(key=lambda r: (-load(r), -len(r), r[0]))
        free = list(vehicles)
        for r in routes:
            best = None
            for vi in free:
                c = ev.cost(vi, tuple(r))
                if c < math.inf and (best is None or c < best[0] - EPS):
                    best = (c, vi)
            if best is None:
                leftovers.extend(r)
            else:
                sol.routes[best[1]] = tuple(r)
                free.remove(best[1])
    repair(ev, sol, leftovers)
    return sol


def nearest_insertion(ev: Evaluator) -> Solution:
    """Pick the unrouted stop nearest to anything already placed; insert it where it is cheapest."""
    inst = ev.inst
    nv = len(inst.vehicles)
    sol = Solution([() for _ in range(nv)])
    ok, bad = servable(ev)
    sol.unassigned.update(bad)
    pool = set(ok)
    anchors = set(inst.vehicle_node)
    near = {u: min(inst.dist[a][u] for a in anchors) for u in pool}
    states: dict[int, SlackState] = {}
    while pool:
        u = min(pool, key=lambda x: (near[x], x))
        pool.discard(u)
        ins = best_insertion(ev, sol, u, states)
        if ins is None or ins[0] >= inst.stop_at(u).skip_penalty - EPS:
            sol.unassigned.add(u)
            continue
        _, vi, p = ins
        seq = sol.routes[vi]
        sol.routes[vi] = seq[:p] + (u,) + seq[p:]
        for x in pool:
            near[x] = min(near[x], inst.dist[u][x])
    return sol


CONSTRUCTORS = {"savings": savings, "insertion": nearest_insertion}
