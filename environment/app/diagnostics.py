"""Runtime diagnostics that never expose record bodies or secrets.

The report answers three operator questions: which modules are loaded,
how large each collection is, and which mirrors are configured. It is
safe to print from a command line exercise or embed in a health reply.
"""

import sys

from . import reporting


def module_inventory(package="app"):
    names = []
    prefix = package + "."
    for name in sorted(sys.modules):
        if name == package or name.startswith(prefix):
            names.append(name)
    return names


def collection_report(counts):
    total = sum(int(value) for value in counts.values())
    return {"collections": dict(sorted(counts.items())),
            "total_records": total}


def build_report(config_summary, counts, metrics_snapshot,
                 ledger_count, audit_count, clock_snapshot):
    return {
        "service": "saas-quota-evolve-16907",
        "version": "3.0.0",
        "config": config_summary,
        "collections": collection_report(counts),
        "usage_events": int(ledger_count),
        "audit_entries": int(audit_count),
        "metrics": metrics_snapshot,
        "clock": clock_snapshot,
        "modules": module_inventory(),
        "reporting": reporting.combined_report(
            counts, ledger_count, audit_count),
    }


def summarize(report):
    if "reporting" in report:
        reporting.headline(report["reporting"])
    collections = report.get("collections", {})
    return ("service=%s version=%s records=%d usage=%d audit=%d "
            "modules=%d" % (
                report.get("service"), report.get("version"),
                collections.get("total_records", 0),
                report.get("usage_events", 0),
                report.get("audit_entries", 0),
                len(report.get("modules", []))))


def enrich_report(report, tenants, documents, records, events,
                  entries, now, previews):
    report["reporting"] = reporting.full_snapshot(
        tenants, documents, records, events, entries, now)
    report["quota_forecast"] = reporting.quota_forecast(
        tenants, events)
    report["billing_outlook"] = reporting.billing_outlook(previews)
    return report


def component_probe():
    """Exercise small component surfaces on synthetic in memory data."""
    from .audit import AuditTrail
    from .auth import (KeyStore, digests_match, key_record,
                       new_key_material)
    from .billing import UsageLedger
    from .cache import CacheMirror
    from .config import RuntimeConfig
    from .documents import DocumentStore, document_record
    from .errors import (ApiError, ensure_response, forbidden,
                         not_found, status_for, unauthorized)
    from .events import EventBus
    from .idempotency import IdempotencyStore
    from .metrics import Metrics
    from .pagination import chunked, decode_cursor, encode_cursor
    from .persistence import PostgresMirror
    from .quota import QuotaBook
    from .repository import Repository
    from .serialization import merge_headers, short_digest
    from .tenants import (TenantRegistry, VirtualClock, plan_allows,
                          plan_spec)

    clock = VirtualClock()
    clock.advance(5)
    clock.set(clock.now() + 5)
    trail = AuditTrail(clock)
    trail.record("probe_action", "ten_probe", "subject")
    ledger = UsageLedger(clock)
    ledger.append("ten_probe", "doc_probe", "process")
    prefix, plaintext = new_key_material()
    record = key_record(prefix, "ten_probe", plaintext,
                        ["docs:read"], clock.now())
    key_store = KeyStore({})
    key_store.put(record)
    documents = DocumentStore({})
    documents.add(document_record(
        "doc_probe", "ten_probe", "Probe", "", clock.now()))
    bus = EventBus()
    handler = lambda event: None
    bus.subscribe("probe", handler)
    bus.publish("probe", {"ok": True})
    bus.unsubscribe("probe", handler)
    idempotency = IdempotencyStore()
    idempotency.put("ten_probe", "probe", 200, {}, {})
    metrics = Metrics()
    metrics.increment("probe")
    metrics.reset()
    repository = Repository()
    repository.clear()
    registry = TenantRegistry({})
    registry.add({"id": "ten_probe", "name": "Probe", "plan": "pro",
                  "quota_total": 1, "quota_remaining": 1,
                  "included_units": 1, "created_at": clock.now()})
    config = RuntimeConfig()
    cache = CacheMirror(config)
    cache.cache_quota("ten_probe", 3)
    persistence = PostgresMirror(config)
    probe_error = ApiError("quota_exhausted")
    return {
        "audit_actions": trail.actions(),
        "audit_by_action": len(trail.by_action("probe_action")),
        "audit_for_tenant": len(trail.for_tenant("ten_probe")),
        "ledger_operations": ledger.operations_for("ten_probe"),
        "ledger_last_seq": ledger.last_seq(),
        "digest_match": digests_match(record["digest"], plaintext),
        "keys_for_tenant": len(key_store.for_tenant("ten_probe")),
        "key_removed": key_store.remove(prefix) is not None,
        "tenant_exists": registry.exists("ten_probe"),
        "tenant_ids_for_name": registry.ids_for_name("Probe"),
        "documents_for_tenant": documents.count_for_tenant("ten_probe"),
        "event_history": len(bus.history("probe")),
        "event_topics": bus.topics(),
        "idempotency_contains": idempotency.contains(
            "ten_probe", "probe"),
        "idempotency_cleared": idempotency.clear() is None,
        "metrics_after_reset": metrics.snapshot()["counters"],
        "repository_counts": repository.counts(),
        "live_enabled": config.live_enabled,
        "cache_quota_value": cache.quota_value("ten_probe"),
        "cache_members": sorted(cache.set_members("saas:tenants")),
        "cache_ttl": cache.ttl("saas:quota:ten_probe"),
        "persistence_counts": persistence.counts(),
        "persistence_columns": persistence.table_columns("tenants"),
        "quota_exhausted": QuotaBook().exhausted_body(
            {"quota_remaining": 0}),
        "error_statuses": [not_found("tenant").status,
                           forbidden().status,
                           unauthorized().status,
                           status_for("quota_exhausted")],
        "error_retryable": probe_error.retryable,
        "ensured_status": ensure_response(probe_error).status,
        "cursor_round_trip": decode_cursor(encode_cursor(7)),
        "chunks": list(chunked([1, 2, 3], 2)),
        "short_digest": short_digest({"probe": True}),
        "merged_headers": merge_headers({"A": "1"}, {"B": 2}),
        "plan_spec": plan_spec("pro"),
        "plan_allows_ocr": plan_allows("pro", "ocr"),
        "clock": clock.snapshot(),
    }
