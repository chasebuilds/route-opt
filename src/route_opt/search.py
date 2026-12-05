"""Local search: 2-opt, or-opt, relocate, swap, insert and drop, plus an optional acceptance rule.

Every move is checked by the evaluator, so a move is only applied when all the
routes it touches stay feasible. The search is deterministic for a given seed
unless a wall-clock time limit cuts it short.
"""

from __future__ import annotations

import math
import random
import time
from dataclasses import dataclass, field

from .construct import CONSTRUCTORS, Solution, objective
from .model import EPS, Instance
from .schedule import Evaluator, Seq, SlackState

ACCEPT_RULES = ("descent", "sa", "lahc")


@dataclass
class SolverConfig:
    construct: str = "savings"
    accept: str = "lahc"
    iterations: int = 3000
    time_limit: float | None = None
    seed: int = 0
    lahc_length: int = 50
    sa_start: float = 0.3  # start temperature as a share of the mean cost per routed stop
    local_search: bool = True

    def __post_init__(self) -> None:
        if self.construct not in CONSTRUCTORS:
            raise ValueError(f"construct must be one of {sorted(CONSTRUCTORS)}")
        if self.accept not in ACCEPT_RULES:
            raise ValueError(f"accept must be one of {ACCEPT_RULES}")
        if self.iterations < 0:
            raise ValueError("iterations must be >= 0")


@dataclass
class SolveStats:
    construction_objective: float = 0.0
    descent_objective: float = 0.0
    final_objective: float = 0.0
    iterations_run: int = 0
    accepted: int = 0
    improvements: int = 0
    evaluations: int = 0
    runtime_s: float = 0.0
    timed_out: bool = False
    history: list[float] = field(default_factory=list)


class Solver:
    def __init__(self, inst: Instance, config: SolverConfig | None = None):
        self.inst = inst
        self.cfg = config or SolverConfig()
        self.ev = Evaluator(inst)
        self.rng = random.Random(self.cfg.seed)
        self.stats = SolveStats()
        self._deadline = math.inf

    # helpers
    def _timed_out(self) -> bool:
        if time.perf_counter() > self._deadline:
            self.stats.timed_out = True
            return True
        return False

    def cost(self, vi: int, seq: Seq) -> float:
        return self.ev.cost(vi, seq)

    def penalty(self, u: int) -> float:
        return self.inst.stop_at(u).skip_penalty

    def _servable(self, u: int) -> bool:
        return any(self.ev.route(vi, (u,)) is not None for vi in range(len(self.inst.vehicles)))

    # neighbourhoods (each scans and applies improving moves, returns True if anything improved)
    def improve_intra(self, sol: Solution, vi: int) -> bool:
        improved_any = False
        seq = sol.routes[vi]
        cur = self.cost(vi, seq)
        improved = True
        while improved and len(seq) > 1 and not self._timed_out():
            improved = False
            n = len(seq)
            for i in range(n - 1):  # 2-opt
                for j in range(i + 1, n):
                    cand = seq[:i] + seq[i:j + 1][::-1] + seq[j + 1:]
                    c = self.cost(vi, cand)
                    if c < cur - EPS:
                        seq, cur, improved = cand, c, True
                        break
                if improved:
                    break
            if improved:
                improved_any = True
                continue
            for length in (1, 2, 3):  # or-opt
                for i in range(n - length + 1):
                    seg = seq[i:i + length]
                    rest = seq[:i] + seq[i + length:]
                    for p in range(len(rest) + 1):
                        if p == i:
                            continue
                        cand = rest[:p] + seg + rest[p:]
                        c = self.cost(vi, cand)
                        if c < cur - EPS:
                            seq, cur, improved = cand, c, True
                            break
                    if improved:
                        break
                if improved:
                    break
            improved_any |= improved
        sol.routes[vi] = seq
        return improved_any

    def improve_relocate(self, sol: Solution) -> bool:
        improved = False
        nv = len(sol.routes)
        order = list(range(nv))
        self.rng.shuffle(order)
        for a in order:
            i = 0
            while i < len(sol.routes[a]):
                if self._timed_out():
                    return improved
                sa = sol.routes[a]
                u = sa[i]
                rem = sa[:i] + sa[i + 1:]
                ca_old, ca_new = self.cost(a, sa), self.cost(a, rem)
                best = None
                for b in range(nv):
                    if b == a:
                        continue
                    sb = sol.routes[b]
                    st = SlackState(self.inst, b, sb)
                    cb_old = self.cost(b, sb)
                    for p in range(len(sb) + 1):
                        if not st.can_insert(p, u):
                            continue
                        cand = sb[:p] + (u,) + sb[p:]
                        d = ca_new + self.cost(b, cand) - ca_old - cb_old
                        if d < -EPS and (best is None or d < best[0] - EPS):
                            best = (d, b, cand)
                if best:
                    sol.routes[a] = rem
                    sol.routes[best[1]] = best[2]
                    improved = True
                else:
                    i += 1
        return improved

    def improve_swap(self, sol: Solution) -> bool:
        improved = False
        nv = len(sol.routes)
        for a in range(nv):
            for b in range(a + 1, nv):
                restart = True
                while restart:
                    restart = False
                    if self._timed_out():
                        return improved
                    sa, sb = sol.routes[a], sol.routes[b]
                    base = self.cost(a, sa) + self.cost(b, sb)
                    for i in range(len(sa)):
                        for j in range(len(sb)):
                            na = sa[:i] + (sb[j],) + sa[i + 1:]
                            ca = self.cost(a, na)
                            if ca == math.inf:
                                continue
                            nb = sb[:j] + (sa[i],) + sb[j + 1:]
                            if ca + self.cost(b, nb) < base - EPS:
                                sol.routes[a], sol.routes[b] = na, nb
                                improved = restart = True
                                break
                        if restart:
                            break
        return improved

    def improve_insert_drop(self, sol: Solution) -> bool:
        from .construct import best_insertion

        improved = False
        for u in sorted(sol.unassigned):
            ins = best_insertion(self.ev, sol, u)
            if ins is not None and ins[0] < self.penalty(u) - EPS:
                _, vi, p = ins
                s = sol.routes[vi]
                sol.routes[vi] = s[:p] + (u,) + s[p:]
                sol.unassigned.discard(u)
                improved = True
        for vi in range(len(sol.routes)):
            i = 0
            while i < len(sol.routes[vi]):
                s = sol.routes[vi]
                u = s[i]
                if not self.inst.stop_at(u).required:
                    rem = s[:i] + s[i + 1:]
                    save = self.cost(vi, s) - self.cost(vi, rem)
                    if save > self.penalty(u) + EPS:
                        sol.routes[vi] = rem
                        sol.unassigned.add(u)
                        improved = True
                        continue
                i += 1
        return improved

    def descent(self, sol: Solution) -> None:
        improved = True
        while improved and not self._timed_out():
            improved = False
            for vi in range(len(sol.routes)):
                improved |= self.improve_intra(sol, vi)
            improved |= self.improve_relocate(sol)
            improved |= self.improve_swap(sol)
            improved |= self.improve_insert_drop(sol)

    # random moves for the acceptance phase: return (changed routes, unassigned add, unassigned remove) or None
    def random_move(self, sol: Solution):
        rng = self.rng
        nv = len(sol.routes)
        used = [vi for vi in range(nv) if sol.routes[vi]]
        kind = rng.choice(("ruin", "ruin", "ruin", "relocate", "relocate", "swap", "two_opt", "or_opt", "insert", "drop"))
        if kind == "ruin":
            return self.ruin_recreate(sol)
        if kind == "insert" and sol.unassigned:
            u = rng.choice(sorted(sol.unassigned))
            b = rng.randrange(nv)
            sb = sol.routes[b]
            p = rng.randrange(len(sb) + 1)
            if not SlackState(self.inst, b, sb).can_insert(p, u):
                return None
            return {b: sb[:p] + (u,) + sb[p:]}, set(), {u}
        if not used:
            return None
        a = rng.choice(used)
        sa = sol.routes[a]
        if kind == "drop":
            i = rng.randrange(len(sa))
            if self.inst.stop_at(sa[i]).required:
                return None
            return {a: sa[:i] + sa[i + 1:]}, {sa[i]}, set()
        if kind == "two_opt" and len(sa) > 1:
            i, j = sorted(rng.sample(range(len(sa)), 2))
            return {a: sa[:i] + sa[i:j + 1][::-1] + sa[j + 1:]}, set(), set()
        if kind == "or_opt" and len(sa) > 1:
            length = rng.randint(1, min(3, len(sa) - 1))
            i = rng.randrange(len(sa) - length + 1)
            seg, rest = sa[i:i + length], sa[:i] + sa[i + length:]
            p = rng.randrange(len(rest) + 1)
            return {a: rest[:p] + seg + rest[p:]}, set(), set()
        if kind == "swap" and nv > 1:
            b = rng.choice([x for x in range(nv) if x != a])
            sb = sol.routes[b]
            if not sb:
                return None
            i, j = rng.randrange(len(sa)), rng.randrange(len(sb))
            return {a: sa[:i] + (sb[j],) + sa[i + 1:], b: sb[:j] + (sa[i],) + sb[j + 1:]}, set(), set()
        if nv > 1:  # relocate
            b = rng.choice([x for x in range(nv) if x != a])
            sb = sol.routes[b]
            i = rng.randrange(len(sa))
            p = rng.randrange(len(sb) + 1)
            if not SlackState(self.inst, b, sb).can_insert(p, sa[i]):
                return None
            return {a: sa[:i] + sa[i + 1:], b: sb[:p] + (sa[i],) + sb[p:]}, set(), set()
        return None

    def ruin_recreate(self, sol: Solution):
        """Remove a few related stops (near a random seed stop) and reinsert them greedily in random order."""
        from .construct import best_insertion

        rng, inst = self.rng, self.inst
        routed = [u for s in sol.routes for u in s]
        if not routed:
            return None
        k = rng.randint(2, max(2, min(10, len(routed) // 3)))
        seed = rng.choice(routed)
        removed = sorted(routed, key=lambda x: (inst.dist[seed][x] * (0.5 + rng.random()), x))[:k]
        tmp = sol.copy()
        gone = set(removed)
        tmp.routes = [tuple(u for u in s if u not in gone) for s in tmp.routes]
        order = removed + [u for u in sorted(sol.unassigned) if rng.random() < 0.5 and self._servable(u)]
        rng.shuffle(order)
        for u in order:
            ins = best_insertion(self.ev, tmp, u)
            if ins is not None and ins[0] < self.penalty(u) - EPS:
                _, vi, p = ins
                tmp.routes[vi] = tmp.routes[vi][:p] + (u,) + tmp.routes[vi][p:]
                tmp.unassigned.discard(u)
            else:
                tmp.unassigned.add(u)
        changes = {vi: s for vi, s in enumerate(tmp.routes) if s != sol.routes[vi]}
        return changes, tmp.unassigned - sol.unassigned, sol.unassigned - tmp.unassigned

    def move_delta(self, sol: Solution, move) -> float:
        changes, add, remove = move
        d = 0.0
        for vi, seq in changes.items():
            c = self.cost(vi, seq)
            if c == math.inf:
                return math.inf
            d += c - self.cost(vi, sol.routes[vi])
        return d + sum(self.penalty(u) for u in add) - sum(self.penalty(u) for u in remove)

    @staticmethod
    def apply(sol: Solution, move) -> None:
        changes, add, remove = move
        for vi, seq in changes.items():
            sol.routes[vi] = seq
        sol.unassigned |= add
        sol.unassigned -= remove

    def metaheuristic(self, sol: Solution) -> Solution:
        cfg = self.cfg
        cur = objective(self.ev, sol)
        best, best_obj = sol.copy(), cur
        routed = sum(len(s) for s in sol.routes) or 1
        routing = sum(self.cost(vi, s) for vi, s in enumerate(sol.routes))
        t0 = max(1e-9, cfg.sa_start * routing / routed)
        hist = [cur + t0] * max(1, cfg.lahc_length)  # start above the current cost so early uphill moves can pass
        for it in range(cfg.iterations):
            if self._timed_out():
                break
            self.stats.iterations_run = it + 1
            move = self.random_move(sol)
            if move is None:
                continue
            delta = self.move_delta(sol, move)
            if delta == math.inf:
                continue
            new = cur + delta
            if cfg.accept == "descent":
                ok = delta < -EPS
            elif cfg.accept == "sa":
                temp = t0 * (0.001 ** (it / max(1, cfg.iterations)))
                ok = delta < -EPS or self.rng.random() < math.exp(-delta / temp)
            else:
                k = it % len(hist)
                ok = new <= hist[k] + EPS or new <= cur + EPS
            if ok:
                self.apply(sol, move)
                cur = new
                self.stats.accepted += 1
                if cur < best_obj - EPS:
                    best, best_obj = sol.copy(), cur
                    self.stats.improvements += 1
            if cfg.accept == "lahc":
                hist[it % len(hist)] = cur
            if it % 250 == 0:
                self.stats.history.append(round(best_obj, 4))
        return best

    def solve(self) -> Solution:
        t_start = time.perf_counter()
        if self.cfg.time_limit is not None:
            self._deadline = t_start + self.cfg.time_limit
        sol = CONSTRUCTORS[self.cfg.construct](self.ev)
        self.stats.construction_objective = objective(self.ev, sol)
        if self.cfg.local_search:
            self.descent(sol)
            self.stats.descent_objective = objective(self.ev, sol)
            if self.cfg.iterations:
                sol = self.metaheuristic(sol)
                self.descent(sol)
        else:
            self.stats.descent_objective = self.stats.construction_objective
        self.stats.final_objective = objective(self.ev, sol)
        self.stats.evaluations = self.ev.calls
        self.stats.runtime_s = time.perf_counter() - t_start
        return sol
