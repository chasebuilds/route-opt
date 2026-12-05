"""Property tests: every local-search move keeps every route feasible; final plans never break rules."""

import random

import pytest

from route_opt.api import solve
from route_opt.construct import Solution, objective, savings
from route_opt.generate import generate_instance
from route_opt.plan import build_plan
from route_opt.search import Solver, SolverConfig
from route_opt.verify import verify_route

LAYOUTS = ["random", "clustered", "mixed"]


def random_instance(seed, n=None):
    rng = random.Random(seed)
    return generate_instance(n_stops=n or rng.randint(8, 18), n_vehicles=rng.randint(2, 4), seed=seed,
                             layout=LAYOUTS[seed % 3], windows=rng.choice(["tight", "wide", "none"]),
                             n_depots=rng.choice([1, 1, 2]), two_window_share=0.3, optional_share=0.2,
                             breaks=rng.random() < 0.7, capacity_slack=rng.choice([1.0, 1.2, 1.6]))


def assert_feasible(solver, sol: Solution):
    inst = solver.inst
    seen = []
    for vi, seq in enumerate(sol.routes):
        r = solver.ev.route(vi, seq)
        assert r is not None, f"infeasible route for vehicle {vi}"
        assert verify_route(inst, r) == []
        seen.extend(seq)
    assert len(seen) == len(set(seen)), "stop visited twice"
    assert set(seen) | sol.unassigned == set(inst.stop_nodes)
    assert not (set(seen) & sol.unassigned)


def start(seed):
    inst = random_instance(seed)
    solver = Solver(inst, SolverConfig(seed=seed))
    return solver, savings(solver.ev)


@pytest.mark.parametrize("seed", range(5))
def test_intra_route_moves_preserve_feasibility(seed):
    solver, sol = start(seed)
    before = objective(solver.ev, sol)
    for vi in range(len(sol.routes)):
        solver.improve_intra(sol, vi)
        assert_feasible(solver, sol)
    assert objective(solver.ev, sol) <= before + 1e-9


@pytest.mark.parametrize("seed", range(5))
def test_relocate_preserves_feasibility(seed):
    solver, sol = start(seed)
    before = objective(solver.ev, sol)
    solver.improve_relocate(sol)
    assert_feasible(solver, sol)
    assert objective(solver.ev, sol) <= before + 1e-9


@pytest.mark.parametrize("seed", range(5))
def test_swap_preserves_feasibility(seed):
    solver, sol = start(seed)
    before = objective(solver.ev, sol)
    solver.improve_swap(sol)
    assert_feasible(solver, sol)
    assert objective(solver.ev, sol) <= before + 1e-9


@pytest.mark.parametrize("seed", range(5))
def test_insert_drop_preserves_feasibility(seed):
    solver, sol = start(seed)
    solver.improve_insert_drop(sol)
    assert_feasible(solver, sol)


@pytest.mark.parametrize("seed", range(4))
def test_random_moves_accepted_only_when_feasible(seed):
    solver, sol = start(seed)
    for _ in range(300):
        move = solver.random_move(sol)
        if move is None:
            continue
        if solver.move_delta(sol, move) != float("inf"):
            solver.apply(sol, move)
            assert_feasible(solver, sol)


@pytest.mark.parametrize("seed", range(12))
def test_final_plans_never_violate_rules(seed):
    inst = random_instance(100 + seed)
    accept = ["descent", "sa", "lahc"][seed % 3]
    construct = ["savings", "insertion"][seed % 2]
    plan = solve(inst, iterations=400, seed=seed, accept=accept, construct=construct)
    for r in plan.routes:
        v = inst.vehicles[r.vehicle]
        assert r.load <= v.capacity + 1e-9
        assert r.end <= v.shift_end + 1e-9
        if v.max_duration is not None:
            assert r.duration <= v.max_duration + 1e-9
        for x in r.visits:
            s = inst.stop_at(x.node)
            assert not s.windows or any(a - 1e-9 <= x.start <= b + 1e-9 for a, b in s.windows)
        assert verify_route(inst, r) == []
    assert plan.violations == []


def test_local_search_never_worse_than_construction():
    inst = random_instance(7, n=20)
    for accept in ("descent", "sa", "lahc"):
        s = Solver(inst, SolverConfig(accept=accept, iterations=300))
        s.solve()
        assert s.stats.final_objective <= s.stats.construction_objective + 1e-9


def test_same_seed_same_plan():
    inst = random_instance(3, n=18)
    a = solve(inst, iterations=500, seed=42)
    b = solve(inst, iterations=500, seed=42)
    assert [r.seq for r in a.routes] == [r.seq for r in b.routes]
    assert a.objective == b.objective


def test_time_limit_is_respected():
    inst = random_instance(4, n=30)
    s = Solver(inst, SolverConfig(iterations=10**7, time_limit=0.5))
    sol = s.solve()
    assert s.stats.runtime_s < 5 and s.stats.timed_out
    build_plan(inst, sol, s.ev)


def test_zero_iterations_and_no_local_search():
    inst = random_instance(5, n=12)
    p0 = solve(inst, iterations=0)
    p1 = solve(inst, local_search=False)
    assert p0.objective <= p1.objective + 1e-9


def test_bad_config():
    with pytest.raises(ValueError):
        SolverConfig(accept="greedy")
    with pytest.raises(ValueError):
        SolverConfig(construct="magic")
