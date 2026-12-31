"""Redis cache mirror through the real redis client.

When REDIS_HOST is present tenant, document and quota payloads are
cached with a bounded time to live and membership is tracked in sets.
Every client is closed in a finally block. Without a host an in process
dictionary with the same surface serves offline runs, and that fallback
is never used when a live host is configured.
"""

import json
import threading
import time


class CacheMirror:
    def __init__(self, config):
        self.config = config
        self._memory = {}
        self._sets = {}
        self._lock = threading.RLock()

    @property
    def enabled(self):
        return bool(self.config.redis_host)

    def describe(self):
        return {"configured": self.enabled,
                "host": self.config.redis_host or None,
                "port": self.config.redis_port,
                "ttl_seconds": self.config.cache_ttl_s,
                "client": "redis.Redis"}

    def _client(self):
        import redis

        return redis.Redis(
            host=self.config.redis_host,
            port=self.config.redis_port,
            socket_connect_timeout=5,
            socket_timeout=5,
            decode_responses=True,
        )

    def ping(self):
        if not self.enabled:
            return False
        client = self._client()
        try:
            return bool(client.ping())
        finally:
            client.close()

    def put(self, key, value, ttl=None):
        lifetime = int(ttl or self.config.cache_ttl_s)
        if not self.enabled:
            with self._lock:
                self._memory[key] = (value, time.time() + lifetime)
            return True
        client = self._client()
        try:
            client.setex(key, lifetime, value)
            return True
        finally:
            client.close()

    def get(self, key):
        if not self.enabled:
            with self._lock:
                entry = self._memory.get(key)
                if entry is None or entry[1] < time.time():
                    self._memory.pop(key, None)
                    return None
                return entry[0]
        client = self._client()
        try:
            return client.get(key)
        finally:
            client.close()

    def delete(self, key):
        if not self.enabled:
            with self._lock:
                existed = self._memory.pop(key, None) is not None
                existed = self._sets.pop(key, None) is not None or existed
                return existed
        client = self._client()
        try:
            return bool(client.delete(key))
        finally:
            client.close()

    def add_to_set(self, key, member):
        if not self.enabled:
            with self._lock:
                self._sets.setdefault(key, set()).add(member)
            return True
        client = self._client()
        try:
            client.sadd(key, member)
            return True
        finally:
            client.close()

    def set_members(self, key):
        if not self.enabled:
            with self._lock:
                return set(self._sets.get(key, set()))
        client = self._client()
        try:
            return set(client.smembers(key))
        finally:
            client.close()

    def remove_from_set(self, key, member):
        if not self.enabled:
            with self._lock:
                members = self._sets.get(key, set())
                members.discard(member)
            return True
        client = self._client()
        try:
            client.srem(key, member)
            return True
        finally:
            client.close()

    def ttl(self, key):
        if not self.enabled:
            with self._lock:
                entry = self._memory.get(key)
                if entry is None:
                    return -2
                return max(0, int(entry[1] - time.time()))
        client = self._client()
        try:
            return int(client.ttl(key))
        finally:
            client.close()

    def cache_tenant(self, tenant):
        payload = json.dumps(tenant, sort_keys=True)
        self.put("saas:tenant:" + tenant["id"], payload)
        self.put("saas:quota:" + tenant["id"],
                 str(int(tenant.get("quota_remaining", 0))))
        self.add_to_set("saas:tenants", tenant["id"])
        return True

    def cache_quota(self, tenant_id, remaining):
        return self.put("saas:quota:" + tenant_id, str(int(remaining)))

    def quota_value(self, tenant_id):
        raw = self.get("saas:quota:" + tenant_id)
        return None if raw is None else int(raw)

    def cache_document(self, document):
        payload = json.dumps(document, sort_keys=True)
        self.put("saas:document:" + document["id"], payload)
        self.add_to_set(
            "saas:tenant:" + document["tenant_id"] + ":documents",
            document["id"])
        self.add_to_set("saas:documents", document["id"])
        return True

    def remove_document(self, tenant_id, document_id):
        self.delete("saas:document:" + document_id)
        self.remove_from_set(
            "saas:tenant:" + tenant_id + ":documents", document_id)
        self.remove_from_set("saas:documents", document_id)
        return True

    def cache_api_key(self, record):
        public = {"prefix": record["prefix"],
                  "tenant_id": record["tenant_id"],
                  "scopes": list(record.get("scopes", [])),
                  "expires_at": record.get("expires_at"),
                  "grace_until": record.get("grace_until"),
                  "revoked": bool(record.get("revoked", False))}
        self.put("saas:api_key:" + record["prefix"],
                 json.dumps(public, sort_keys=True))
        self.add_to_set("saas:api_keys", record["prefix"])
        self.add_to_set(
            "saas:tenant:" + record["tenant_id"] + ":api_keys",
            record["prefix"])
        return True

    def record_process(self, tenant, document_id, operation, event_seq):
        self.cache_quota(tenant["id"], tenant["quota_remaining"])
        self.add_to_set(
            "saas:tenant:" + tenant["id"] + ":operations", operation)
        self.add_to_set(
            "saas:tenant:" + tenant["id"] + ":usage",
            "%s:%s" % (document_id, event_seq))
        self.put("saas:document:" + document_id + ":state", "done")
        return True

    def snapshot(self):
        with self._lock:
            return {"configured": self.enabled,
                    "memory_keys": len(self._memory),
                    "memory_sets": len(self._sets)}
