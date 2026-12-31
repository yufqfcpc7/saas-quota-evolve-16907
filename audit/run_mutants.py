"""Semantic mutation testing against the reference implementation.

Each mutant is one small plausible defect injected into a fresh copy
of the reference applied tree. The verifier must kill it with a non
zero exit. Mutants never touch the committed tree, every run is a
throwaway copy deleted afterwards, so reruns are idempotent.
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
DOC = "environment/app/documents.py"
QUOTA = "environment/app/quota.py"

MUTANTS = [
    ("quota_allows_one_extra", QUOTA,
     'if tenant["quota_remaining"] <= 0:',
     'if tenant["quota_remaining"] < 0:'),
    ("quota_never_decrements", QUOTA,
     'tenant["quota_remaining"] -= 1',
     'tenant["quota_remaining"] -= 0'),
    ("quota_decrements_two", QUOTA,
     'tenant["quota_remaining"] -= 1',
     'tenant["quota_remaining"] -= 2'),
    ("remaining_header_off_by_one", SVC,
     'headers = {"X-Quota-Remaining": str(remaining)}',
     'headers = {"X-Quota-Remaining": str(remaining + 1)}'),
    ("exhausted_returns_200", SVC,
     'return Response(429, self.quota.exhausted_body(tenant),',
     'return Response(200, self.quota.exhausted_body(tenant),'),
    ("plan_gate_removed", SVC,
     'if not plan_allows(tenant["plan"], operation):',
     'if False:'),
    ("free_plan_gets_ocr", TEN,
     '"free": {"ocr": False,', '"free": {"ocr": True,'),
    ("isolation_check_removed", DOC,
     'if record is None or record["tenant_id"] != tenant_id:',
     'if record is None:'),
    ("scope_check_removed", AUTH,
     'return required in record.get("scopes", [])',
     'return True'),
    ("key_tenant_check_removed", SVC,
     'if auth.body["tenant_id"] != tenant_id:',
     'if False:'),
    ("plaintext_key_stored", AUTH,
     '"digest": digest_key(plaintext),',
     '"digest": plaintext,'),
    ("weak_digest_md5", AUTH,
     'hashlib.sha256(plaintext.encode("utf-8")).hexdigest()',
     'hashlib.md5(plaintext.encode("utf-8")).hexdigest()'),
    ("digest_compare_removed", SVC,
     'if not digests_match(record["digest"], api_key):',
     'if False:'),
    ("expiry_check_removed", AUTH,
     'if expires_at is not None and now >= expires_at:',
     'if False:'),
    ("expiry_boundary_wrong", AUTH,
     'now >= expires_at', 'now > expires_at'),
    ("rotation_grace_ignored", AUTH,
     'if grace_until is not None and now > grace_until:',
     'if False:'),
    ("grace_boundary_wrong", AUTH,
     'now > grace_until', 'now >= grace_until'),
    ("revoke_is_noop", SVC,
     'record["revoked"] = True', 'record["revoked"] = False'),
    ("idempotency_removed", SVC,
     'if idempotency_key is not None:\n                replay =',
     'if False:\n                replay ='),
    ("ledger_append_removed", SVC,
     'event = self.ledger.append(tenant_id, doc_id, operation)',
     'event = {"seq": 1, "tenant_id": tenant_id, '
     '"document_id": doc_id, "operation": operation, "units": 1, '
     '"ts": 0}'),
    ("ledger_counts_double", BILL,
     '"units": 1,', '"units": 2,'),
    ("tier1_price_wrong", BILL,
     'return first * 50 + second * 30 + rest * 10',
     'return first * 40 + second * 30 + rest * 10'),
    ("tier2_price_wrong", BILL,
     'return first * 50 + second * 30 + rest * 10',
     'return first * 50 + second * 20 + rest * 10'),
    ("tier3_price_wrong", BILL,
     'return first * 50 + second * 30 + rest * 10',
     'return first * 50 + second * 30 + rest * 5'),
    ("tier_boundary_wrong", BILL,
     'first = min(remaining, 10)', 'first = min(remaining, 5)'),
    ("second_tier_boundary_wrong", BILL,
     'second = min(remaining, 40)', 'second = min(remaining, 20)'),
    ("included_units_ignored", BILL,
     'return max(0, int(usage) - int(included))',
     'return int(usage)'),
    ("base_price_wrong", TEN,
     '"base_cents": 4900', '"base_cents": 4500'),
    ("delete_is_noop", SVC,
     'self.document_store.remove(doc_id)', 'pass'),
    ("update_is_noop", DOC,
     'record["title"] = title', 'pass'),
    ("clock_never_advances", TEN,
     'self._now += amount', 'self._now += 0'),
    ("audit_process_event_dropped", SVC,
     '"document_processed", tenant_id, doc_id, mirror=False',
     '"document_done", tenant_id, doc_id, mirror=False'),
    ("billing_scope_mapped_to_docs", AUTH,
     '"billing": "billing:read"', '"billing": "docs:read"'),
    ("rotation_grace_never_set", SVC,
     'record["grace_until"] = self.clock.now() + grace',
     'record["grace_until"] = None'),
    ("key_prefix_mode_unchecked", AUTH,
     'parts[1] != "live"', 'parts[1] != "never"'),
    ("ledger_seq_starts_at_zero", BILL,
     '"seq": len(self.events) + 1', '"seq": len(self.events)'),
    ("preview_total_excludes_base", BILL,
     '"total_cents": int(base + overage_cents)',
     '"total_cents": int(overage_cents)'),
    ("denied_header_claims_one_left", SVC,
     '{"X-Quota-Remaining": "0"})', '{"X-Quota-Remaining": "1"})'),
    ("http_process_ignores_operation", HTTP,
     'operation=body.get("operation", "process")',
     'operation="process"'),
    ("http_drops_response_headers", HTTP,
     'return response.status, dict(response.headers), dict(response.body)',
     'return response.status, {}, dict(response.body)'),
]


def make_transform(rel, old, new):
    def transform(repo):
        path = os.path.join(repo, rel)
        with open(path, encoding="utf-8") as handle:
            src = handle.read()
        assert old in src, (rel, old)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(src.replace(old, new, 1))
    return transform


def main():
    started = time.time()
    results = []
    for name, rel, old, new in MUTANTS:
        code, _output = run_case(
            "solution/reference.patch", make_transform(rel, old, new),
            modules=("tests.test_outputs", "tests.test_anti_cheat"))
        killed = code != 0
        results.append({"mutant": name, "file": rel, "killed": killed,
                        "exit_code": code})
        print(name + ": " + ("killed" if killed else "SURVIVED"))
    killed_count = sum(1 for row in results if row["killed"])
    report = {
        "total": len(results),
        "killed": killed_count,
        "kill_rate": round(killed_count / len(results), 4)
        if results else 0,
        "duration_seconds": round(time.time() - started, 2),
        "target": ">=30 mutants, >=95% kill",
        "mutants": results,
    }
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                       "mutation_report.json")
    with open(out, "w", encoding="utf-8") as handle:
        json.dump(report, handle, indent=2, sort_keys=True)
        handle.write("\n")
    print("mutants_killed=%d/%d kill_rate=%.4f duration_seconds=%.2f"
          % (killed_count, len(results), report["kill_rate"],
             report["duration_seconds"]))
    return 0 if len(results) >= 30 and report["kill_rate"] >= 0.95 else 1


if __name__ == "__main__":
    sys.exit(main())
