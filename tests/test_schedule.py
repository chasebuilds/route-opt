import dataclasses
import random

import pytest
from conftest import line_instance, stop, van

from route_opt.generate import generate_instance
from route_opt.model import BreakRule
from route_opt.schedule import SlackState, evaluate, simulate
from route_opt.verify import verify_route

A, B = 1, 2  # node ids on the line instance (depot is 0)


def two_stops(sa=None, sb=None, **vk):
    sa = sa or stop("A", service=5)
    sb = sb or stop("B", service=5)
    return line_instance([sa, sb], [van(**vk)], [10.0, 20.0])


def test_hand_timeline():
    r = evaluate(two_stops(), 0, (A, B))
    assert [(x.arrive, x.start, x.depart) for x in r.visits] == [(10, 10, 15), (25, 25, 30)]
    assert r.returned == 50 and r.distance == 40 and r.cost == 40
    assert r.feasible and not verify_route(two_stops(), r)


def test_waiting_and_departure_delay():
    inst = two_stops(stop("A", service=5, windows=[(30, 40)]), cost_hour=60)
    fixed = simulate(inst, 0, (A, B), 0)
    assert fixed.visits[0].wait == 20
    r = evaluate(inst, 0, (A, B))
    assert r.depart == 20 and r.visits[0].wait == 0 and r.duration == 50


def test_second_window_is_used():
    inst = two_stops(stop("A", service=5, windows=[(0, 5), (30, 40)]))
    r = evaluate(inst, 0, (A,))
    assert r.visits[0].window == 1 and r.visits[0].start == 30


def test_late_arrival_is_infeasible():
    inst = two_stops(stop("A", windows=[(0, 5)]))
    assert evaluate(inst, 0, (A,)) is None
    assert any(v.startswith("window") for v in simulate(inst, 0, (A,), 0).violations)


def test_capacity_violation():
    inst = two_stops(stop("A", demand=6), stop("B", demand=6))
    assert evaluate(inst, 0, (A, B)) is None
    assert evaluate(inst, 0, (A,)) is not None
    assert "capacity" in evaluate(inst, 0, (A, B), strict=False).violations[0]


def test_shift_end_violation():
    assert evaluate(two_stops(end=45), 0, (A, B)) is None
    assert evaluate(two_stops(end=50), 0, (A, B)) is not None


def test_max_duration():
    assert evaluate(two_stops(max_duration=45), 0, (A, B)) is None
    assert evaluate(two_stops(max_duration=60), 0, (A, B)) is not None


def test_break_placed_inside_window():
    r = evaluate(two_stops(brk=BreakRule(10, 12, 20)), 0, (A, B))
    assert r.brk.position == 1 and r.brk.start == 15 and r.end == 60
    assert not verify_route(two_stops(brk=BreakRule(10, 12, 20)), r)


def test_break_absorbs_waiting():
    inst = two_stops(sb=stop("B", service=5, windows=[(40, 100)]), brk=BreakRule(10, 12, 20))
    r = evaluate(inst, 0, (A, B))
    assert r.end == 65 and r.brk is not None  # same end time as without a break


def test_break_not_needed_for_short_route():
    r = evaluate(two_stops(brk=BreakRule(30, 100, 200)), 0, (A,))
    assert r.brk is None and r.feasible


def test_break_window_missed_is_infeasible():
    inst = two_stops(start=10, brk=BreakRule(10, 0, 5))
    assert evaluate(inst, 0, (A,)) is None
    assert "break" in evaluate(inst, 0, (A,), strict=False).violations[-1]


def test_cost_formula():
    r = evaluate(two_stops(cost_km=2, cost_hour=60, fixed=50), 0, (A, B))
    assert r.cost == pytest.approx(50 + 2 * 40 + 60 * 50 / 60)


def test_load_profile():
    inst = two_stops(stop("A", demand=3), stop("B", demand=2))
    r = evaluate(inst, 0, (A, B))
    assert r.load == 5 and [x.load_after for x in r.visits] == [2, 0]


def test_empty_route_costs_nothing():
    r = evaluate(two_stops(fixed=99), 0, ())
    assert r.cost == 0 and r.feasible


def test_verify_catches_tampering():
    inst = two_stops(stop("A", service=5, windows=[(10, 12)]))
    r = evaluate(inst, 0, (A, B))
    bad = dataclasses.replace(r, visits=[dataclasses.replace(r.visits[0], start=20, depart=25), r.visits[1]])
    errs = verify_route(inst, bad)
    assert any("window" in e for e in errs)


@pytest.mark.parametrize("seed", range(6))
def test_slack_filter_never_rejects_a_feasible_insertion(seed):
    inst = generate_instance(n_stops=9, n_vehicles=2, seed=seed, windows="tight", two_window_share=0.4)
    rng = random.Random(seed)
    nodes = inst.stop_nodes
    checked = 0
    for _ in range(300):
        vi = rng.randrange(len(inst.vehicles))
        seq = tuple(rng.sample(nodes, rng.randint(0, 4)))
        if evaluate(inst, vi, seq) is None:
            continue
        st = SlackState(inst, vi, seq)
        for u in nodes:
            if u in seq:
                continue
            for p in range(len(seq) + 1):
                new = seq[:p] + (u,) + seq[p:]
                if evaluate(inst, vi, new) is not None:
                    checked += 1
                    assert st.can_insert(p, u), (seq, p, u)
    assert checked > 0
