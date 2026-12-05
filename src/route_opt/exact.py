"""Exhaustive search for tiny instances, used to measure the heuristic's gap.

For each distinct vehicle profile, every stop ordering is enumerated by depth-first
search (pruned only by capacity and by break-free earliest arrival, both valid lower
bounds). A subset dynamic program then splits stops across vehicles. The optimum is
exact with respect to the same route evaluator the heuristic uses, so the gap is
apples to apples.
"""

from __future__ import annotations

import math

from .construct import Solution
from .model import EPS, Instance
from .schedule import Evaluator, choose_window, evaluate

MAX_EXACT_STOPS = 9


def solve_exact(inst: Instance, ev: Evaluator | None = None) -> tuple[float, Solution]:
    n = len(inst.stops)
    if n > MAX_EXACT_STOPS:
        raise ValueError(f"exact search is limited to {MAX_EXACT_STOPS} stops (got {n})")
    ev = ev or Evaluator(inst)
    nodes = inst.stop_nodes
    full = (1 << n) - 1
    profile_rep: dict[tuple, int] = {}
    tables: dict[int, dict[int, tuple[float, tuple[int, ...]]]] = {}
    for vi, v in enumerate(inst.vehicles):
        rep = profile_rep.setdefault(v.profile(), vi)
        if rep == vi:
            tables[vi] = _route_table(inst, ev, vi, nodes)
    vehicle_tables = [tables[profile_rep[v.profile()]] for v in inst.vehicles]

    # f[mask] = best cost serving exactly mask with the vehicles processed so far
    f: dict[int, float] = {0: 0.0}
    choice: list[dict[int, tuple[int, int]]] = []
    for table in vehicle_tables:
        g = dict(f)
        ch: dict[int, tuple[int, int]] = {m: (m, 0) for m in f}
        for mask in range(1, full + 1):
            sub = mask
            while sub:
                if sub in table:
                    prev = f.get(mask ^ sub)
                    if prev is not None:
                        c = prev + table[sub][0]
                        if c < g.get(mask, math.inf) - EPS:
                            g[mask] = c
                            ch[mask] = (mask ^ sub, sub)
                sub = (sub - 1) & mask
        choice.append(ch)
        f = g
    pen = [inst.stop_at(u).skip_penalty for u in nodes]
    best_mask, best_val = 0, math.inf
    for mask, c in f.items():
        total = c + sum(pen[i] for i in range(n) if not mask >> i & 1)
        if total < best_val - EPS:
            best_mask, best_val = mask, total
    routes: list[tuple[int, ...]] = [() for _ in inst.vehicles]
    mask = best_mask
    for vi in range(len(inst.vehicles) - 1, -1, -1):
        prev, sub = choice[vi][mask]
        if sub:
            routes[vi] = vehicle_tables[vi][sub][1]
        mask = prev
    unassigned = {nodes[i] for i in range(n) if not best_mask >> i & 1}
    return best_val, Solution(routes, unassigned)


def _route_table(inst: Instance, ev: Evaluator, vi: int, nodes: list[int]) -> dict[int, tuple[float, tuple[int, ...]]]:
    v = inst.vehicles[vi]
    depot = inst.vehicle_node[vi]
    T = inst.time
    table: dict[int, tuple[float, tuple[int, ...]]] = {}

    def dfs(seq: tuple[int, ...], mask: int, load: float, t: float, prev: int) -> None:
        for i, u in enumerate(nodes):
            if mask >> i & 1:
                continue
            stop = inst.stop_at(u)
            if load + stop.demand > v.capacity + EPS:
                continue
            ch = choose_window(stop.windows, t + T[prev][u])
            if ch is None:  # earliest possible arrival already too late: no extension can work
                continue
            new = seq + (u,)
            m2 = mask | 1 << i
            r = evaluate(inst, vi, new)
            if r is not None and (m2 not in table or r.cost < table[m2][0] - EPS):
                table[m2] = (r.cost, new)
            dfs(new, m2, load + stop.demand, ch[0] + stop.service, u)

    dfs((), 0, 0.0, v.shift_start, depot)
    return table
