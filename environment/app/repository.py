"""In process repository holding the three primary collections.

The repository owns the dictionaries so tenant, document and credential
stores can share one backing map each without copying records. Snapshot
counts feed diagnostics and never expose record bodies.
"""

import threading


class Repository:
    COLLECTIONS = ("tenants", "documents", "api_keys")

    def __init__(self):
        self.tenants = {}
        self.documents = {}
        self.api_keys = {}
        self.lock = threading.RLock()

    def collection(self, name):
        if name not in self.COLLECTIONS:
            raise KeyError("unknown collection " + str(name))
        return getattr(self, name)

    def counts(self):
        return {name: len(self.collection(name))
                for name in self.COLLECTIONS}

    def total_records(self):
        return sum(self.counts().values())

    def clear(self):
        with self.lock:
            for name in self.COLLECTIONS:
                self.collection(name).clear()

    def snapshot(self):
        return {"collections": self.counts(),
                "total_records": self.total_records()}


def sorted_records(records):
    return [records[key] for key in sorted(records)]
