"""Runtime configuration read once from the process environment.

Live infrastructure is opt in through host variables. When a host is
absent the matching mirror stays disabled and the in process catalogue
serves alone, which keeps offline runs deterministic. Secrets are never
included in a summary.
"""

import os


def _parse_int(value, default, low, high):
    try:
        number = int(value)
    except (TypeError, ValueError):
        return default
    return max(low, min(high, number))


class RuntimeConfig:
    """Connection settings for Postgres, Redis and the HTTP listener."""

    def __init__(self, pg_host="", pg_port=5432, pg_database="saas_lab",
                 pg_user="saas_lab", pg_password="saas_lab",
                 redis_host="", redis_port=6379, api_host="0.0.0.0",
                 api_port=8080, cache_ttl_s=3600, require_live=False):
        self.pg_host = pg_host or ""
        self.pg_port = _parse_int(pg_port, 5432, 1, 65535)
        self.pg_database = pg_database or "saas_lab"
        self.pg_user = pg_user or "saas_lab"
        self.pg_password = pg_password or ""
        self.redis_host = redis_host or ""
        self.redis_port = _parse_int(redis_port, 6379, 1, 65535)
        self.api_host = api_host or "0.0.0.0"
        self.api_port = _parse_int(api_port, 8080, 1, 65535)
        self.cache_ttl_s = _parse_int(cache_ttl_s, 3600, 1, 86400)
        self.require_live = bool(require_live)

    @classmethod
    def from_env(cls, env=None):
        source = os.environ if env is None else env
        return cls(
            pg_host=source.get("PGHOST", ""),
            pg_port=source.get("PGPORT", "5432"),
            pg_database=source.get("PGDATABASE", "saas_lab"),
            pg_user=source.get("PGUSER", "saas_lab"),
            pg_password=source.get("PGPASSWORD", "saas_lab"),
            redis_host=source.get("REDIS_HOST", ""),
            redis_port=source.get("REDIS_PORT", "6379"),
            api_host=source.get("API_HOST", "0.0.0.0"),
            api_port=source.get("API_PORT", "8080"),
            cache_ttl_s=source.get("CACHE_TTL_SECONDS", "3600"),
            require_live=source.get("REQUIRE_LIVE_INFRA", "") == "1",
        )

    @property
    def database_enabled(self):
        return bool(self.pg_host)

    @property
    def cache_enabled(self):
        return bool(self.redis_host)

    @property
    def live_enabled(self):
        return self.database_enabled or self.cache_enabled

    def summary(self):
        return {
            "database": {"configured": self.database_enabled,
                         "host": self.pg_host or None,
                         "port": self.pg_port,
                         "database": self.pg_database,
                         "user": self.pg_user},
            "cache": {"configured": self.cache_enabled,
                      "host": self.redis_host or None,
                      "port": self.redis_port,
                      "ttl_seconds": self.cache_ttl_s},
            "api": {"host": self.api_host, "port": self.api_port},
            "require_live": self.require_live,
        }

    def validate(self):
        problems = []
        if self.require_live and not self.database_enabled:
            problems.append("PGHOST is required for live runs")
        if self.require_live and not self.cache_enabled:
            problems.append("REDIS_HOST is required for live runs")
        if not self.pg_database:
            problems.append("PGDATABASE must not be empty")
        if not self.pg_user:
            problems.append("PGUSER must not be empty")
        return problems
