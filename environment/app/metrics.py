"""Small in process counters for operations and mirror failures.

Counters are monotonic for the life of a service instance. A snapshot is
a plain dictionary so diagnostics and health reporting can embed it
without sharing mutable state with a caller.
"""

import threading
import time


class Metrics:
    def __init__(self):
        self._counters = {}
        self._durations = {}
        self._lock = threading.Lock()
        self._started = time.time()

    def increment(self, name, amount=1):
        with self._lock:
            self._counters[name] = self._counters.get(name, 0) + amount
            return self._counters[name]

    def observe(self, name, seconds):
        value = max(0.0, float(seconds))
        with self._lock:
            bucket = self._durations.setdefault(
                name, {"count": 0, "total_seconds": 0.0, "max_seconds": 0.0})
            bucket["count"] += 1
            bucket["total_seconds"] += value
            bucket["max_seconds"] = max(bucket["max_seconds"], value)
            return dict(bucket)

    def value(self, name):
        with self._lock:
            return self._counters.get(name, 0)

    def snapshot(self):
        with self._lock:
            counters = dict(sorted(self._counters.items()))
            durations = {}
            for name, bucket in sorted(self._durations.items()):
                count = bucket["count"]
                durations[name] = {
                    "count": count,
                    "mean_seconds": round(
                        bucket["total_seconds"] / count, 6) if count else 0.0,
                    "max_seconds": round(bucket["max_seconds"], 6),
                }
            return {"counters": counters, "durations": durations,
                    "uptime_seconds": round(time.time() - self._started, 3)}

    def reset(self):
        with self._lock:
            self._counters.clear()
            self._durations.clear()
            self._started = time.time()


class Timer:
    """Context manager that records one operation duration."""

    def __init__(self, metrics, name):
        self.metrics = metrics
        self.name = name
        self._start = None

    def __enter__(self):
        self._start = time.time()
        return self

    def __exit__(self, exc_type, exc, traceback):
        if self._start is not None:
            self.metrics.observe(self.name, time.time() - self._start)
        return False
