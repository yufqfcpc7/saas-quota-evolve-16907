"""Health reporting over the database and cache mirrors.

A component that is not configured is reported as configured false and
does not degrade the service, because offline runs are a supported
mode. A configured component that fails its probe degrades the report
so a container health check can keep traffic away from a broken node.
"""


class HealthProbe:
    def __init__(self, config, persistence, cache, clock):
        self.config = config
        self.persistence = persistence
        self.cache = cache
        self.clock = clock

    def _database(self):
        configured = self.persistence.enabled
        ok = True
        detail = "not configured"
        if configured:
            try:
                ok = bool(self.persistence.ping())
                detail = "SELECT 1 ok" if ok else "SELECT 1 failed"
            except Exception as exc:
                ok = False
                detail = type(exc).__name__
        return {"configured": configured, "ok": ok, "detail": detail,
                "driver": "pg8000.dbapi"}

    def _cache(self):
        configured = self.cache.enabled
        ok = True
        detail = "not configured"
        if configured:
            try:
                ok = bool(self.cache.ping())
                detail = "PING ok" if ok else "PING failed"
            except Exception as exc:
                ok = False
                detail = type(exc).__name__
        return {"configured": configured, "ok": ok, "detail": detail,
                "client": "redis.Redis"}

    def report(self):
        database = self._database()
        cache = self._cache()
        healthy = database["ok"] and cache["ok"]
        return {
            "status": "ok" if healthy else "degraded",
            "service": "saas-quota-evolve-16907",
            "version": "3.0.0",
            "checked_at": self.clock.now(),
            "database": database,
            "cache": cache,
            "require_live": self.config.require_live,
        }

    def is_healthy(self):
        return self.report()["status"] == "ok"
