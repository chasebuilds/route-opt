"""route-opt: capacitated vehicle routing with time windows, written from scratch (stdlib only)."""

__version__ = "0.1.0"

from .api import solve  # noqa: E402
from .loader import load_instance, load_plan  # noqa: E402
from .model import BreakRule, Depot, Instance, InstanceError, Stop, Vehicle  # noqa: E402
from .plan import Plan, check_plan  # noqa: E402
from .search import Solver, SolverConfig  # noqa: E402

__all__ = ["BreakRule", "Depot", "Instance", "InstanceError", "Plan", "Solver", "SolverConfig", "Stop", "Vehicle",
           "__version__", "check_plan", "load_instance", "load_plan", "solve"]
