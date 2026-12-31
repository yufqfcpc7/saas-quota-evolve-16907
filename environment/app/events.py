"""Tiny synchronous event bus for domain notifications.

Subscribers run in registration order and a failing subscriber is
isolated from the publisher, because a metrics or audit observer must
never turn a committed domain write into a caller visible failure.
"""

import threading


class EventBus:
    def __init__(self, history_limit=500):
        self._subscribers = {}
        self._history = []
        self._history_limit = max(1, int(history_limit))
        self._lock = threading.Lock()
        self._sequence = 0
        self.subscriber_errors = 0

    def subscribe(self, topic, handler):
        with self._lock:
            handlers = self._subscribers.setdefault(topic, [])
            if handler not in handlers:
                handlers.append(handler)
        return handler

    def unsubscribe(self, topic, handler):
        with self._lock:
            handlers = self._subscribers.get(topic, [])
            if handler in handlers:
                handlers.remove(handler)
                return True
            return False

    def publish(self, topic, payload=None):
        with self._lock:
            self._sequence += 1
            event = {"seq": self._sequence, "topic": topic,
                     "payload": dict(payload or {})}
            self._history.append(event)
            if len(self._history) > self._history_limit:
                self._history = self._history[-self._history_limit:]
            handlers = list(self._subscribers.get(topic, []))
            handlers += list(self._subscribers.get("*", []))
        for handler in handlers:
            try:
                handler(event)
            except Exception:
                with self._lock:
                    self.subscriber_errors += 1
        return event

    def history(self, topic=None):
        with self._lock:
            rows = list(self._history)
        if topic is None:
            return rows
        return [row for row in rows if row["topic"] == topic]

    def topics(self):
        with self._lock:
            return sorted(self._subscribers.keys())

    def snapshot(self):
        with self._lock:
            return {"published": self._sequence,
                    "history": len(self._history),
                    "topics": sorted(self._subscribers.keys()),
                    "subscriber_errors": self.subscriber_errors}
