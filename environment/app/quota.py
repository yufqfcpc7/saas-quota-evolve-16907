"""Quota balances, response headers and per tenant lock registry.

Quota is a per tenant boundary invariant. Balances are reported on
every processing response so a caller can pace retries, and the lock
registry gives each tenant an independent serialisation point.
"""

import threading


class QuotaBook:
    def __init__(self):
        self._locks = {}
        self._guard = threading.Lock()

    def remaining(self, tenant):
        if tenant is None:
            return None
        return int(tenant.get("quota_remaining", 0))

    def total(self, tenant):
        if tenant is None:
            return None
        return int(tenant.get("quota_total", 0))

    def snapshot(self, tenant):
        if tenant is None:
            return {"quota_total": None, "quota_remaining": None,
                    "quota_used": None}
        total = self.total(tenant)
        remaining = self.remaining(tenant)
        return {"quota_total": total, "quota_remaining": remaining,
                "quota_used": max(0, total - remaining)}

    def header_value(self, tenant):
        remaining = self.remaining(tenant)
        return "0" if remaining is None else str(max(0, remaining))

    def headers(self, tenant):
        return {"X-Quota-Remaining": self.header_value(tenant)}

    def exhausted_body(self, tenant):
        return {"error": "quota_exhausted",
                "quota_remaining": self.remaining(tenant) or 0}

    def lock_for(self, tenant_id):
        with self._guard:
            lock = self._locks.get(tenant_id)
            if lock is None:
                lock = threading.RLock()
                self._locks[tenant_id] = lock
            return lock

    def known_tenants(self):
        with self._guard:
            return sorted(self._locks.keys())

    def summary(self, tenants):
        return {"tenants": len(tenants),
                "remaining_total": sum(
                    self.remaining(tenant) or 0
                    for tenant in tenants),
                "locks": len(self.known_tenants())}
