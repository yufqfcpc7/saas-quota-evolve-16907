"""Multi tenant document SaaS package, version 3.0.0."""

from .service import Service
from .tenants import PLANS, Response, VirtualClock

__version__ = "3.0.0"
__all__ = ["Service", "PLANS", "Response", "VirtualClock",
           "__version__"]
