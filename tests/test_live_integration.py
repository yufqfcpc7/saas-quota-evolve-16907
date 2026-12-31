"""Live integration checks against Postgres, Redis and TCP HTTP.

These run when REQUIRE_LIVE_INFRA is set or PGHOST is present, which is
the docker compose verify service. Each test creates its own synthetic
tenant through the real HTTP api, then verifies durable rows, cache
keys and wire behaviour independently with native drivers.
"""

import json
import os
import unittest
import urllib.error
import urllib.request
import uuid

LIVE = os.environ.get("REQUIRE_LIVE_INFRA") == "1" or bool(
    os.environ.get("PGHOST"))
BASE = os.environ.get("API_BASE_URL", "http://api:8080")


def http_call(method, path, body=None, headers=None):
    data = None
    final_headers = {"Content-Type": "application/json"}
    final_headers.update(headers or {})
    if body is not None:
        data = json.dumps(body).encode("utf-8")
    request = urllib.request.Request(
        BASE + path, data=data, headers=final_headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            raw = response.read().decode("utf-8")
            return (response.status, dict(response.headers.items()),
                    json.loads(raw) if raw else {})
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8")
        return (exc.code, dict(exc.headers.items()),
                json.loads(raw) if raw else {})


def make_live_tenant(plan="pro", quota=5, included=5):
    suffix = uuid.uuid4().hex[:8]
    status, _headers, tenant = http_call(
        "POST", "/api/v1/tenants",
        {"name": "Live Synthetic " + suffix, "plan": plan,
         "quota_units": quota, "included_units": included})
    assert status == 201, tenant
    tenant_id = tenant["id"]
    status, _headers, document = http_call(
        "POST", "/api/v1/documents", {"title": "Live document " + suffix},
        {"X-Tenant-Id": tenant_id})
    assert status == 201, document
    return tenant_id, document["id"]


def pg_connection():
    import pg8000.dbapi

    return pg8000.dbapi.connect(
        host=os.environ["PGHOST"],
        port=int(os.environ.get("PGPORT", "5432")),
        database=os.environ.get("PGDATABASE", "saas_lab"),
        user=os.environ.get("PGUSER", "saas_lab"),
        password=os.environ.get("PGPASSWORD") or None,
        timeout=5)


def redis_client():
    import redis

    return redis.Redis(
        host=os.environ["REDIS_HOST"],
        port=int(os.environ.get("REDIS_PORT", "6379")),
        socket_connect_timeout=5, socket_timeout=5,
        decode_responses=True)


@unittest.skipUnless(LIVE, "live infrastructure not configured")
class TestLiveIntegration(unittest.TestCase):
    def test_http_end_to_end_and_health(self):
        status, _headers, health = http_call("GET", "/health")
        self.assertEqual(status, 200, health)
        self.assertEqual(health["status"], "ok")
        self.assertTrue(health["database"]["ok"])
        self.assertTrue(health["cache"]["ok"])

        tenant_id, document_id = make_live_tenant(quota=2, included=5)
        status, headers, result = http_call(
            "POST", "/api/v1/documents/" + document_id + "/process",
            {"operation": "ocr", "idempotency_key": "live-job-1"},
            {"X-Tenant-Id": tenant_id})
        self.assertEqual(status, 200, result)
        self.assertEqual(headers.get("X-Quota-Remaining"), "1")
        self.assertEqual(result["quota_remaining"], 1)

        status, headers, replay = http_call(
            "POST", "/api/v1/documents/" + document_id + "/process",
            {"operation": "ocr", "idempotency_key": "live-job-1"},
            {"X-Tenant-Id": tenant_id})
        self.assertEqual(status, 200, replay)
        self.assertEqual(headers.get("X-Idempotent-Replay"), "true")
        self.assertEqual(headers.get("X-Quota-Remaining"), "1")

        status, _headers, issued = http_call(
            "POST", "/api/v1/api-keys", {"scopes": ["billing:read"]},
            {"X-Tenant-Id": tenant_id})
        self.assertEqual(status, 201, issued)
        status, _headers, preview = http_call(
            "GET", "/api/v1/billing/preview", None,
            {"X-Tenant-Id": tenant_id,
             "Authorization": "Bearer " + issued["api_key"]})
        self.assertEqual(status, 200, preview)
        self.assertEqual(preview["usage_units"], 1)
        self.assertEqual(preview["total_cents"], 4900)

        other_id, _other_doc = make_live_tenant()
        status, _headers, _body = http_call(
            "GET", "/api/v1/documents/" + document_id, None,
            {"X-Tenant-Id": other_id})
        self.assertEqual(status, 404)

    def test_postgres_rows_schema_and_digest(self):
        tenant_id, document_id = make_live_tenant(quota=3, included=1)
        status, _headers, result = http_call(
            "POST", "/api/v1/documents/" + document_id + "/process",
            {"operation": "process"}, {"X-Tenant-Id": tenant_id})
        self.assertEqual(status, 200, result)
        status, _headers, issued = http_call(
            "POST", "/api/v1/api-keys", {"scopes": ["docs:read"]},
            {"X-Tenant-Id": tenant_id})
        self.assertEqual(status, 201, issued)

        connection = pg_connection()
        try:
            cursor = connection.cursor()
            try:
                cursor.execute("SELECT 1")
                self.assertEqual(int(cursor.fetchone()[0]), 1)
                cursor.execute(
                    "SELECT column_name FROM information_schema.columns "
                    "WHERE table_name = 'usage_events'")
                columns = {row[0] for row in cursor.fetchall()}
                self.assertTrue(
                    {"tenant_id", "document_id", "operation", "units",
                     "service_seq"} <= columns)
                cursor.execute(
                    "SELECT quota_remaining FROM tenants WHERE id = %s",
                    (tenant_id,))
                self.assertEqual(int(cursor.fetchone()[0]), 2)
                cursor.execute(
                    "SELECT count(*) FROM documents "
                    "WHERE id = %s AND tenant_id = %s",
                    (document_id, tenant_id))
                self.assertEqual(int(cursor.fetchone()[0]), 1)
                cursor.execute(
                    "SELECT count(*) FROM usage_events "
                    "WHERE tenant_id = %s AND document_id = %s",
                    (tenant_id, document_id))
                self.assertEqual(int(cursor.fetchone()[0]), 1)
                cursor.execute(
                    "SELECT count(*) FROM audit_entries "
                    "WHERE tenant_id = %s", (tenant_id,))
                self.assertGreaterEqual(int(cursor.fetchone()[0]), 3)
                cursor.execute(
                    "SELECT digest_sha256 FROM api_keys "
                    "WHERE prefix = %s", (issued["prefix"],))
                digest = cursor.fetchone()[0]
                self.assertEqual(len(digest), 64)
                self.assertNotIn(issued["api_key"], digest)
            finally:
                cursor.close()
        finally:
            connection.close()

    def test_redis_keys_ttl_and_command_growth(self):
        tenant_id, document_id = make_live_tenant(quota=4, included=5)
        status, _headers, result = http_call(
            "POST", "/api/v1/documents/" + document_id + "/process",
            {"operation": "export"}, {"X-Tenant-Id": tenant_id})
        self.assertEqual(status, 200, result)

        client = redis_client()
        try:
            self.assertTrue(client.ping())
            before = int(client.info("stats").get(
                "total_commands_processed", 0))
            probe = "live:probe:" + uuid.uuid4().hex[:12]
            client.setex(probe, 120, "probe-value")
            self.assertEqual(client.get(probe), "probe-value")
            ttl = client.ttl(probe)
            self.assertTrue(0 < ttl <= 120)
            client.sadd(probe + ":set", "member")
            self.assertIn("member", client.smembers(probe + ":set"))
            client.delete(probe)
            self.assertIsNone(client.get(probe))
            after = int(client.info("stats").get(
                "total_commands_processed", 0))
            self.assertGreater(after, before)

            quota_key = "saas:quota:" + tenant_id
            self.assertEqual(client.get(quota_key), "3")
            self.assertGreater(client.ttl(quota_key), 0)
            document_raw = client.get("saas:document:" + document_id)
            self.assertIsNotNone(document_raw)
            self.assertEqual(json.loads(document_raw)["id"], document_id)
            self.assertIn(
                document_id,
                client.smembers(
                    "saas:tenant:" + tenant_id + ":documents"))
            self.assertIn(
                "export",
                client.smembers(
                    "saas:tenant:" + tenant_id + ":operations"))
            self.assertEqual(
                client.get("saas:document:" + document_id + ":state"),
                "done")
        finally:
            client.close()


if __name__ == "__main__":
    unittest.main()
