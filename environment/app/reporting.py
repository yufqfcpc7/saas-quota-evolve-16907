"""Operator facing summaries derived from catalogue counts.

Reports are pure functions over plain dictionaries. They never read a
record body, a credential digest or a secret, so a report can be
printed by an exercise command or attached to a health reply safely.
Each section answers one operational question in a stable shape.
"""


def tenant_section(counts, plan_counts=None):
    total = int(counts.get("tenants", 0))
    plans = dict(plan_counts or {})
    paid = int(plans.get("pro", 0)) + int(plans.get("enterprise", 0))
    return {"tenants": total, "paid_tenants": paid,
            "free_tenants": int(plans.get("free", 0)),
            "plans": {name: int(plans.get(name, 0))
                      for name in ("free", "pro", "enterprise")}}


def document_section(counts, states=None):
    total = int(counts.get("documents", 0))
    state_counts = dict(states or {})
    done = int(state_counts.get("done", 0))
    created = int(state_counts.get("created", 0))
    ratio = round(done / total, 4) if total else 0.0
    return {"documents": total, "done": done, "created": created,
            "done_ratio": ratio}


def credential_section(counts, revoked=0):
    total = int(counts.get("api_keys", 0))
    revoked_count = int(revoked)
    active = max(0, total - revoked_count)
    return {"api_keys": total, "active_keys": active,
            "revoked_keys": revoked_count}


def ledger_section(usage_events, audit_entries):
    usage = int(usage_events)
    audit = int(audit_entries)
    return {"usage_events": usage, "audit_entries": audit,
            "audit_per_usage": round(audit / usage, 4) if usage else 0.0}


def quota_section(remaining_total, tenant_count):
    remaining = int(remaining_total)
    tenants = int(tenant_count)
    average = round(remaining / tenants, 4) if tenants else 0.0
    return {"quota_remaining_total": remaining,
            "quota_remaining_average": average}


def mirror_section(persistence, cache):
    return {
        "database_configured": bool(persistence.get("configured")),
        "cache_configured": bool(cache.get("configured")),
        "database_driver": persistence.get("driver"),
        "cache_client": cache.get("client"),
    }


def combined_report(counts, usage_events, audit_entries,
                    plan_counts=None, document_states=None,
                    revoked_keys=0, quota_remaining_total=0,
                    persistence=None, cache=None):
    return {
        "tenants": tenant_section(counts, plan_counts),
        "documents": document_section(counts, document_states),
        "credentials": credential_section(counts, revoked_keys),
        "ledger": ledger_section(usage_events, audit_entries),
        "quota": quota_section(quota_remaining_total,
                               counts.get("tenants", 0)),
        "mirrors": mirror_section(persistence or {}, cache or {}),
    }


def headline(report):
    tenants = report["tenants"]["tenants"]
    documents = report["documents"]["documents"]
    usage = report["ledger"]["usage_events"]
    return ("tenants=%d documents=%d usage_events=%d" %
            (tenants, documents, usage))


def operation_mix(events):
    counts = {"process": 0, "ocr": 0, "export": 0}
    for event in events:
        name = event.get("operation")
        if name in counts:
            counts[name] += int(event.get("units", 1))
    total = sum(counts.values())
    shares = {}
    for name, value in counts.items():
        shares[name] = round(value / total, 4) if total else 0.0
    return {"counts": counts, "shares": shares, "total_units": total}


def audit_action_mix(entries):
    counts = {}
    tenants = set()
    for entry in entries:
        action = entry.get("action", "unknown")
        counts[action] = counts.get(action, 0) + 1
        if entry.get("tenant_id"):
            tenants.add(entry["tenant_id"])
    ordered = dict(sorted(counts.items()))
    return {"by_action": ordered, "tenants_seen": len(tenants),
            "entries": len(entries)}


def scope_mix(records):
    counts = {"docs:read": 0, "docs:write": 0, "billing:read": 0}
    revoked = 0
    expiring = 0
    for record in records:
        for scope in record.get("scopes", []):
            if scope in counts:
                counts[scope] += 1
        if record.get("revoked"):
            revoked += 1
        if record.get("expires_at") is not None:
            expiring += 1
    return {"scopes": counts, "revoked": revoked,
            "with_expiry": expiring, "keys": len(records)}


def tenant_cohorts(tenants):
    cohorts = {"exhausted": 0, "low": 0, "healthy": 0}
    included_total = 0
    quota_total = 0
    for tenant in tenants:
        remaining = int(tenant.get("quota_remaining", 0))
        total = int(tenant.get("quota_total", 0))
        included_total += int(tenant.get("included_units", 0))
        quota_total += total
        if remaining <= 0:
            cohorts["exhausted"] += 1
        elif total and remaining / total <= 0.2:
            cohorts["low"] += 1
        else:
            cohorts["healthy"] += 1
    return {"cohorts": cohorts, "included_units_total": included_total,
            "quota_total": quota_total}


def document_ages(documents, now):
    ages = []
    versions = []
    for document in documents:
        created = int(document.get("created_at", now))
        ages.append(max(0, int(now) - created))
        versions.append(int(document.get("version", 1)))
    if not ages:
        return {"documents": 0, "oldest_age_seconds": 0,
                "mean_version": 0.0}
    return {"documents": len(ages),
            "oldest_age_seconds": max(ages),
            "mean_age_seconds": round(sum(ages) / len(ages), 4),
            "mean_version": round(sum(versions) / len(versions), 4),
            "max_version": max(versions)}


def full_snapshot(tenants, documents, records, events, entries, now):
    counts = {"tenants": len(tenants), "documents": len(documents),
              "api_keys": len(records)}
    plan_counts = {}
    for tenant in tenants:
        plan = tenant.get("plan", "free")
        plan_counts[plan] = plan_counts.get(plan, 0) + 1
    states = {}
    for document in documents:
        state = document.get("state", "created")
        states[state] = states.get(state, 0) + 1
    report = combined_report(
        counts, len(events), len(entries), plan_counts=plan_counts,
        document_states=states,
        revoked_keys=sum(1 for row in records if row.get("revoked")),
        quota_remaining_total=sum(
            int(row.get("quota_remaining", 0)) for row in tenants))
    report["operations"] = operation_mix(events)
    report["audit_mix"] = audit_action_mix(entries)
    report["scope_mix"] = scope_mix(records)
    report["cohorts"] = tenant_cohorts(tenants)
    report["document_ages"] = document_ages(documents, now)
    report["headline"] = headline(report)
    return report


def quota_forecast(tenants, events, window_seconds=86400):
    window = max(1, int(window_seconds))
    usage_by_tenant = {}
    for event in events:
        tenant_id = event.get("tenant_id")
        usage_by_tenant[tenant_id] = (
            usage_by_tenant.get(tenant_id, 0)
            + int(event.get("units", 1)))
    forecasts = []
    for tenant in tenants:
        used = usage_by_tenant.get(tenant["id"], 0)
        remaining = int(tenant.get("quota_remaining", 0))
        daily_rate = used * 86400 / window
        days_left = None
        if daily_rate > 0:
            days_left = round(remaining / daily_rate, 4)
        forecasts.append({
            "tenant_id": tenant["id"],
            "plan": tenant.get("plan"),
            "used_in_window": used,
            "quota_remaining": remaining,
            "estimated_days_left": days_left,
        })
    forecasts.sort(key=lambda row: (
        row["estimated_days_left"] is None,
        row["estimated_days_left"] or 0))
    return {"window_seconds": window, "forecasts": forecasts}


def billing_outlook(previews):
    total_cents = 0
    overage_cents = 0
    usage_units = 0
    overage_units = 0
    for preview in previews:
        total_cents += int(preview.get("total_cents", 0))
        overage_cents += int(preview.get("overage_cents", 0))
        usage_units += int(preview.get("usage_units", 0))
        overage_units += int(preview.get("overage_units", 0))
    count = len(previews)
    return {
        "tenants": count,
        "usage_units": usage_units,
        "overage_units": overage_units,
        "overage_cents": overage_cents,
        "total_cents": total_cents,
        "mean_total_cents": round(total_cents / count, 4) if count else 0.0,
    }
