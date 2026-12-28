
"""Behavior-only verifier. Imports the app, never reads solution files."""
import hashlib
import os
import sys
import threading
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "environment"))
sys.path.insert(0, os.path.join(ROOT, "environment", "fixtures"))

from app.service import Service
from app.tenants import VirtualClock
import seed_saas


def make(plan="pro", quota=100, included=5):
    svc = Service(clock=VirtualClock())
    t = svc.create_tenant("Acme Synthetic", plan=plan, quota_units=quota,
                          included_units=included)
    assert t.status == 201, t
    return svc, t.body["id"]


class TestV1Parity(unittest.TestCase):
    def test_crud_round_trip(self):
        svc, tid = make()
        d = svc.create_document(tid, "Invoice", "body")
        self.assertEqual(d.status, 201)
        did = d.body["id"]
        self.assertEqual(svc.get_document(tid, did).body["title"], "Invoice")
        self.assertEqual(svc.list_documents(tid).body["count"], 1)
        upd = svc.update_document(tid, did, title="Invoice v2")
        self.assertEqual(upd.body["title"], "Invoice v2")
        self.assertEqual(svc.delete_document(tid, did).status, 200)
        self.assertEqual(svc.get_document(tid, did).status, 404)

    def test_unknown_plan_and_tenant(self):
        svc = Service(clock=VirtualClock())
        self.assertEqual(svc.create_tenant("X", plan="gold").status, 400)
        self.assertEqual(svc.get_tenant("ten_nope").status, 404)
        self.assertEqual(svc.create_document("ten_nope", "T").status, 404)

    def test_seed_is_deterministic(self):
        self.assertEqual(seed_saas.seed_digest(), seed_saas.seed_digest())
        data = seed_saas.build_seed()
        self.assertEqual(len(data["tenants"]), 25)
        self.assertEqual(len(data["documents"]), 2000)


class TestIsolationAndFlags(unittest.TestCase):
    def test_cross_tenant_document_is_404(self):
        svc, tid = make()
        other = svc.create_tenant("Other", plan="pro").body["id"]
        did = svc.create_document(tid, "Secret plans").body["id"]
        self.assertEqual(svc.get_document(other, did).status, 404)
        self.assertEqual(svc.update_document(other, did, title="x").status, 404)
        self.assertEqual(svc.delete_document(other, did).status, 404)
        self.assertEqual(svc.process_document(other, did).status, 404)
        self.assertEqual(svc.list_documents(other).body["count"], 0)
        self.assertEqual(svc.get_document(tid, did).status, 200)

    def test_free_plan_gates_ocr_and_export(self):
        svc, tid = make(plan="free", quota=5)
        did = svc.create_document(tid, "Scan").body["id"]
        self.assertEqual(svc.process_document(tid, did, operation="ocr").status, 403)
        self.assertEqual(svc.process_document(tid, did, operation="export").status, 403)
        self.assertEqual(svc.quota_remaining(tid), 5)
        self.assertEqual(svc.process_document(tid, did, operation="process").status, 200)

    def test_pro_plan_allows_ocr_and_export(self):
        svc, tid = make(plan="pro")
        did = svc.create_document(tid, "Scan").body["id"]
        self.assertEqual(svc.process_document(tid, did, operation="ocr").status, 200)
        self.assertEqual(svc.process_document(tid, did, operation="export").status, 200)


class TestQuota(unittest.TestCase):
    def test_sixteen_parallel_on_five_units(self):
        svc, tid = make(plan="pro", quota=5)
        did = svc.create_document(tid, "Batch").body["id"]
        results = []
        barrier = threading.Barrier(16)
        def worker():
            barrier.wait()
            results.append(svc.process_document(tid, did, operation="ocr"))
        threads = [threading.Thread(target=worker) for _ in range(16)]
        for th in threads:
            th.start()
        for th in threads:
            th.join()
        ok = [r for r in results if r.status == 200]
        denied = [r for r in results if r.status in (429, 402)]
        self.assertEqual(len(ok), 5)
        self.assertEqual(len(denied), 11)
        self.assertEqual(svc.quota_remaining(tid), 0)
        self.assertEqual(len(svc.usage_events), 5)
        for r in denied:
            self.assertEqual(r.headers.get("X-Quota-Remaining"), "0")
        remaining_seen = sorted(int(r.headers["X-Quota-Remaining"]) for r in ok)
        self.assertEqual(remaining_seen, [0, 1, 2, 3, 4])

    def test_quota_is_per_tenant_not_global(self):
        svc, tid = make(plan="pro", quota=1)
        other = svc.create_tenant("Other", plan="pro", quota_units=1).body["id"]
        d1 = svc.create_document(tid, "A").body["id"]
        d2 = svc.create_document(other, "B").body["id"]
        self.assertEqual(svc.process_document(tid, d1).status, 200)
        self.assertEqual(svc.process_document(tid, d1).status, 429)
        self.assertEqual(svc.process_document(other, d2).status, 200)

    def test_idempotent_retry_charges_once(self):
        svc, tid = make(plan="pro", quota=5)
        did = svc.create_document(tid, "Retry me").body["id"]
        first = svc.process_document(tid, did, idempotency_key="job-1")
        replay = svc.process_document(tid, did, idempotency_key="job-1")
        self.assertEqual(first.status, 200)
        self.assertEqual(replay.status, 200)
        self.assertEqual(replay.headers.get("X-Idempotent-Replay"), "true")
        self.assertEqual(svc.quota_remaining(tid), 4)
        self.assertEqual(len(svc.usage_events), 1)

    def test_failed_process_writes_nothing(self):
        svc, tid = make(plan="free", quota=5)
        did = svc.create_document(tid, "Scan").body["id"]
        svc.process_document(tid, did, operation="ocr")
        svc.process_document(tid, "doc_missing")
        self.assertEqual(len(svc.usage_events), 0)
        self.assertEqual(svc.quota_remaining(tid), 5)


class TestApiKeys(unittest.TestCase):
    def test_issue_stores_digest_only(self):
        svc, tid = make()
        issued = svc.issue_api_key(tid, ["docs:read", "docs:write"])
        self.assertEqual(issued.status, 201)
        key = issued.body["api_key"]
        self.assertTrue(key.startswith("tk_live_"))
        record = svc.api_keys[issued.body["prefix"]]
        self.assertEqual(record["digest"], hashlib.sha256(key.encode()).hexdigest())
        self.assertEqual(len(record["digest"]), 64)
        self.assertNotIn(key, repr(svc.api_keys))
        self.assertEqual(svc.authenticate(key).status, 200)
        self.assertEqual(svc.authenticate(key + "x").status, 401)
        self.assertEqual(svc.authenticate("tk_live_deadbeef_nope").status, 401)
        self.assertEqual(svc.authenticate("garbage").status, 401)

    def test_scopes_enforced(self):
        svc, tid = make()
        did = svc.create_document(tid, "Doc").body["id"]
        read_key = svc.issue_api_key(tid, ["docs:read"]).body["api_key"]
        self.assertEqual(svc.get_document(tid, did, api_key=read_key).status, 200)
        self.assertEqual(svc.create_document(tid, "No", api_key=read_key).status, 403)
        self.assertEqual(svc.process_document(tid, did, api_key=read_key).status, 403)
        self.assertEqual(svc.billing_preview(tid, api_key=read_key).status, 403)
        bill_key = svc.issue_api_key(tid, ["billing:read"]).body["api_key"]
        self.assertEqual(svc.billing_preview(tid, api_key=bill_key).status, 200)
        self.assertEqual(svc.get_document(tid, did, api_key=bill_key).status, 403)

    def test_key_of_other_tenant_rejected(self):
        svc, tid = make()
        other = svc.create_tenant("Other", plan="pro").body["id"]
        did = svc.create_document(tid, "Doc").body["id"]
        foreign = svc.issue_api_key(other, ["docs:read", "docs:write", "billing:read"]).body["api_key"]
        self.assertEqual(svc.get_document(tid, did, api_key=foreign).status, 403)
        self.assertEqual(svc.billing_preview(tid, api_key=foreign).status, 403)

    def test_ttl_expiry_with_virtual_clock(self):
        svc, tid = make()
        key = svc.issue_api_key(tid, ["docs:read"], ttl_seconds=60).body["api_key"]
        self.assertEqual(svc.authenticate(key).status, 200)
        svc.clock.advance(59)
        self.assertEqual(svc.authenticate(key).status, 200)
        svc.clock.advance(1)
        self.assertEqual(svc.authenticate(key).status, 401)

    def test_dual_key_rotation_grace_then_cutoff(self):
        svc, tid = make()
        issued = svc.issue_api_key(tid, ["docs:read"])
        old_key, prefix = issued.body["api_key"], issued.body["prefix"]
        rotated = svc.rotate_api_key(tid, prefix, grace_seconds=100)
        self.assertEqual(rotated.status, 201)
        new_key = rotated.body["api_key"]
        self.assertNotEqual(new_key, old_key)
        self.assertEqual(svc.authenticate(old_key).status, 200)
        self.assertEqual(svc.authenticate(new_key).status, 200)
        svc.clock.advance(101)
        self.assertEqual(svc.authenticate(old_key).status, 401)
        self.assertEqual(svc.authenticate(new_key).status, 200)

    def test_revoke_and_unknown_prefix(self):
        svc, tid = make()
        issued = svc.issue_api_key(tid, ["docs:read"])
        self.assertEqual(svc.revoke_api_key(issued.body["prefix"]).status, 200)
        self.assertEqual(svc.authenticate(issued.body["api_key"]).status, 401)
        self.assertEqual(svc.revoke_api_key("deadbeef").status, 404)
        self.assertEqual(svc.rotate_api_key(tid, "deadbeef").status, 404)


class TestBilling(unittest.TestCase):
    def _process_n(self, svc, tid, did, n):
        for _ in range(n):
            r = svc.process_document(tid, did)
            self.assertEqual(r.status, 200, r)

    def test_preview_within_included_units(self):
        svc, tid = make(plan="pro", quota=100, included=5)
        did = svc.create_document(tid, "Doc").body["id"]
        self._process_n(svc, tid, did, 3)
        p = svc.billing_preview(tid).body
        self.assertEqual(p["usage_units"], 3)
        self.assertEqual(p["overage_units"], 0)
        self.assertEqual(p["overage_cents"], 0)
        self.assertEqual(p["base_cents"], 4900)
        self.assertEqual(p["total_cents"], 4900)

    def test_preview_tiered_overage_exact_cents(self):
        svc, tid = make(plan="pro", quota=1000, included=5)
        did = svc.create_document(tid, "Doc").body["id"]
        self._process_n(svc, tid, did, 17)
        p = svc.billing_preview(tid).body
        self.assertEqual(p["overage_units"], 12)
        self.assertEqual(p["overage_cents"], 10 * 50 + 2 * 30)
        self.assertEqual(p["total_cents"], 4900 + 560)

    def test_preview_third_tier_and_free_base(self):
        svc, tid = make(plan="free", quota=1000, included=0)
        did = svc.create_document(tid, "Doc").body["id"]
        self._process_n(svc, tid, did, 60)
        p = svc.billing_preview(tid).body
        self.assertEqual(p["overage_cents"], 10 * 50 + 40 * 30 + 10 * 10)
        self.assertEqual(p["base_cents"], 0)
        self.assertEqual(p["total_cents"], 1800)

    def test_preview_is_pure_and_ledger_append_only(self):
        svc, tid = make(plan="pro", quota=100, included=5)
        did = svc.create_document(tid, "Doc").body["id"]
        self._process_n(svc, tid, did, 7)
        before = list(svc.usage_events)
        first = svc.billing_preview(tid).body
        second = svc.billing_preview(tid).body
        self.assertEqual(first, second)
        self.assertEqual(svc.usage_events, before)
        seqs = [e["seq"] for e in svc.usage_events]
        self.assertEqual(seqs, list(range(1, 8)))
        self.assertTrue(all(e["tenant_id"] == tid for e in svc.usage_events))

    def test_audit_trail_records_key_and_process_events(self):
        svc, tid = make(plan="pro", quota=10)
        did = svc.create_document(tid, "Doc").body["id"]
        svc.issue_api_key(tid, ["docs:read"])
        svc.process_document(tid, did)
        actions = [e["action"] for e in svc.audit_log]
        self.assertIn("api_key_issued", actions)
        self.assertIn("document_processed", actions)
        seqs = [e["seq"] for e in svc.audit_log]
        self.assertEqual(seqs, sorted(seqs))
        self.assertEqual(len(set(seqs)), len(seqs))


class TestBoundaryEdges(unittest.TestCase):
    def test_enterprise_plan_and_success_header(self):
        svc, tid = make(plan="enterprise", quota=3)
        did = svc.create_document(tid, "Doc").body["id"]
        r = svc.process_document(tid, did, operation="export")
        self.assertEqual(r.status, 200)
        self.assertEqual(r.headers["X-Quota-Remaining"], "2")
        self.assertEqual(r.body["quota_remaining"], 2)

    def test_unknown_tenant_process_and_preview(self):
        svc, tid = make()
        did = svc.create_document(tid, "Doc").body["id"]
        self.assertEqual(svc.process_document("ten_nope", did).status, 404)
        self.assertEqual(svc.billing_preview("ten_nope").status, 404)

    def test_rotation_preserves_scopes_and_grace_boundary(self):
        svc, tid = make()
        issued = svc.issue_api_key(tid, ["docs:read", "billing:read"])
        rotated = svc.rotate_api_key(tid, issued.body["prefix"], grace_seconds=50)
        auth = svc.authenticate(rotated.body["api_key"])
        self.assertEqual(sorted(auth.body["scopes"]), ["billing:read", "docs:read"])
        svc.clock.advance(50)
        self.assertEqual(svc.authenticate(issued.body["api_key"]).status, 200)
        svc.clock.advance(1)
        self.assertEqual(svc.authenticate(issued.body["api_key"]).status, 401)

    def test_idempotency_key_scoped_per_tenant(self):
        svc, tid = make(plan="pro", quota=5)
        other = svc.create_tenant("Other", plan="pro", quota_units=5).body["id"]
        d1 = svc.create_document(tid, "A").body["id"]
        d2 = svc.create_document(other, "B").body["id"]
        svc.process_document(tid, d1, idempotency_key="shared-name")
        r = svc.process_document(other, d2, idempotency_key="shared-name")
        self.assertEqual(r.status, 200)
        self.assertNotIn("X-Idempotent-Replay", r.headers)
        self.assertEqual(svc.quota_remaining(other), 4)

    def test_write_scope_covers_update_delete_list_gate(self):
        svc, tid = make()
        did = svc.create_document(tid, "Doc").body["id"]
        read_key = svc.issue_api_key(tid, ["docs:read"]).body["api_key"]
        self.assertEqual(svc.update_document(tid, did, title="x", api_key=read_key).status, 403)
        self.assertEqual(svc.delete_document(tid, did, api_key=read_key).status, 403)
        self.assertEqual(svc.list_documents(tid, api_key=read_key).status, 200)
        self.assertEqual(svc.get_document(tid, did).body["title"], "Doc")

    def test_preview_after_quota_exhaustion_counts_only_accepted(self):
        svc, tid = make(plan="pro", quota=2, included=0)
        did = svc.create_document(tid, "Doc").body["id"]
        for _ in range(5):
            svc.process_document(tid, did)
        p = svc.billing_preview(tid).body
        self.assertEqual(p["usage_units"], 2)
        self.assertEqual(p["overage_cents"], 100)

    def test_key_issue_for_unknown_tenant(self):
        svc, tid = make()
        self.assertEqual(svc.issue_api_key("ten_nope", ["docs:read"]).status, 404)

    def test_document_body_update_and_list_isolation_counts(self):
        svc, tid = make()
        other = svc.create_tenant("Other", plan="pro").body["id"]
        svc.create_document(tid, "A", "one")
        d2 = svc.create_document(tid, "B", "two").body["id"]
        svc.create_document(other, "C", "three")
        svc.update_document(tid, d2, body="two revised")
        self.assertEqual(svc.get_document(tid, d2).body["body"], "two revised")
        self.assertEqual(svc.list_documents(tid).body["count"], 2)
        self.assertEqual(svc.list_documents(other).body["count"], 1)


class TestHttpLayer(unittest.TestCase):
    def _api(self):
        from app.http_api import HttpApi
        svc = Service(clock=VirtualClock())
        return svc, HttpApi(svc)

    def test_http_tenant_document_process_flow(self):
        svc, api = self._api()
        status, _, tenant = api.handle("POST", "/api/v1/tenants",
                                       body={"name": "Acme", "plan": "pro", "quota_units": 2})
        self.assertEqual(status, 201)
        tid = tenant["id"]
        status, _, doc = api.handle("POST", "/api/v1/documents",
                                    headers={"X-Tenant-Id": tid}, body={"title": "Scan"})
        self.assertEqual(status, 201)
        status, headers, result = api.handle(
            "POST", "/api/v1/documents/" + doc["id"] + "/process",
            headers={"X-Tenant-Id": tid}, body={"operation": "ocr"})
        self.assertEqual(status, 200)
        self.assertEqual(headers["X-Quota-Remaining"], "1")
        self.assertEqual(result["operation"], "ocr")

    def test_http_plan_gate_and_quota_exhaustion(self):
        svc, api = self._api()
        _, _, tenant = api.handle("POST", "/api/v1/tenants",
                                  body={"name": "Free", "plan": "free", "quota_units": 1})
        tid = tenant["id"]
        _, _, doc = api.handle("POST", "/api/v1/documents",
                               headers={"X-Tenant-Id": tid}, body={"title": "Scan"})
        status, _, _ = api.handle("POST", "/api/v1/documents/" + doc["id"] + "/process",
                                  headers={"X-Tenant-Id": tid}, body={"operation": "ocr"})
        self.assertEqual(status, 403)
        status, _, _ = api.handle("POST", "/api/v1/documents/" + doc["id"] + "/process",
                                  headers={"X-Tenant-Id": tid}, body={})
        self.assertEqual(status, 200)
        status, headers, _ = api.handle("POST", "/api/v1/documents/" + doc["id"] + "/process",
                                        headers={"X-Tenant-Id": tid}, body={})
        self.assertEqual(status, 429)
        self.assertEqual(headers["X-Quota-Remaining"], "0")

    def test_http_billing_preview_and_bearer_scope(self):
        svc, api = self._api()
        _, _, tenant = api.handle("POST", "/api/v1/tenants",
                                  body={"name": "Acme", "plan": "pro",
                                        "quota_units": 50, "included_units": 5})
        tid = tenant["id"]
        status, _, issued = api.handle("POST", "/api/v1/api-keys",
                                       headers={"X-Tenant-Id": tid},
                                       body={"scopes": ["billing:read"]})
        self.assertEqual(status, 201)
        status, _, preview = api.handle(
            "GET", "/api/v1/billing/preview",
            headers={"X-Tenant-Id": tid, "Authorization": "Bearer " + issued["api_key"]})
        self.assertEqual(status, 200)
        self.assertEqual(preview["total_cents"], 4900)
        status, _, _ = api.handle("GET", "/api/v1/documents/doc_x",
                                  headers={"X-Tenant-Id": tid,
                                           "Authorization": "Bearer " + issued["api_key"]})
        self.assertEqual(status, 403)

    def test_http_unknown_route_and_cross_tenant_404(self):
        svc, api = self._api()
        _, _, tenant = api.handle("POST", "/api/v1/tenants", body={"name": "A", "plan": "pro"})
        _, _, other = api.handle("POST", "/api/v1/tenants", body={"name": "B", "plan": "pro"})
        _, _, doc = api.handle("POST", "/api/v1/documents",
                               headers={"X-Tenant-Id": tenant["id"]}, body={"title": "Doc"})
        status, _, _ = api.handle("GET", "/api/v1/documents/" + doc["id"],
                                  headers={"X-Tenant-Id": other["id"]})
        self.assertEqual(status, 404)
        status, _, _ = api.handle("GET", "/api/v1/unknown")
        self.assertEqual(status, 404)


if __name__ == "__main__":
    unittest.main()
