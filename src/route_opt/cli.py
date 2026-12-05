"""Command line: solve, check, compare, bench, demo."""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

from . import __version__
from .api import solve
from .bench import bench_markdown, run_bench
from .construct import CONSTRUCTORS
from .generate import demo_instance
from .html_report import render_html
from .loader import instance_to_dict, load_instance, load_plan
from .model import InstanceError
from .output import FORMATS, to_text
from .plan import check_plan
from .search import ACCEPT_RULES, SolverConfig

ALL_FORMATS = [*FORMATS, "html"]


def _render(plan, fmt: str) -> str:
    return render_html(plan) if fmt == "html" else FORMATS[fmt](plan)


def _emit(text: str, out: str | None) -> None:
    if out:
        Path(out).write_text(text, encoding="utf-8", newline="\n")
    else:
        sys.stdout.write(text)


def _add_solver_args(p: argparse.ArgumentParser) -> None:
    p.add_argument("--construct", choices=sorted(CONSTRUCTORS), default="savings")
    p.add_argument("--accept", choices=ACCEPT_RULES, default="lahc",
                   help="acceptance rule for the random-move phase (descent = improving moves only)")
    p.add_argument("--iterations", type=int, default=3000)
    p.add_argument("--time-limit", type=float, default=None, help="seconds; results stop being reproducible if hit")
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--no-local-search", action="store_true")


def _add_instance_args(p: argparse.ArgumentParser) -> None:
    p.add_argument("instance", help="instance .json, .toml, or a folder with depots.csv, stops.csv, vehicles.csv")
    p.add_argument("--speed", type=float, default=None, help="km/h for haversine travel times (overrides file)")
    p.add_argument("--circuity", type=float, default=None, help="road distance / straight distance (overrides file)")


def _config(a: argparse.Namespace) -> SolverConfig:
    return SolverConfig(construct=a.construct, accept=a.accept, iterations=a.iterations, time_limit=a.time_limit,
                        seed=a.seed, local_search=not a.no_local_search)


def cmd_solve(a: argparse.Namespace) -> int:
    inst = load_instance(a.instance, a.speed, a.circuity)
    plan = solve(inst, _config(a))
    _emit(_render(plan, a.format), a.output)
    required_missing = any(u.required for u in plan.unassigned)
    return 3 if required_missing and a.strict else 0


def cmd_check(a: argparse.Namespace) -> int:
    inst = load_instance(a.instance, a.speed, a.circuity)
    plan = check_plan(inst, load_plan(a.plan))
    _emit(_render(plan, a.format), a.output)
    return 1 if plan.violations else 0


def cmd_compare(a: argparse.Namespace) -> int:
    inst = load_instance(a.instance, a.speed, a.circuity)
    configs = [
        ("savings, construction only", dict(construct="savings", local_search=False)),
        ("insertion, construction only", dict(construct="insertion", local_search=False)),
        ("savings + descent", dict(construct="savings", accept="descent")),
        ("savings + simulated annealing", dict(construct="savings", accept="sa")),
        ("savings + late acceptance", dict(construct="savings", accept="lahc")),
        ("insertion + late acceptance", dict(construct="insertion", accept="lahc")),
    ]
    rows = []
    for label, kw in configs:
        t = time.perf_counter()
        plan = solve(inst, SolverConfig(iterations=a.iterations, seed=a.seed, **kw))
        rows.append((label, plan, time.perf_counter() - t))
    if a.format == "json":
        _emit(json.dumps([{"config": lab, "objective": round(p.objective, 4), "routing_cost": round(p.routing_cost, 4),
                           "optional_penalty": round(p.optional_penalty, 4), "required_unserved": p.required_unserved,
                           "vehicles_used": len(p.routes), "unassigned": len(p.unassigned),
                           "distance_km": round(p.distance, 3), "runtime_s": round(t, 3)} for lab, p, t in rows],
                         indent=2) + "\n", a.output)
        return 0
    out = [f"Compare on {inst.name} ({len(inst.stops)} stops, {len(inst.vehicles)} vehicles, seed {a.seed})",
           "", "| config | routing cost | optional penalties | required unserved | vehicles | km | seconds |",
           "|---|---:|---:|---:|---:|---:|---:|"]
    for lab, p, t in rows:
        out.append(f"| {lab} | {p.routing_cost:.2f} | {p.optional_penalty:.2f} | {p.required_unserved} | {len(p.routes)} | "
                   f"{p.distance:.1f} | {t:.2f} |")
    _emit("\n".join(out) + "\n", a.output)
    return 0


def cmd_bench(a: argparse.Namespace) -> int:
    rows = run_bench(quick=a.quick, iterations=a.iterations, seed=a.seed)
    _emit(bench_markdown(rows), a.output)
    return 0


def cmd_demo(a: argparse.Namespace) -> int:
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    inst = demo_instance()
    (out / "demo-instance.json").write_text(json.dumps(instance_to_dict(inst), indent=2) + "\n", encoding="utf-8")
    plan = solve(inst, iterations=a.iterations, seed=a.seed)
    files = {"plan.txt": "text", "plan.json": "json", "routes.csv": "csv", "plan.md": "md",
             "plan.geojson": "geojson", "report.html": "html"}
    for name, fmt in files.items():
        (out / name).write_text(_render(plan, fmt), encoding="utf-8", newline="\n")
    sys.stdout.write(to_text(plan))
    sys.stdout.write(f"\nWrote {', '.join(['demo-instance.json', *files])} to {out}\n")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="route-opt", description="Vehicle routing for small fleets: capacity, time windows, "
                                "shifts and breaks. Distances are a haversine estimate unless you supply a matrix.")
    p.add_argument("--version", action="version", version=f"route-opt {__version__}")
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("solve", help="solve an instance")
    _add_instance_args(s)
    _add_solver_args(s)
    s.add_argument("--format", choices=ALL_FORMATS, default="text")
    s.add_argument("-o", "--output")
    s.add_argument("--strict", action="store_true", help="exit 3 if a required stop is left unassigned")
    s.set_defaults(func=cmd_solve)

    c = sub.add_parser("check", help="validate a plan (JSON with routes: [{vehicle, stops}])")
    _add_instance_args(c)
    c.add_argument("plan")
    c.add_argument("--format", choices=ALL_FORMATS, default="text")
    c.add_argument("-o", "--output")
    c.set_defaults(func=cmd_check)

    m = sub.add_parser("compare", help="run construction and acceptance variants side by side")
    _add_instance_args(m)
    m.add_argument("--iterations", type=int, default=2000)
    m.add_argument("--seed", type=int, default=0)
    m.add_argument("--format", choices=["md", "json"], default="md")
    m.add_argument("-o", "--output")
    m.set_defaults(func=cmd_compare)

    b = sub.add_parser("bench", help="benchmark: tiny instances vs exhaustive search, plus larger generated ones")
    b.add_argument("--quick", action="store_true", help="small subset (seconds)")
    b.add_argument("--iterations", type=int, default=3000)
    b.add_argument("--seed", type=int, default=0)
    b.add_argument("-o", "--output")
    b.set_defaults(func=cmd_bench)

    d = sub.add_parser("demo", help="solve the bundled synthetic demo and write every output format")
    d.add_argument("--out", default="route-opt-demo")
    d.add_argument("--iterations", type=int, default=3000)
    d.add_argument("--seed", type=int, default=0)
    d.set_defaults(func=cmd_demo)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if getattr(args, "iterations", 0) < 0:
            raise InstanceError("--iterations must be >= 0")
        return args.func(args)
    except (InstanceError, ValueError) as exc:
        sys.stderr.write(f"route-opt: error: {exc}\n")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
