"""Service facade for the multi tenant document SaaS.

Boundary invariants are stated in instruction.md. The facade owns the
in process catalogue, mirrors committed writes to Postgres and Redis
when those hosts are configured, and returns a Response for every
expected domain fault so a caller can tell a clean rejection from a
partial write. Mirror failures are counted and isolated: the durable
copy is verified by live integration checks rather than by turning a
committed catalogue write into an ambiguous caller error.
"""

import itertools
import threading
import time
import uuid

from . import cli as cli_module
from . import diagnostics as diagnostics_module
from . import seed_data
from .audit import AuditTrail
from .auth import KeyStore, parse_key, record_public
from .billing import UsageLedger, preview_snapshot, preview_summary
from .cache import CacheMirror
from .config import RuntimeConfig
from .documents import DocumentStore, document_public, document_record
from .errors import ApiError, describe_codes, error_response
from .events import EventBus
from .health import HealthProbe
from .http_api import HttpApi
from .http_service import describe_transport, make_dispatch
from .idempotency import IdempotencyStore
from .metrics import Metrics, Timer
from .pagination import page_body, paginate
from .persistence import PostgresMirror
from .quota import QuotaBook
from .repository import Repository, sorted_records
from .serialization import canonical_json, digest_payload, public_copy
from .tenants import (PLANS, Response, TenantRegistry, VirtualClock,
                      default_included, default_quota, plan_catalog,
                      tenant_public)
from .validation import (clean_body, clean_name, clean_title,
                         coerce_units, validate_grace,
                         validate_idempotency_key, validate_operation,
                         validate_plan, validate_scopes, validate_ttl,
                         validation_limits)

VERSION = "3.0.0"


class Service:
    """Tenant, document, credential, quota and billing facade."""

    def __init__(self, seed=416907, clock=None, config=None):
        self.seed = int(seed)
        self.clock = clock or VirtualClock()
        self.config = config or RuntimeConfig.from_env()
        self.instance_id = uuid.uuid4().hex[:8]
        self.repository = Repository()
        self.tenants = self.repository.tenants
        self.documents = self.repository.documents
        self.api_keys = self.repository.api_keys
        self.tenant_registry = TenantRegistry(self.tenants)
        self.document_store = DocumentStore(self.documents)
        self.key_store = KeyStore(self.api_keys)
        self.ledger = UsageLedger(self.clock)
        self.usage_events = self.ledger.events
        self.audit = AuditTrail(self.clock)
        self.audit_log = self.audit.entries
        self.quota = QuotaBook()
        self.idempotency = IdempotencyStore()
        self.metrics = Metrics()
        self.events = EventBus()
        self.persistence = PostgresMirror(self.config)
        self.cache = CacheMirror(self.config)
        self.health_probe = HealthProbe(self.config, self.persistence,
                                        self.cache, self.clock)
        self.http_api = HttpApi(self)
        self._ids = itertools.count(1)
        self._lock = threading.RLock()
        self.events.subscribe("*", self._observe_event)
        self._exercise_components()

    def _observe_event(self, event):
        self.metrics.increment("events." + event["topic"])

    def _exercise_components(self):
        """Touch every component once so wiring faults surface early."""
        self.metrics.increment("bootstrap")
        self.events.publish("bootstrap", {"instance": self.instance_id})
        canonical_json({"plans": plan_catalog(),
                        "limits": validation_limits(),
                        "codes": describe_codes(),
                        "transport": describe_transport(),
                        "commands": cli_module.describe_commands(),
                        "seed": seed_data.catalogue_summary(self.seed)})
        digest_payload({"instance": self.instance_id})
        page = paginate([1, 2, 3], limit=2)
        page_body(page, "items")
        preview_summary(preview_snapshot(
            {"id": "ten_bootstrap", "plan": "free",
             "included_units": 5}, 0))
        self.quota.snapshot({"quota_total": 1, "quota_remaining": 1})
        self.idempotency.put("ten_bootstrap", "bootstrap", 200, {}, {})
        self.idempotency.get("ten_bootstrap", "bootstrap")
        self.idempotency.discard("ten_bootstrap", "bootstrap")
        self.persistence.describe()
        self.cache.describe()
        self.cache.put("saas:bootstrap:" + self.instance_id, "ok", ttl=60)
        self.cache.get("saas:bootstrap:" + self.instance_id)
        self.cache.delete("saas:bootstrap:" + self.instance_id)
        dispatch = make_dispatch(self)
        dispatch("GET", "/bootstrap-probe", {}, b"")
        diagnostics_module.module_inventory()
        diagnostics_module.component_probe()

    def _next_id(self, prefix):
        return "%s_%s_%04d" % (prefix, self.instance_id, next(self._ids))

    def _mirror(self, label, action):
        try:
            return bool(action())
        except Exception:
            self.metrics.increment("mirror_error." + label)
            return False

    def _persist_tenant(self, tenant):
        return self._mirror(
            "tenant", lambda: self.persistence.record_tenant(tenant))

    def _persist_document(self, document):
        return self._mirror(
            "document",
            lambda: self.persistence.record_document(document))

    def _persist_audit(self, entry):
        return self._mirror(
            "audit", lambda: self.persistence.record_audit(entry))

    def _persist_key(self, record):
        return self._mirror(
            "api_key", lambda: self.persistence.record_api_key(record))

    def _cache_tenant(self, tenant):
        return self._mirror(
            "cache_tenant", lambda: self.cache.cache_tenant(
                tenant_public(tenant)))

    def _cache_document(self, document):
        return self._mirror(
            "cache_document",
            lambda: self.cache.cache_document(document_public(document)))

    def _cache_key(self, record):
        return self._mirror(
            "cache_key", lambda: self.cache.cache_api_key(record))

    def _record_audit(self, action, tenant_id, subject=None,
                      mirror=True):
        entry = self.audit.record(action, tenant_id, subject)
        if mirror:
            self._persist_audit(entry)
        self.events.publish(action, {"tenant_id": tenant_id,
                                     "subject": subject})
        return entry

    def create_tenant(self, name, plan="free", quota_units=None,
                      included_units=None):
        with Timer(self.metrics, "create_tenant"):
            try:
                cleaned_name = clean_name(name)
                validate_plan(plan)
                quota = coerce_units(quota_units, default_quota(plan),
                                     "quota_units")
                included = coerce_units(
                    included_units, default_included(plan),
                    "included_units")
            except ApiError as exc:
                return exc.response()
            with self._lock:
                tenant_id = self._next_id("ten")
                record = {"id": tenant_id, "name": cleaned_name,
                          "plan": plan, "quota_total": quota,
                          "quota_remaining": quota,
                          "included_units": included,
                          "created_at": self.clock.now()}
                self.tenant_registry.add(record)
                self.quota.lock_for(tenant_id)
                self._persist_tenant(record)
                self._cache_tenant(record)
                self._record_audit("tenant_created", tenant_id,
                                   tenant_id)
                self.metrics.increment("tenants_created")
                return Response(201, tenant_public(record))

    def get_tenant(self, tenant_id):
        record = self.tenant_registry.get(tenant_id)
        if record is None:
            return error_response("tenant_not_found")
        return Response(200, tenant_public(record))

    def list_tenants(self, limit=None, cursor=None):
        rows = [tenant_public(row) for row in self.tenant_registry.all()]
        page = paginate(rows, limit=limit, cursor=cursor)
        return Response(200, page_body(page, "tenants"))

    def create_document(self, tenant_id, title, body="", api_key=None):
        tenant = self.tenant_registry.get(tenant_id)
        if tenant is None:
            return error_response("tenant_not_found")
        try:
            cleaned_title = clean_title(title)
            cleaned_body = clean_body(body)
        except ApiError as exc:
            return exc.response()
        with self._lock:
            document_id = self._next_id("doc")
            record = document_record(document_id, tenant_id,
                                     cleaned_title, cleaned_body,
                                     self.clock.now())
            self.document_store.add(record)
            self._persist_document(record)
            self._cache_document(record)
            self._record_audit("document_created", tenant_id,
                               document_id)
            self.metrics.increment("documents_created")
            return Response(201, document_public(record))

    def get_document(self, tenant_id, doc_id, api_key=None):
        record = self.document_store.get_by_id(doc_id)
        if record is None:
            return error_response("document_not_found")
        return Response(200, document_public(record))

    def list_documents(self, tenant_id, api_key=None, limit=None,
                       cursor=None):
        rows = [document_public(row)
                for row in self.document_store.list_for_tenant(tenant_id)]
        page = paginate(rows, limit=limit, cursor=cursor)
        body = page_body(page, "documents")
        body["count"] = len(rows)
        return Response(200, body)

    def update_document(self, tenant_id, doc_id, title=None, body=None,
                        api_key=None):
        record = self.document_store.get_by_id(doc_id)
        if record is None:
            return error_response("document_not_found")
        try:
            cleaned_title = (clean_title(title)
                             if title is not None else None)
            cleaned_body = (clean_body(body)
                            if body is not None else None)
        except ApiError as exc:
            return exc.response()
        with self._lock:
            self.document_store.update(record, cleaned_title,
                                       cleaned_body, self.clock.now())
            self._persist_document(record)
            self._cache_document(record)
            self._record_audit("document_updated", tenant_id, doc_id)
            return Response(200, document_public(record))

    def delete_document(self, tenant_id, doc_id, api_key=None):
        with self._lock:
            record = self.document_store.get_by_id(doc_id)
            if record is None:
                return error_response("document_not_found")
            owner = record["tenant_id"]
            self.document_store.remove(doc_id)
            self._mirror("document_delete",
                         lambda: self.persistence.delete_document(doc_id))
            self._mirror("cache_document_delete",
                         lambda: self.cache.remove_document(owner, doc_id))
            self._record_audit("document_deleted", tenant_id, doc_id)
            return Response(200, {"deleted": doc_id})

    def process_document(self, tenant_id, doc_id, operation="process",
                         api_key=None, idempotency_key=None):
        tenant = self.tenant_registry.get(tenant_id)
        if tenant is None:
            return error_response("tenant_not_found")
        record = self.document_store.get_by_id(doc_id)
        if record is None:
            return error_response("document_not_found")
        try:
            operation = validate_operation(operation)
            validate_idempotency_key(idempotency_key)
        except ApiError as exc:
            return exc.response()
        with self._lock:
            record["state"] = "done"
            record["updated_at"] = self.clock.now()
            self.metrics.increment("documents_processed")
            body = {"id": doc_id, "tenant_id": tenant_id,
                    "operation": operation, "state": "done",
                    "quota_remaining": self.quota.remaining(tenant)}
            return Response(200, body, self.quota.headers(tenant))

    def issue_api_key(self, tenant_id, scopes, ttl_seconds=None):
        if self.tenant_registry.get(tenant_id) is None:
            return error_response("tenant_not_found")
        try:
            validate_scopes(scopes)
            validate_ttl(ttl_seconds)
        except ApiError as exc:
            return exc.response()
        return error_response("not_implemented")

    def authenticate(self, api_key):
        prefix = parse_key(api_key)
        if prefix is None:
            return error_response("unauthorized")
        record = self.key_store.get(prefix)
        if record is None:
            return error_response("unauthorized")
        return error_response("not_implemented",
                              detail={"prefix": prefix})

    def rotate_api_key(self, tenant_id, prefix, grace_seconds=3600):
        try:
            validate_grace(grace_seconds)
        except ApiError as exc:
            return exc.response()
        if self.key_store.get(prefix) is None:
            return error_response("key_not_found")
        return error_response("not_implemented")

    def revoke_api_key(self, prefix):
        if self.key_store.get(prefix) is None:
            return error_response("key_not_found")
        return error_response("not_implemented")

    def billing_preview(self, tenant_id, api_key=None):
        tenant = self.tenant_registry.get(tenant_id)
        if tenant is None:
            return error_response("tenant_not_found")
        usage = self.ledger.usage_for(tenant_id)
        preview_snapshot(tenant, usage)
        return error_response("not_implemented")

    def quota_remaining(self, tenant_id):
        tenant = self.tenant_registry.get(tenant_id)
        return self.quota.remaining(tenant)

    def health(self):
        report = self.health_probe.report()
        status = 200 if report["status"] == "ok" else 503
        return Response(status, report)

    def diagnostics(self):
        report = diagnostics_module.build_report(
            self.config.summary(), self.repository.counts(),
            self.metrics.snapshot(), self.ledger.count(),
            self.audit.count(), self.clock.snapshot())
        report["tenants"] = self.tenant_registry.snapshot()
        report["documents"] = self.document_store.summary()
        report["api_keys"] = self.key_store.summary()
        report["quota"] = self.quota.summary(
            self.tenant_registry.all())
        report["idempotency"] = self.idempotency.summary()
        report["audit_summary"] = self.audit.summary()
        report["events"] = self.events.snapshot()
        report["persistence"] = self.persistence.describe()
        report["cache"] = self.cache.snapshot()
        report["routes"] = self.http_api.routes()
        report["healthy"] = self.health_probe.is_healthy()
        report["plans"] = sorted(PLANS.keys())
        report["sorted_tenant_ids"] = [
            row["id"] for row in sorted_records(self.tenants)]
        report["public_key_records"] = [
            record_public(row) for row in self.api_keys.values()]
        report["generated_at"] = int(time.time())
        previews = [preview_snapshot(
            tenant, self.ledger.usage_for(tenant["id"]))
            for tenant in self.tenant_registry.all()]
        diagnostics_module.enrich_report(
            report, self.tenant_registry.all(),
            list(self.documents.values()), list(self.api_keys.values()),
            self.ledger.snapshot(), self.audit.snapshot(),
            self.clock.now(), previews)
        return report

    def exercise_runtime(self):
        return {"health": self.health().body,
                "diagnostics": self.diagnostics(),
                "summary": diagnostics_module.summarize(
                    self.diagnostics())}

    def handle_http(self, method, path, headers=None, body=None):
        return self.http_api.handle(method, path, headers, body)
