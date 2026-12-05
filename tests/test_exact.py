import itertools
import math

import pytest
from conftest import line_instance, stop, van

from route_opt.api import solve
from route_opt.exact import solve_exact
from route_opt.generate import generate_instance
from route_opt.schedule import evaluate


def brute_force(inst):
    """Independent check: every assignment of stops to vehicles (or unassigned) and every order."""
    nodes = inst.stop_nodes
    nv = len(inst.vehicles)
    best = math.inf
    for labels in itertools.product(range(nv + 1), repeat=len(nodes)):
        groups = [[u for u, lab in zip(nodes, labels, strict=True) if lab == vi] for vi in range(nv)]
        pen = sum(inst.stop_at(u).skip_penalty for u, lab in zip(nodes, labels, strict=True) if lab == nv)
        total = pen
        for vi, g in enumerate(groups):
            if not g:
                continue
            c = min((r.cost for p in itertools.permutations(g) if (r := evaluate(inst, vi, p)) is not None),
                    default=math.inf)
            total += c
            if total >= best:
                break
        best = min(best, total)
    return best


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_exact_matches_brute_force(seed):
    inst = generate_instance(n_stops=5, n_vehicles=2, seed=seed, windows="tight", optional_share=0.3)
    opt, _ = solve_exact(inst)
    assert opt == pytest.approx(brute_force(inst))


def test_exact_solution_is_feasible_and_consistent():
    inst = generate_instance(n_stops=6, n_vehicles=2, seed=9, windows="wide")
    opt, sol = solve_exact(inst)
    cost = sum(evaluate(inst, vi, s).cost for vi, s in enumerate(sol.routes)) + \
        sum(inst.stop_at(u).skip_penalty for u in sol.unassigned)
    assert cost == pytest.approx(opt)


@pytest.mark.parametrize("kw", [
    dict(n_stops=6, n_vehicles=2, seed=11, layout="random", windows="tight"),
    dict(n_stops=7, n_vehicles=2, seed=12, layout="clustered", windows="tight"),
    dict(n_stops=6, n_vehicles=3, seed=13, layout="mixed", windows="wide", optional_share=0.4),
    dict(n_stops=7, n_vehicles=1, seed=14, layout="random", windows="none", capacity_slack=1.0),
])
def test_heuristic_matches_exact_on_tiny(kw):
    inst = generate_instance(**kw)
    opt, _ = solve_exact(inst)
    plan = solve(inst, iterations=1500, seed=0)
    assert plan.objective == pytest.approx(opt, rel=1e-9)


def test_exact_skips_optional_when_cheaper():
    inst = line_instance([stop("A"), stop("B", required=False, penalty=3)], [van()], [1.0, 40.0])
    opt, sol = solve_exact(inst)
    assert opt == pytest.approx(2 + 3)
    assert sol.unassigned == {inst.node_index["B"]}


def test_exact_size_guard():
    inst = generate_instance(n_stops=10, n_vehicles=2, seed=1)
    with pytest.raises(ValueError):
        solve_exact(inst)
