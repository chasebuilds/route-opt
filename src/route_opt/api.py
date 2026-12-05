"""One-call entry point: solve an instance and get a verified Plan back."""

from __future__ import annotations

from .model import Instance
from .plan import Plan, build_plan
from .search import Solver, SolverConfig


def solve(inst: Instance, config: SolverConfig | None = None, **kwargs) -> Plan:
    cfg = config or SolverConfig(**kwargs)
    solver = Solver(inst, cfg)
    sol = solver.solve()
    s = solver.stats
    meta = {"construct": cfg.construct, "accept": cfg.accept, "iterations": cfg.iterations, "seed": cfg.seed,
            "time_limit": cfg.time_limit, "local_search": cfg.local_search,
            "construction_objective": round(s.construction_objective, 4),
            "descent_objective": round(s.descent_objective, 4), "runtime_s": round(s.runtime_s, 3),
            "evaluations": s.evaluations, "iterations_run": s.iterations_run, "timed_out": s.timed_out}
    return build_plan(inst, sol, solver.ev, meta)
