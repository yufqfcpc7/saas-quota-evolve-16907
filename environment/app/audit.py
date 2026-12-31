"""Append only audit trail with monotonic sequence numbers.

Entries are never edited or removed by the service. Sequence numbers
are assigned under a lock so concurrent writers cannot interleave a
duplicate or out of order record, and a snapshot is a defensive copy.
"""

import threading


class AuditTrail:
    def __init__(self, clock):
        self.clock = clock
        self.entries = []
        self._lock = threading.Lock()

    def record(self, action, tenant_id, subject=None):
        with self._lock:
            entry = {"seq": len(self.entries) + 1,
                     "ts": self.clock.now(),
                     "action": action,
                     "tenant_id": tenant_id,
                     "subject": subject}
            self.entries.append(entry)
            return dict(entry)

    def snapshot(self):
        with self._lock:
            return [dict(entry) for entry in self.entries]

    def by_action(self, action):
        return [entry for entry in self.snapshot()
                if entry["action"] == action]

    def for_tenant(self, tenant_id):
        return [entry for entry in self.snapshot()
                if entry["tenant_id"] == tenant_id]

    def actions(self):
        return [entry["action"] for entry in self.snapshot()]

    def last_seq(self):
        with self._lock:
            return self.entries[-1]["seq"] if self.entries else 0

    def count(self):
        with self._lock:
            return len(self.entries)

    def summary(self):
        counts = {}
        for entry in self.snapshot():
            counts[entry["action"]] = counts.get(entry["action"], 0) + 1
        return {"entries": self.count(), "last_seq": self.last_seq(),
                "by_action": dict(sorted(counts.items()))}
