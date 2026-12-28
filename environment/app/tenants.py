
"""Shared value types for the multi-tenant document SaaS lab.

Fault model: callers may retry, race, present stale keys, or cross tenant
boundaries. Every public operation returns a Response and never raises for
an expected domain fault, so failure isolation stays at the boundary.
"""
from collections import namedtuple

Response = namedtuple("Response", ["status", "body", "headers"], defaults=[{}])

PLANS = {
    "free": {"ocr": False, "export": False, "quota": 5, "included": 5, "base_cents": 0},
    "pro": {"ocr": True, "export": True, "quota": 100, "included": 5, "base_cents": 4900},
    "enterprise": {"ocr": True, "export": True, "quota": 10000, "included": 500, "base_cents": 19900},
}

class VirtualClock:
    """Deterministic clock. Time only moves when a test advances it."""
    def __init__(self, start=1700000000):
        self._now = start
    def now(self):
        return self._now
    def advance(self, seconds):
        self._now += seconds
        return self._now
