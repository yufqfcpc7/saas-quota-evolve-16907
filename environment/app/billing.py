"""Metered usage ledger and billing preview arithmetic.

The ledger is append only. A preview is a pure read over the ledger and
the tenant plan, so calling it twice changes nothing and a retry of a
preview is always safe. Amounts are integer cents throughout.
"""

import threading

from .tenants import base_cents

FLAT_OVERAGE_CENTS = 50


class UsageLedger:
    def __init__(self, clock):
        self.clock = clock
        self.events = []
        self._lock = threading.Lock()

    def append(self, tenant_id, document_id, operation, ts=None):
        with self._lock:
            event = {"seq": len(self.events) + 1,
                     "tenant_id": tenant_id,
                     "document_id": document_id,
                     "operation": operation,
                     "units": 1,
                     "ts": int(self.clock.now() if ts is None else ts)}
            self.events.append(event)
            return dict(event)

    def snapshot(self):
        with self._lock:
            return [dict(event) for event in self.events]

    def events_for(self, tenant_id):
        return [event for event in self.snapshot()
                if event["tenant_id"] == tenant_id]

    def usage_for(self, tenant_id):
        return sum(int(event.get("units", 1))
                   for event in self.events_for(tenant_id))

    def operations_for(self, tenant_id):
        counts = {}
        for event in self.events_for(tenant_id):
            name = event["operation"]
            counts[name] = counts.get(name, 0) + int(event.get("units", 1))
        return dict(sorted(counts.items()))

    def count(self):
        with self._lock:
            return len(self.events)

    def last_seq(self):
        with self._lock:
            return self.events[-1]["seq"] if self.events else 0


def overage_units(usage, included):
    return max(0, int(usage) - int(included))


def preview_snapshot(tenant, usage):
    included = int(tenant.get("included_units", 0))
    overage = overage_units(usage, included)
    overage_cents = overage * FLAT_OVERAGE_CENTS
    base = base_cents(tenant.get("plan"))
    return {
        "tenant_id": tenant["id"],
        "plan": tenant.get("plan"),
        "usage_units": int(usage),
        "included_units": included,
        "overage_units": overage,
        "overage_cents": int(overage_cents),
        "base_cents": int(base),
        "total_cents": int(base + overage_cents),
    }


def preview_summary(preview):
    return ("usage=%d included=%d overage=%d total_cents=%d" % (
        preview["usage_units"], preview["included_units"],
        preview["overage_units"], preview["total_cents"]))
