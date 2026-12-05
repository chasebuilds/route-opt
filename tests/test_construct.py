import pytest
from conftest import line_instance, stop, van

from route_opt.construct import nearest_insertion, objective, savings
from route_opt.model import Depot, Instance, Stop, Vehicle
from route_opt.plan import build_plan
from route_opt.schedule import Evaluator


def star_instance():
    """Two pairs of stops in opposite directions: savings should pair each side."""
    # coordinates in km on a plane; 1 km = 1 minute
    pts = {"D": (0, 0), "E1": (10, 0), "E2": (11, 1), "W1": (-10, 0), "W2": (-11, -1)}
    ids = list(pts)
    dist = [[((pts[a][0] - pts[b][0]) ** 2 + (pts[a][1] - pts[b][1]) ** 2) ** 0.5 for b in ids] for a in ids]
    stops = [Stop(s, s, 0, 0, demand=2) for s in ids[1:]]
    vehicles = [Vehicle(f"V{k}", "D", 4, 0, 1000) for k in range(3)]
    return Instance("star", [Depot("D", "D", 0, 0)], stops, vehicles, dist, [r[:] for r in dist])


def routes_as_sets(inst, sol):
    return sorted(sorted(inst.node_ids[n] for n in seq) for seq in sol.routes if seq)


def test_savings_merges_neighbours():
    inst = star_instance()
    sol = savings(Evaluator(inst))
    assert routes_as_sets(inst, sol) == [["E1", "E2"], ["W1", "W2"]]
    assert not sol.unassigned


def test_savings_respects_capacity():
    inst = line_instance([stop(s, demand=4) for s in "ABC"], [van(f"V{k}", capacity=8) for k in range(3)])
    sol = savings(Evaluator(inst))
    for seq in sol.routes:
        assert sum(inst.stop_at(n).demand for n in seq) <= 8
    assert sum(len(s) for s in sol.routes) == 3


def test_savings_respects_windows_order():
    # B (far) must be served before A (near): only the order D-B-A-D is feasible for one van
    inst = line_instance([stop("A", windows=[(30, 40)]), stop("B", windows=[(0, 25)])], [van()], [5.0, 20.0])
    sol = savings(Evaluator(inst))
    assert [inst.node_ids[n] for n in sol.routes[0]] == ["B", "A"]


def test_single_route_on_a_line_is_out_and_back():
    inst = line_instance([stop(s) for s in "ABCD"], [van(capacity=10)])
    ev = Evaluator(inst)
    sol = savings(ev)
    assert objective(ev, sol) == pytest.approx(8.0)  # 4 km out, 4 km back


@pytest.mark.parametrize("builder", [savings, nearest_insertion])
def test_constructions_are_feasible(builder):
    from route_opt.generate import generate_instance
    inst = generate_instance(n_stops=25, n_vehicles=4, seed=5, windows="tight", n_depots=2)
    ev = Evaluator(inst)
    sol = builder(ev)
    build_plan(inst, sol, ev)  # raises if any route fails verification
    served = [n for s in sol.routes for n in s]
    assert len(served) == len(set(served))
    assert set(served) | sol.unassigned == set(inst.stop_nodes)


def test_nearest_insertion_on_line():
    inst = line_instance([stop(s) for s in "ABC"], [van(capacity=10, fixed=5)])
    ev = Evaluator(inst)
    sol = nearest_insertion(ev)
    assert [inst.node_ids[n] for n in sol.routes[0]] in (["A", "B", "C"], ["C", "B", "A"])


def reason_of(inst):
    from route_opt.api import solve
    plan = solve(inst, iterations=200)
    return {u.stop_id: u.reason for u in plan.unassigned}


def test_reason_capacity():
    inst = line_instance([stop("A", demand=50), stop("B")], [van(capacity=10)])
    assert reason_of(inst) == {"A": "capacity"}


def test_reason_window_unreachable():
    inst = line_instance([stop("A", windows=[(0, 5)]), stop("B")], [van()], [10.0, 2.0])
    assert reason_of(inst) == {"A": "window_unreachable"}


def test_reason_shift_too_short():
    inst = line_instance([stop("A"), stop("B")], [van(end=30)], [20.0, 2.0])  # out and back is 40 min
    assert reason_of(inst) == {"A": "shift_too_short"}


def test_reason_fleet_full():
    inst = line_instance([stop("A", demand=6), stop("B", demand=6)], [van(capacity=10)])
    reasons = reason_of(inst)
    assert list(reasons.values()) == ["fleet_full"]


def test_reason_not_worth_serving():
    inst = line_instance([stop("A"), stop("B", required=False, penalty=1)], [van(capacity=10)], [2.0, 50.0])
    assert reason_of(inst) == {"B": "not_worth_serving"}


def test_optional_stop_served_when_penalty_high():
    inst = line_instance([stop("A"), stop("B", required=False, penalty=1000)], [van(capacity=10)], [2.0, 50.0])
    assert reason_of(inst) == {}
