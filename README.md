# route-opt

Vehicle routing for small fleets: several vans, capacity limits, delivery time windows, shifts and a driver break. The solver is written from scratch in pure Python (standard library only) and makes no calls to any map service.

This is a portfolio project. It is not a replacement for OR-Tools, VROOM or commercial routing software, and it is not affiliated with any of them. Its sibling repo [geo-route](https://github.com/chasebuilds/geo-route) plans a single route; route-opt is the multi-vehicle problem (a capacitated VRP with time windows).

![Overview, light theme](docs/overview-light.png)

## What it does

- Reads depots, stops and vehicles from JSON, TOML or a folder of CSV files.
- Builds routes with Clarke-Wright savings (parallel version) or nearest insertion, then improves them with local search.
- Never returns a plan that breaks a rule. Stops it cannot place are listed as unassigned, with a reason.
- Writes the plan as text, CSV route sheets, JSON, Markdown, GeoJSON and a self-contained HTML report.

## Install

Python 3.11 or newer. There are no runtime dependencies.

```
pip install -e ".[dev]"     # from a checkout; dev adds pytest and ruff
route-opt demo --out demo-output
```

The name `route-opt` returned 404 on PyPI when checked on 2026-12-05 (`https://pypi.org/pypi/route-opt/json`), so the distribution keeps that name. It has not been published.

## Quick start

```
route-opt solve examples/small.toml                       # text route sheets
route-opt solve examples/csv --format html -o plan.html   # the glass report
route-opt solve examples/small.toml --format json -o plan.json
route-opt check examples/small.toml plan.json             # exit 0: no violations
route-opt check examples/small.toml examples/plan-broken.json   # exit 1, lists each violation
route-opt compare examples/demo.json                      # construction and acceptance variants side by side
route-opt bench                                           # tiny instances vs exhaustive search, plus larger ones
```

Exit codes: 0 ok, 1 `check` found violations, 2 bad input, 3 `solve --strict` left a required stop unassigned.

## The model

Times are clock times (`"08:30"`) or minutes after midnight. Distances are kilometres.

| Thing | Fields |
|---|---|
| Depot | id, name, lat, lon |
| Stop | id, name, lat, lon, demand, service minutes, one or two time windows, required (default true), skip penalty for optional stops |
| Vehicle | id, depot, capacity, shift start and end, max route duration, break rule, cost per km, cost per hour, fixed cost |
| Break rule | one break of N minutes that must start inside a window, e.g. 30 minutes starting between 11:30 and 13:00 |

How the rules are read:

- **Capacity.** Deliveries: the van leaves loaded with the route's total demand and the load drops at each stop.
- **Time windows.** Service starts at the first window the van can still reach. Arriving early means waiting. With two windows the van may wait for the second one.
- **Shift and duration.** The route must end by shift end, and end minus departure must fit the max duration. Departure can slide later than shift start when that removes waiting (forward time slack at the depot).
- **Break.** Taken at a stop after service, or at the depot before leaving or after returning. A route that ends before the break window opens does not need one. Waiting time can absorb the break.
- **Cost.** For each vehicle that leaves the depot: fixed cost + cost per km x distance + cost per hour x (end minus departure). An optional stop that is skipped adds its penalty. A required stop that cannot be placed adds 1,000,000 inside the search, so the solver only leaves one out when it truly cannot fit; reports show it separately.

### Distances

If the instance has a matrix (`settings.matrix = "matrix.csv"`, or `matrix.csv` in a CSV folder; long format `from,to,km,minutes`, every ordered pair, asymmetric is fine), it is used as given.

Otherwise distances are computed from lat/lon: haversine distance x circuity factor (default 1.3), travel time at a constant speed (default 40 km/h; `--speed` and `--circuity` override). **This is an approximation.** There is no road network, no one-way streets, no traffic, no turn costs. Use a real matrix when it matters.

### Input formats

- TOML or JSON: see `examples/small.toml` and `examples/demo.json`.
- CSV folder: `depots.csv`, `stops.csv` (columns `window1_start`, `window1_end`, `window2_start`, `window2_end`), `vehicles.csv` (columns `break_duration`, `break_earliest`, `break_latest`), optional `settings.csv` and `matrix.csv`. See `examples/csv/`.
- A plan for `check`: `{"routes": [{"vehicle": "VAN-1", "stops": ["A1", "A2"]}]}`. `solve --format json` writes this shape.

All example data is synthetic: made-up business names around an arbitrary coordinate.

## How it solves

1. **Screening.** Each stop is tried alone on each vehicle. A stop no vehicle can serve alone is unassigned straight away.
2. **Construction.**
   - *Savings (default):* stops go to the depot of the nearest vehicle that can serve them; per depot, routes are merged in order of the savings `d(0,i) + d(0,j) - d(i,j)`, trying both orientations, and a merge is kept only if some vehicle there can run it with every rule met. Routes are then matched to real vehicles, largest load first; leftovers go through cheapest insertion.
   - *Nearest insertion:* repeatedly take the unrouted stop closest to anything already placed and put it where it adds least cost.
3. **Descent.** Intra-route 2-opt and or-opt (segments of 1 to 3), inter-route relocate and swap, insertion of unassigned stops, dropping optional stops that cost more than their penalty. Repeated until nothing improves.
4. **Acceptance phase** (`--accept`, default `lahc`): random moves, including a ruin-and-recreate move that removes a few nearby stops and reinserts them greedily. `descent` keeps only improvements, `sa` is simulated annealing, `lahc` is late acceptance hill climbing. The best plan found is polished with one more descent.
5. **Verification.** Every final route is re-checked by `verify.py`, which reads the produced timeline and checks it against the instance without reusing the simulator.

Feasibility of an insertion is screened with forward time slack: break-free earliest times from shift start are lower bounds for every real schedule, so if the delay an insertion causes exceeds the slack downstream, the insertion is impossible. Anything that passes the screen gets a full evaluation (departure time and break placement chosen per route).

Runs are deterministic for a given `--seed` and `--iterations`. `--time-limit` is a safety cap; if it triggers, the result depends on machine speed.

## Output

- **Text / Markdown:** per-route timeline (arrive, wait, start, depart, load), break, totals, unassigned stops with reasons.
- **CSV:** one row per depot departure, stop and return, for route sheets.
- **JSON:** everything, with times in minutes after midnight.
- **GeoJSON:** depots and stops as Points (stops carry their vehicle and sequence), routes as LineStrings in `[lon, lat]` order. Segments are straight lines, not road geometry.
- **HTML:** one self-contained file (no external fonts, scripts, images or map tiles). Routes are drawn on an inline SVG plane using an equirectangular projection of lat/lon, so it is a sketch, not a map. Views: overview, timelines, route sheets, unassigned and notes. Light and dark themes with a toggle; honours `prefers-reduced-motion`. Example: `docs/example-report.html`.

Unassigned reasons: `capacity` (bigger than every vehicle), `window_unreachable` (no vehicle can arrive before the last window closes), `shift_too_short` (even a direct out-and-back trip breaks the shift, duration or break rule), `fleet_full` (fits alone, but not alongside the other stops), `not_worth_serving` (optional and costs more than its penalty), and `not_in_plan` for `check`.

| | |
|---|---|
| ![Overview, dark theme](docs/overview-dark.png) | ![Timelines](docs/timeline-light.png) |
| ![Route sheets, dark](docs/routes-dark.png) | |

## Benchmarks

`route-opt bench` on Windows 11, Python 3.14, one core, default settings (3000 iterations, seed 0). Instances come from the built-in generator: random, clustered and mixed layouts, tight or wide windows, some with two windows, some with optional stops, all vehicles with a 30 minute break rule. "Exact optimum" is exhaustive search: every stop order for each vehicle type (pruned only by capacity and by earliest possible arrival, both safe) and a subset dynamic program over vehicles. It is exact with respect to the same route evaluator, so the gap compares like with like.

| instance | stops | vehicles (used/fleet) | unassigned | cost | exact optimum | gap | heuristic s | exact s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| tiny-r6 | 6 | 2/2 | 0 | 222.27 | 222.27 | 0.00% | 0.04 | 0.00 |
| tiny-c7 | 7 | 2/2 | 0 | 176.33 | 176.33 | 0.00% | 0.04 | 0.01 |
| tiny-m7-opt | 7 | 2/2 | 0 | 192.15 | 192.15 | 0.00% | 0.04 | 0.04 |
| tiny-r8 | 8 | 2/2 | 0 | 257.90 | 257.90 | 0.00% | 0.04 | 0.01 |
| tiny-c8-3v | 8 | 3/3 | 0 | 234.42 | 234.42 | 0.00% | 0.04 | 0.01 |
| tiny-m8-2tw | 8 | 2/2 | 0 | 235.06 | 235.06 | 0.00% | 0.05 | 0.14 |
| tiny-r8-open | 8 | 3/3 | 0 | 239.84 | 239.84 | 0.00% | 0.03 | 0.00 |
| tiny-c8-open-opt | 8 | 2/2 | 0 | 160.57 | 160.57 | 0.00% | 0.04 | 0.05 |
| tiny-r8-1v | 8 | 1/1 | 0 | 172.52 | 172.52 | 0.00% | 0.04 | 1.72 |
| gen-C40 | 40 | 5/5 | 0 | 565.15 | n/a | unknown | 2.22 | |
| gen-R40 | 40 | 5/5 | 0 | 722.92 | n/a | unknown | 2.38 | |
| gen-RC60-2d | 60 | 6/7 | 0 | 789.39 | n/a | unknown | 9.70 | |
| gen-R100 | 100 | 9/10 | 0 | 1229.47 | n/a | unknown | 16.94 | |

The larger instances are "Solomon-like" only in spirit (clustered, random and mixed layouts with time windows). They are generated here; no benchmark data was downloaded, and the numbers are not comparable with published Solomon results, which use Euclidean distances, a vehicles-first objective and their own data (see Sources).

`route-opt compare examples/demo.json` on the demo instance (28 stops, 2 of which cannot be served):

| config | routing cost | required unserved | vehicles | km | seconds |
|---|---:|---:|---:|---:|---:|
| savings, construction only | 464.36 | 2 | 4 | 132.7 | 0.01 |
| insertion, construction only | 548.03 | 2 | 4 | 210.1 | 0.01 |
| savings + descent | 435.46 | 2 | 4 | 128.7 | 0.55 |
| savings + simulated annealing | 446.02 | 2 | 4 | 137.3 | 0.84 |
| savings + late acceptance | 435.46 | 2 | 4 | 128.7 | 0.98 |
| insertion + late acceptance | 444.90 | 2 | 4 | 146.1 | 1.03 |

## Evaluation and limits

- **It is a heuristic.** On the tiny instances above (6 to 8 stops) it matched the exhaustive optimum every time. That says little about larger instances: gaps on 40 to 100 stops are unknown, because nothing here computes an optimum or a lower bound at that size.
- **Haversine is not road distance.** The circuity factor is a single global guess. Real streets, rivers and one-way systems can make some legs much longer.
- **Exactness has a scope.** The exhaustive search is exact for the route evaluator's own choices (departure time from forward slack, break position from a candidate list). A smarter evaluator could find cheaper schedules for the same stop order.
- **Model gaps.** Deliveries only (no pickups or mixed loads), one break per driver, one trip per vehicle per day, routes return to their own depot, no driver skills or vehicle-stop compatibility, no traffic by time of day.
- **Speed.** Pure Python. About 2 seconds for 40 stops and 17 seconds for 100 stops at default settings on a desktop CPU. Fine for a small fleet, not for thousands of stops.
- **Seeds matter.** Different seeds can give different plans; run `compare` or a few seeds if the result is important.

## Development

```
pip install -e ".[dev]"
ruff check .
pytest -q
python scripts/build_docs.py                  # rebuilds docs/example-report.html and examples/demo.json
python scripts/build_docs.py --screenshots --profile-dir <throwaway folder>   # docs/*.png via headless Edge
```

Tests cover haversine against hand values, savings on hand-built instances, feasibility after every local-search move on random instances, rule checks on final plans, the exact solver against a separate brute force, heuristic vs exact on tiny instances, unassigned reasons, seed determinism, GeoJSON structure, the HTML report being self-contained, the CLI, and repo hygiene.

## Sources

- SINTEF, "Solomon benchmark" page for the VRPTW, https://www.sintef.no/projectweb/top/vrptw/solomon-benchmark/ (read 2026-12-05). Used only for two facts stated above: the results reported there use a hierarchical objective (fewest vehicles first, then total distance) and Euclidean distances. No instance data was downloaded.
- PyPI JSON API, https://pypi.org/pypi/route-opt/json (checked 2026-12-05, returned 404).

## Related projects

- [geo-route](https://github.com/chasebuilds/geo-route): single-business delivery route planner
- [sched-solve](https://github.com/chasebuilds/sched-solve): staff shift scheduler for small shops
- [deliv-sched](https://github.com/chasebuilds/deliv-sched): dock door and delivery appointment scheduler

## License

MIT, see `LICENSE`. Copyright 2026 chasebuilds.
