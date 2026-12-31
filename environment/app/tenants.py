"""Tenant plans, the deterministic clock and shared response values.

Fault model: callers retry, race, present stale credentials and cross
tenant boundaries. Public operations therefore return a Response value
instead of raising for an expected domain fault, which keeps failure
isolation at the service boundary and makes replay handling explicit.
"""

import time
from collections import namedtuple

Response = namedtuple("Response", ["status", "body", "headers"],
                      defaults=[{}])

PLANS = {
    "free": {"ocr": False, "export": False, "quota": 5,
             "included": 5, "base_cents": 0},
    "pro": {"ocr": True, "export": True, "quota": 100,
            "included": 5, "base_cents": 4900},
    "enterprise": {"ocr": True, "export": True, "quota": 10000,
                   "included": 500, "base_cents": 19900},
}

PLAN_NAMES = tuple(PLANS.keys())
PAID_FEATURES = ("ocr", "export")
OPERATIONS = ("process", "ocr", "export")


class VirtualClock:
    """Deterministic clock. Time only moves when a caller advances it."""

    def __init__(self, start=1700000000):
        self._now = int(start)
        self._advances = 0

    def now(self):
        return self._now

    def advance(self, seconds):
        amount = int(seconds)
        if amount < 0:
            raise ValueError("clock cannot move backwards")
        self._now += amount
        self._advances += 1
        return self._now

    def set(self, timestamp):
        value = int(timestamp)
        if value < self._now:
            raise ValueError("clock cannot move backwards")
        self._now = value
        return self._now

    def isoformat(self):
        return time.strftime("%Y-%m-%dT%H:%M:%SZ",
                             time.gmtime(self._now))

    def snapshot(self):
        return {"now": self._now, "iso": self.isoformat(),
                "advances": self._advances}


def plan_catalog():
    """Return a defensive copy of the plan table for diagnostics."""
    return {name: dict(spec) for name, spec in PLANS.items()}


def known_plan(plan):
    return isinstance(plan, str) and plan in PLANS


def plan_spec(plan):
    if not known_plan(plan):
        return None
    return dict(PLANS[plan])


def plan_allows(plan, feature):
    spec = PLANS.get(plan) or {}
    if feature == "process":
        return True
    return bool(spec.get(feature, False))


def default_quota(plan):
    return int((PLANS.get(plan) or {}).get("quota", 0))


def default_included(plan):
    return int((PLANS.get(plan) or {}).get("included", 0))


def base_cents(plan):
    return int((PLANS.get(plan) or {}).get("base_cents", 0))


def tenant_public(record):
    if record is None:
        return None
    return {
        "id": record["id"],
        "name": record["name"],
        "plan": record["plan"],
        "quota_total": int(record.get("quota_total", 0)),
        "quota_remaining": int(record.get("quota_remaining", 0)),
        "included_units": int(record.get("included_units", 0)),
        "created_at": int(record.get("created_at", 0)),
    }


class TenantRegistry:
    """In process tenant index backed by the repository dictionary."""

    def __init__(self, records):
        self.records = records
        self._by_name = {}

    def add(self, record):
        self.records[record["id"]] = record
        self._by_name.setdefault(record["name"], []).append(record["id"])
        return record

    def get(self, tenant_id):
        if not isinstance(tenant_id, str):
            return None
        return self.records.get(tenant_id)

    def exists(self, tenant_id):
        return self.get(tenant_id) is not None

    def all(self):
        return [self.records[key] for key in sorted(self.records)]

    def ids_for_name(self, name):
        return list(self._by_name.get(name, []))

    def count(self):
        return len(self.records)

    def plan_counts(self):
        counts = {name: 0 for name in PLAN_NAMES}
        for record in self.records.values():
            plan = record.get("plan")
            if plan in counts:
                counts[plan] += 1
        return counts

    def snapshot(self):
        return {"tenants": self.count(), "plans": self.plan_counts()}
