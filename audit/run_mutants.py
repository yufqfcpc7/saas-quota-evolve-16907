
"""Semantic mutation testing against the reference implementation.

Each mutant is one small, plausible defect injected into a fresh copy of
the reference-applied tree. The verifier must kill it (exit non-zero).
Rollback safety: mutants never touch the committed tree; every run is a
throwaway copy that is deleted afterwards, so reruns are idempotent.
"""
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _harness import run_case

SVC = "environment/app/service.py"
BILL = "environment/app/billing.py"
AUTH = "environment/app/auth.py"
TEN = "environment/app/tenants.py"
HTTP = "environment/app/http_api.py"

MUTANTS = [
    ("quota_allows_one_extra", SVC, 'if tenant["quota_remaining"] <= 0:', 'if tenant["quota_remaining"] < 0:'),
    ("quota_never_decrements", SVC, 'tenant["quota_remaining"] -= 1', 'tenant["quota_remaining"] -= 0'),
    ("quota_decrements_two", SVC, 'tenant["quota_remaining"] -= 1', 'tenant["quota_remaining"] -= 2'),
    ("remaining_header_off_by_one", SVC, '{"X-Quota-Remaining": str(remaining)}', '{"X-Quota-Remaining": str(remaining + 1)}'),
    ("exhausted_returns_200", SVC, 'return Response(429, {"error": "quota_exhausted"},', 'return Response(200, {"error": "quota_exhausted"},'),
    ("plan_gate_removed", SVC, 'if operation in ("ocr", "export") and not PLANS[tenant["plan"]][operation]:', 'if False:'),
    ("plan_gate_returns_200", SVC, 'return Response(403, {"error": "plan_feature_disabled", "feature": operation})', 'return Response(200, {"error": "plan_feature_disabled", "feature": operation})'),
    ("free_plan_gets_ocr", TEN, '"free": {"ocr": False,', '"free": {"ocr": True,'),
    ("isolation_check_removed", SVC, 'if d is None or d["tenant_id"] != tenant_id:', 'if d is None:'),
    ("scope_check_removed", SVC, 'if SCOPE_FOR[need] not in auth.body["scopes"]:', 'if False:'),
    ("key_tenant_check_removed", SVC, 'if auth.body["tenant_id"] != tenant_id:', 'if False:'),
    ("plaintext_key_stored", SVC, '"digest": digest_key(plaintext),', '"digest": plaintext,'),
    ("weak_digest_md5", AUTH, "hashlib.sha256(plaintext.encode", "hashlib.md5(plaintext.encode"),
    ("digest_compare_removed", SVC, 'if not hmac.compare_digest(record["digest"], digest_key(api_key)):', 'if False:'),
    ("expiry_check_removed", SVC, 'if record["expires_at"] is not None and now >= record["expires_at"]:', 'if False:'),
    ("rotation_grace_ignored", SVC, 'if record["grace_until"] is not None and now > record["grace_until"]:', 'if False:'),
    ("revoke_is_noop", SVC, 'record["revoked"] = True', 'record["revoked"] = False'),
    ("idempotency_removed", SVC, 'if idempotency_key is not None and (tenant_id, idempotency_key) in self._idempotent:', 'if False:'),
    ("ledger_append_removed", SVC, "self.ledger.append(tenant_id, doc_id, operation, self.clock.now())", "pass"),
    ("ledger_counts_double", BILL, '"units": 1}', '"units": 2}'),
    ("tier1_price_wrong", BILL, "return first * 50 + second * 30 + rest * 10", "return first * 40 + second * 30 + rest * 10"),
    ("tier2_price_wrong", BILL, "return first * 50 + second * 30 + rest * 10", "return first * 50 + second * 20 + rest * 10"),
    ("tier3_price_wrong", BILL, "return first * 50 + second * 30 + rest * 10", "return first * 50 + second * 30 + rest * 5"),
    ("tier_boundary_wrong", BILL, "first = min(overage_units, 10)", "first = min(overage_units, 5)"),
    ("included_units_ignored", SVC, "overage = max(0, usage - included)", "overage = usage"),
    ("base_price_wrong", TEN, '"base_cents": 4900', '"base_cents": 4500'),
    ("delete_is_noop", SVC, "        del self.documents[doc_id]\n", "        pass\n"),
    ("update_is_noop", SVC, '            d["title"] = title', '            pass'),
    ("clock_never_advances", TEN, "        self._now += seconds", "        self._now += 0"),
    ("audit_process_event_dropped", SVC, 'self.audit.record("document_processed", tenant_id, doc_id)', "pass"),
    ("billing_scope_mapped_to_docs", SVC, '"billing": "billing:read"', '"billing": "docs:read"'),
    ("rotation_grace_never_set", SVC, 'record["grace_until"] = self.clock.now() + grace_seconds', 'record["grace_until"] = None'),
    ("key_prefix_mode_unchecked", AUTH, 'parts[1] != "live"', 'parts[1] != "never"'),
    ("ledger_seq_starts_at_zero", BILL, '"seq": len(self.events) + 1', '"seq": len(self.events)'),
    ("preview_total_excludes_base", SVC, '"total_cents": base + overage_cents', '"total_cents": overage_cents'),
    ("denied_header_claims_one_left", SVC, '{"X-Quota-Remaining": "0"}', '{"X-Quota-Remaining": "1"}'),
    ("http_process_ignores_operation", HTTP, 'operation=body.get("operation", "process")', 'operation="process"'),
    ("http_drops_response_headers", HTTP, "out_headers = dict(resp.headers)", "out_headers = {}"),
]


def make_transform(rel, old, new):
    def transform(repo):
        path = os.path.join(repo, rel)
        src = open(path).read()
        assert old in src, (rel, old)
        open(path, "w").write(src.replace(old, new, 1))
    return transform


def main():
    started = time.time()
    results = []
    for name, rel, old, new in MUTANTS:
        code, _output = run_case("solution/reference.patch",
                                 make_transform(rel, old, new),
                                 modules=("tests.test_outputs", "tests.test_anti_cheat"))
        killed = code != 0
        results.append({"mutant": name, "file": rel, "killed": killed, "exit_code": code})
        print(name + ": " + ("killed" if killed else "SURVIVED"))
    killed_count = sum(1 for r in results if r["killed"])
    report = {
        "total": len(results),
        "killed": killed_count,
        "kill_rate": round(killed_count / len(results), 4) if results else 0,
        "duration_seconds": round(time.time() - started, 2),
        "target": ">=24 mutants, >=85% kill, under 120 seconds",
        "mutants": results,
    }
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "mutation_report.json")
    with open(out, "w") as fh:
        json.dump(report, fh, indent=2, sort_keys=True)
        fh.write("\n")
    print("mutants_killed=%d/%d kill_rate=%.4f duration_seconds=%.2f"
          % (killed_count, len(results), report["kill_rate"], report["duration_seconds"]))
    return 0 if len(results) >= 24 and report["kill_rate"] >= 0.85 else 1


if __name__ == "__main__":
    sys.exit(main())
