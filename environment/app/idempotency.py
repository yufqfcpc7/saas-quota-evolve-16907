"""Idempotency record store scoped by tenant.

A record keeps the original response body and headers so a repeated
call can be recognised as a replay of the first accepted job. Records
are keyed by tenant first, because the same caller chosen name under
two tenants is two unrelated jobs.
"""

import copy
import threading


class IdempotencyStore:
    def __init__(self, limit=10000):
        self._records = {}
        self._limit = max(1, int(limit))
        self._lock = threading.Lock()

    def _key(self, tenant_id, idempotency_key):
        return (tenant_id, idempotency_key)

    def get(self, tenant_id, idempotency_key):
        if idempotency_key is None:
            return None
        with self._lock:
            record = self._records.get(
                self._key(tenant_id, idempotency_key))
            return copy.deepcopy(record) if record else None

    def put(self, tenant_id, idempotency_key, status, body, headers):
        if idempotency_key is None:
            return None
        record = {"tenant_id": tenant_id,
                  "idempotency_key": idempotency_key,
                  "status": int(status),
                  "body": copy.deepcopy(body),
                  "headers": dict(headers or {})}
        with self._lock:
            self._records[self._key(tenant_id, idempotency_key)] = record
            while len(self._records) > self._limit:
                oldest = next(iter(self._records))
                del self._records[oldest]
        return copy.deepcopy(record)

    def contains(self, tenant_id, idempotency_key):
        return self.get(tenant_id, idempotency_key) is not None

    def discard(self, tenant_id, idempotency_key):
        with self._lock:
            return self._records.pop(
                self._key(tenant_id, idempotency_key), None) is not None

    def clear(self):
        with self._lock:
            self._records.clear()

    def count(self):
        with self._lock:
            return len(self._records)

    def summary(self):
        with self._lock:
            tenants = {key[0] for key in self._records}
            return {"records": len(self._records),
                    "tenants": len(tenants), "limit": self._limit}
