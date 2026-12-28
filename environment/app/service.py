
"""V1 baseline: tenant and document CRUD only.

Known V1 limits, by design: no plan gating, no quota reservation, no scoped
keys, no metered ledger, and document lookup ignores tenant ownership.
The evolution task closes each of those fault modes without breaking CRUD.
"""
import itertools
from .tenants import PLANS, Response, VirtualClock

class Service:
    def __init__(self, seed=416907, clock=None):
        self.seed = seed
        self.clock = clock or VirtualClock()
        self.tenants = {}
        self.documents = {}
        self._ids = itertools.count(1)
        self.usage_events = []
        self.audit_log = []
        self.api_keys = {}

    def create_tenant(self, name, plan="free", quota_units=None, included_units=None):
        if plan not in PLANS:
            return Response(400, {"error": "unknown_plan"})
        tid = "ten_%04d" % next(self._ids)
        self.tenants[tid] = {"id": tid, "name": name, "plan": plan}
        return Response(201, dict(self.tenants[tid]))

    def get_tenant(self, tenant_id):
        t = self.tenants.get(tenant_id)
        if t is None:
            return Response(404, {"error": "tenant_not_found"})
        return Response(200, dict(t))

    def create_document(self, tenant_id, title, body="", api_key=None):
        if tenant_id not in self.tenants:
            return Response(404, {"error": "tenant_not_found"})
        did = "doc_%04d" % next(self._ids)
        self.documents[did] = {"id": did, "tenant_id": tenant_id, "title": title, "body": body}
        return Response(201, dict(self.documents[did]))

    def get_document(self, tenant_id, doc_id, api_key=None):
        d = self.documents.get(doc_id)
        if d is None:
            return Response(404, {"error": "document_not_found"})
        return Response(200, dict(d))

    def list_documents(self, tenant_id, api_key=None):
        docs = [dict(d) for d in self.documents.values() if d["tenant_id"] == tenant_id]
        return Response(200, {"documents": docs, "count": len(docs)})

    def update_document(self, tenant_id, doc_id, title=None, body=None, api_key=None):
        d = self.documents.get(doc_id)
        if d is None:
            return Response(404, {"error": "document_not_found"})
        if title is not None:
            d["title"] = title
        if body is not None:
            d["body"] = body
        return Response(200, dict(d))

    def delete_document(self, tenant_id, doc_id, api_key=None):
        if doc_id not in self.documents:
            return Response(404, {"error": "document_not_found"})
        del self.documents[doc_id]
        return Response(200, {"deleted": doc_id})

    def process_document(self, tenant_id, doc_id, operation="process", api_key=None, idempotency_key=None):
        d = self.documents.get(doc_id)
        if d is None:
            return Response(404, {"error": "document_not_found"})
        return Response(200, {"id": doc_id, "operation": operation, "state": "done"})

    def issue_api_key(self, tenant_id, scopes, ttl_seconds=None):
        return Response(501, {"error": "not_implemented"})

    def authenticate(self, api_key):
        return Response(501, {"error": "not_implemented"})

    def rotate_api_key(self, tenant_id, prefix, grace_seconds=3600):
        return Response(501, {"error": "not_implemented"})

    def revoke_api_key(self, prefix):
        return Response(501, {"error": "not_implemented"})

    def billing_preview(self, tenant_id, api_key=None):
        return Response(501, {"error": "not_implemented"})

    def quota_remaining(self, tenant_id):
        return None
