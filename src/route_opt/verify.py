"""Independent checker for a finished route timeline.

It does not reuse the simulator: it reads the timeline the solver produced and
re-checks each rule from the instance data, so a simulator bug shows up here.
"""

from __future__ import annotations

from .model import Instance
from .schedule import RouteResult

TOL = 1e-4


def verify_route(inst: Instance, r: RouteResult) -> list[str]:
    errs: list[str] = []
    if not r.seq:
        return errs
    v = inst.vehicles[r.vehicle]
    depot = inst.vehicle_node[r.vehicle]
    T, D = inst.time, inst.dist
    if [x.node for x in r.visits] != list(r.seq):
        errs.append("timeline does not match sequence")
        return errs
    if r.depart < v.shift_start - TOL:
        errs.append("departs before shift start")
    total = sum(inst.stop_at(n).demand for n in r.seq)
    if total > v.capacity + TOL:
        errs.append(f"load {total} over capacity {v.capacity}")
    brk = r.brk
    t, prev, load, dist = r.depart, depot, total, 0.0
    if brk and brk.position == 0:
        t = brk.end
    for k, x in enumerate(r.visits, 1):
        stop = inst.stop_at(x.node)
        if abs(x.arrive - (t + T[prev][x.node])) > TOL:
            errs.append(f"{stop.id}: arrival does not follow travel time")
        if x.start < x.arrive - TOL:
            errs.append(f"{stop.id}: service starts before arrival")
        if stop.windows and not any(a - TOL <= x.start <= b + TOL for a, b in stop.windows):
            errs.append(f"{stop.id}: service start outside every window")
        if abs(x.depart - (x.start + stop.service)) > TOL:
            errs.append(f"{stop.id}: service time not respected")
        load -= stop.demand
        if abs(load - x.load_after) > TOL or load < -TOL:
            errs.append(f"{stop.id}: load profile wrong")
        dist += D[prev][x.node]
        t, prev = x.depart, x.node
        if brk and brk.position == k:
            if brk.start < t - TOL:
                errs.append("break starts before the vehicle is free")
            t = brk.end
    dist += D[prev][depot]
    if abs(r.returned - (t + T[prev][depot])) > TOL:
        errs.append("return time does not follow travel time")
    if abs(dist - r.distance) > 1e-3:
        errs.append("distance mismatch")
    rule = v.break_rule
    if brk:
        if rule is None:
            errs.append("break taken without a rule")
        else:
            if not rule.earliest - TOL <= brk.start <= rule.latest + TOL:
                errs.append("break starts outside its window")
            if abs(brk.end - brk.start - rule.duration) > TOL:
                errs.append("break too short")
    elif rule and r.end > rule.earliest + TOL:
        errs.append("required break missing")
    if r.end > v.shift_end + TOL:
        errs.append("ends after shift end")
    if v.max_duration is not None and r.end - r.depart > v.max_duration + TOL:
        errs.append("over max route duration")
    return errs
