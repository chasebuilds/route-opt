"""Plan writers: text, CSV route sheets, JSON, Markdown and GeoJSON."""

from __future__ import annotations

import csv
import io
import json

from .loader import fmt_time
from .model import REQUIRED_PENALTY
from .plan import Plan

CSV_FIELDS = ["vehicle", "depot", "seq", "stop_id", "name", "arrive", "wait_min", "start", "depart",
              "load_after", "window"]


def _r(x: float, nd: int = 2) -> float:
    return round(x + 0.0, nd)


def _window_text(plan: Plan, node: int, w: int) -> str:
    s = plan.instance.stop_at(node)
    if w < 0:
        return "any"
    a, b = s.windows[w]
    return f"{fmt_time(a)}-{fmt_time(b)}"


def plan_to_dict(plan: Plan) -> dict:
    inst = plan.instance
    routes = []
    for r in plan.routes:
        v = inst.vehicles[r.vehicle]
        routes.append({
            "vehicle": v.id, "depot": v.depot,
            "stops": [inst.node_ids[n] for n in r.seq],
            "depart": _r(r.depart), "return": _r(r.returned), "end": _r(r.end),
            "distance_km": _r(r.distance, 3), "duration_min": _r(r.duration), "load": _r(r.load),
            "capacity": v.capacity, "cost": _r(r.cost, 4),
            "break": None if r.brk is None else {"after_stops": r.brk.position, "start": _r(r.brk.start),
                                                 "end": _r(r.brk.end)},
            "timeline": [{"stop": inst.node_ids[x.node], "name": inst.name_of(x.node), "arrive": _r(x.arrive),
                          "wait": _r(x.wait), "start": _r(x.start), "depart": _r(x.depart),
                          "load_after": _r(x.load_after), "window": _window_text(plan, x.node, x.window)}
                         for x in r.visits],
            "violations": list(r.violations),
        })
    return {
        "instance": inst.name,
        "distance_source": inst.settings.get("distance_source", "haversine"),
        "objective": _r(plan.objective, 4), "routing_cost": _r(plan.routing_cost, 4), "penalty": _r(plan.penalty, 4),
        "optional_penalty": _r(plan.optional_penalty, 4), "required_unserved": plan.required_unserved,
        "distance_km": _r(plan.distance, 3), "vehicles_used": len(plan.routes), "stops_served": plan.served,
        "routes": routes,
        "unassigned": [{"stop": u.stop_id, "name": u.name, "required": u.required, "reason": u.reason,
                        "detail": u.detail} for u in plan.unassigned],
        "violations": list(plan.violations),
        "meta": plan.meta,
        "times_are": "minutes after midnight",
    }


def to_json(plan: Plan) -> str:
    return json.dumps(plan_to_dict(plan), indent=2) + "\n"


def to_csv(plan: Plan) -> str:
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(CSV_FIELDS)
    inst = plan.instance
    for r in plan.routes:
        v = inst.vehicles[r.vehicle]
        w.writerow([v.id, v.depot, 0, v.depot, inst.name_of(inst.vehicle_node[r.vehicle]), "", "", "",
                    fmt_time(r.depart), f"{r.load:g}", ""])
        for k, x in enumerate(r.visits, 1):
            w.writerow([v.id, v.depot, k, inst.node_ids[x.node], inst.name_of(x.node), fmt_time(x.arrive),
                        f"{x.wait:.0f}", fmt_time(x.start), fmt_time(x.depart), f"{x.load_after:g}",
                        _window_text(plan, x.node, x.window)])
        w.writerow([v.id, v.depot, len(r.visits) + 1, v.depot, inst.name_of(inst.vehicle_node[r.vehicle]),
                    fmt_time(r.returned), "", "", "", "0", ""])
    return buf.getvalue()


def _summary_lines(plan: Plan) -> list[str]:
    req = plan.required_unserved
    return [
        f"routing cost {plan.routing_cost:.2f}, optional skip penalties {plan.optional_penalty:.2f}"
        + (f", {req} required stop(s) unservable (each adds {REQUIRED_PENALTY:,.0f} to the search objective)"
           if req else ""),
        f"{len(plan.routes)} vehicle(s), {plan.served} stop(s) served, {len(plan.unassigned)} unassigned, "
        f"{plan.distance:.1f} km",
    ]


def to_text(plan: Plan) -> str:
    inst = plan.instance
    out = [f"route-opt plan for {inst.name}", *_summary_lines(plan), ""]
    for r in plan.routes:
        v = inst.vehicles[r.vehicle]
        out.append(f"{v.id} from {v.depot}: {len(r.seq)} stops, {r.distance:.1f} km, {r.duration:.0f} min, "
                   f"load {r.load:g}/{v.capacity:g}, cost {r.cost:.2f}")
        out.append(f"  {'stop':<6} {'name':<24} {'arrive':>6} {'wait':>5} {'start':>6} {'depart':>6} {'load':>5}  window")
        out.append(f"  {v.depot:<6} {inst.name_of(inst.vehicle_node[r.vehicle])[:24]:<24} {'':>6} {'':>5} {'':>6} "
                   f"{fmt_time(r.depart):>6} {r.load:>5g}")
        for k, x in enumerate(r.visits, 1):
            out.append(f"  {inst.node_ids[x.node]:<6} {inst.name_of(x.node)[:24]:<24} {fmt_time(x.arrive):>6} "
                       f"{x.wait:>5.0f} {fmt_time(x.start):>6} {fmt_time(x.depart):>6} {x.load_after:>5g}  "
                       f"{_window_text(plan, x.node, x.window)}")
            if r.brk and r.brk.position == k:
                out.append(f"  {'break':<6} {'':<24} {'':>6} {'':>5} {fmt_time(r.brk.start):>6} {fmt_time(r.brk.end):>6}")
        out.append(f"  {v.depot:<6} {'return':<24} {fmt_time(r.returned):>6}")
        if r.brk and r.brk.position in (0, len(r.seq) + 1):
            where = "before leaving" if r.brk.position == 0 else "after returning"
            out.append(f"  break at depot {where}: {fmt_time(r.brk.start)}-{fmt_time(r.brk.end)}")
        for x in r.violations:
            out.append(f"  VIOLATION {x}")
        out.append("")
    if plan.unassigned:
        out.append("Unassigned:")
        for u in plan.unassigned:
            out.append(f"  {u.stop_id} {u.name} ({'required' if u.required else 'optional'}): {u.reason}, {u.detail}")
        out.append("")
    if plan.violations:
        out.append(f"{len(plan.violations)} violation(s):")
        out.extend(f"  {x}" for x in plan.violations)
    else:
        out.append("No violations.")
    return "\n".join(out) + "\n"


def to_markdown(plan: Plan) -> str:
    inst = plan.instance
    out = [f"# route-opt plan: {inst.name}", "", *[f"- {x}" for x in _summary_lines(plan)],
           f"- distances: {inst.settings.get('distance_source', 'haversine')}"
           + (" (straight-line approximation, not road distance)"
              if inst.settings.get("distance_source", "haversine") == "haversine" else ""), ""]
    out += ["| vehicle | stops | km | minutes | load | cost |", "|---|---:|---:|---:|---:|---:|"]
    for r in plan.routes:
        v = inst.vehicles[r.vehicle]
        out.append(f"| {v.id} | {len(r.seq)} | {r.distance:.1f} | {r.duration:.0f} | {r.load:g}/{v.capacity:g} | {r.cost:.2f} |")
    for r in plan.routes:
        v = inst.vehicles[r.vehicle]
        out += ["", f"## {v.id}", "", "| # | stop | name | arrive | wait | start | depart | load | window |",
                "|---:|---|---|---:|---:|---:|---:|---:|---|"]
        for k, x in enumerate(r.visits, 1):
            out.append(f"| {k} | {inst.node_ids[x.node]} | {inst.name_of(x.node)} | {fmt_time(x.arrive)} | {x.wait:.0f} | "
                       f"{fmt_time(x.start)} | {fmt_time(x.depart)} | {x.load_after:g} | "
                       f"{_window_text(plan, x.node, x.window)} |")
        if r.brk:
            out.append(f"\nBreak after {r.brk.position} stop(s): {fmt_time(r.brk.start)}-{fmt_time(r.brk.end)}.")
    if plan.unassigned:
        out += ["", "## Unassigned", "", "| stop | name | required | reason | detail |", "|---|---|---|---|---|"]
        for u in plan.unassigned:
            out.append(f"| {u.stop_id} | {u.name} | {'yes' if u.required else 'no'} | {u.reason} | {u.detail} |")
    out += ["", f"Violations: {len(plan.violations)}" if plan.violations else "No violations."]
    return "\n".join(out) + "\n"


def to_geojson(plan: Plan) -> str:
    inst = plan.instance
    feats = []

    def pt(node: int) -> list[float]:
        lat, lon = inst.latlon(node)
        return [round(lon, 6), round(lat, 6)]

    for i, d in enumerate(inst.depots):
        feats.append({"type": "Feature", "geometry": {"type": "Point", "coordinates": pt(i)},
                      "properties": {"kind": "depot", "id": d.id, "name": d.name}})
    vehicle_of = {}
    for r in plan.routes:
        for k, n in enumerate(r.seq, 1):
            vehicle_of[n] = (inst.vehicles[r.vehicle].id, k)
    for n in inst.stop_nodes:
        s = inst.stop_at(n)
        veh, k = vehicle_of.get(n, (None, None))
        feats.append({"type": "Feature", "geometry": {"type": "Point", "coordinates": pt(n)},
                      "properties": {"kind": "stop", "id": s.id, "name": s.name, "demand": s.demand,
                                     "required": s.required, "vehicle": veh, "sequence": k,
                                     "assigned": veh is not None}})
    for r in plan.routes:
        v = inst.vehicles[r.vehicle]
        depot = inst.vehicle_node[r.vehicle]
        coords = [pt(depot)] + [pt(n) for n in r.seq] + [pt(depot)]
        feats.append({"type": "Feature", "geometry": {"type": "LineString", "coordinates": coords},
                      "properties": {"kind": "route", "vehicle": v.id, "stops": len(r.seq),
                                     "distance_km": _r(r.distance, 3), "duration_min": _r(r.duration),
                                     "cost": _r(r.cost, 4),
                                     "note": "straight segments between stops, not road geometry"}})
    return json.dumps({"type": "FeatureCollection", "features": feats}, indent=1) + "\n"


FORMATS = {"text": to_text, "json": to_json, "csv": to_csv, "md": to_markdown, "geojson": to_geojson}
