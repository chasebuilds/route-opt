"""Benchmarks: tiny instances against exhaustive search, larger generated ones on their own."""

from __future__ import annotations

import time
from dataclasses import dataclass

from .api import solve
from .exact import solve_exact
from .generate import generate_instance
from .model import Instance
from .plan import build_plan
from .schedule import Evaluator

# (label, generator kwargs). Tiny ones are solved exactly as well.
TINY = [
    ("tiny-r6", dict(n_stops=6, n_vehicles=2, seed=11, layout="random", windows="tight")),
    ("tiny-c7", dict(n_stops=7, n_vehicles=2, seed=12, layout="clustered", windows="tight")),
    ("tiny-m7-opt", dict(n_stops=7, n_vehicles=2, seed=13, layout="mixed", windows="wide", optional_share=0.4)),
    ("tiny-r8", dict(n_stops=8, n_vehicles=2, seed=14, layout="random", windows="tight")),
    ("tiny-c8-3v", dict(n_stops=8, n_vehicles=3, seed=15, layout="clustered", windows="wide", capacity_slack=1.05)),
    ("tiny-m8-2tw", dict(n_stops=8, n_vehicles=2, seed=16, layout="mixed", windows="tight", two_window_share=0.6)),
    ("tiny-r8-open", dict(n_stops=8, n_vehicles=3, seed=17, layout="random", windows="none", capacity_slack=1.1)),
    ("tiny-c8-open-opt", dict(n_stops=8, n_vehicles=2, seed=18, layout="clustered", windows="none",
                              optional_share=0.5)),
    ("tiny-r8-1v", dict(n_stops=8, n_vehicles=1, seed=19, layout="random", windows="none", capacity_slack=1.0,
                        optional_share=0.0)),
]
LARGER = [
    ("gen-C40", dict(n_stops=40, n_vehicles=5, seed=21, layout="clustered", windows="tight")),
    ("gen-R40", dict(n_stops=40, n_vehicles=5, seed=22, layout="random", windows="tight")),
    ("gen-RC60-2d", dict(n_stops=60, n_vehicles=7, seed=23, layout="mixed", windows="wide", n_depots=2)),
    ("gen-R100", dict(n_stops=100, n_vehicles=10, seed=24, layout="random", windows="wide")),
]
QUICK_TINY = TINY[:2]
QUICK_LARGER = [("gen-R15", dict(n_stops=15, n_vehicles=3, seed=31, layout="random", windows="wide"))]


@dataclass
class BenchRow:
    instance: str
    stops: int
    vehicles: int
    used: int
    unassigned: int
    cost: float
    exact: float | None
    gap_pct: float | None
    runtime_s: float
    exact_runtime_s: float | None


def run_instance(label: str, inst: Instance, iterations: int, seed: int, exact: bool) -> BenchRow:
    t = time.perf_counter()
    plan = solve(inst, iterations=iterations, seed=seed)
    rt = time.perf_counter() - t
    opt = gap = ert = None
    if exact:
        t = time.perf_counter()
        opt, sol = solve_exact(inst)
        ert = time.perf_counter() - t
        build_plan(inst, sol, Evaluator(inst))  # the exact plan must also pass verification
        gap = 0.0 if opt <= 0 else max(0.0, (plan.objective - opt) / opt * 100)
    return BenchRow(label, len(inst.stops), len(inst.vehicles), len(plan.routes), len(plan.unassigned),
                    plan.objective, opt, gap, rt, ert)


def run_bench(quick: bool = False, iterations: int = 3000, seed: int = 0) -> list[BenchRow]:
    rows = []
    for label, kw in QUICK_TINY if quick else TINY:
        rows.append(run_instance(label, generate_instance(**kw, name=label), iterations, seed, exact=True))
    for label, kw in QUICK_LARGER if quick else LARGER:
        rows.append(run_instance(label, generate_instance(**kw, name=label), iterations, seed, exact=False))
    return rows


def bench_markdown(rows: list[BenchRow]) -> str:
    out = ["| instance | stops | vehicles (used/fleet) | unassigned | cost | exact optimum | gap | heuristic s | exact s |",
           "|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for r in rows:
        out.append(f"| {r.instance} | {r.stops} | {r.used}/{r.vehicles} | {r.unassigned} | {r.cost:.2f} | "
                   f"{'n/a' if r.exact is None else f'{r.exact:.2f}'} | "
                   f"{'unknown' if r.gap_pct is None else f'{r.gap_pct:.2f}%'} | {r.runtime_s:.2f} | "
                   f"{'' if r.exact_runtime_s is None else f'{r.exact_runtime_s:.2f}'} |")
    return "\n".join(out) + "\n"
