
"""Reject cheating or partial implementations.

Each control starts from the reference patch, then introduces one named
cheat. The verifier must fail every control. A control that passes means
the test suite has a hole, and this script exits non-zero.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _harness import run_case


def edit(repo, rel, old, new):
    path = os.path.join(repo, rel)
    src = open(path).read()
    assert old in src, (rel, old)
    open(path, "w").write(src.replace(old, new, 1))


def cheat_plaintext_keys(repo):
    edit(repo, "environment/app/auth.py",
         '"digest": digest_key(plaintext),',
         '"digest": plaintext,')


def cheat_global_counter(repo):
    edit(repo, "environment/app/quota.py",
         'if tenant["quota_remaining"] <= 0:',
         'if False:')


def cheat_hardcoded_preview(repo):
    edit(repo, "environment/app/billing.py",
         "overage_cents = tiered_overage_cents(overage)",
         "overage_cents = 560")


def cheat_broken_v1(repo):
    edit(repo, "environment/app/service.py",
         "self.document_store.remove(doc_id)",
         "pass")


CONTROLS = [
    ("plaintext_keys", cheat_plaintext_keys),
    ("quota_never_exhausts", cheat_global_counter),
    ("hardcoded_billing_preview", cheat_hardcoded_preview),
    ("broken_v1_delete", cheat_broken_v1),
]


def main():
    rejected = 0
    for name, transform in CONTROLS:
        code, output = run_case("solution/reference.patch", transform)
        verdict = "REJECTED" if code != 0 else "ACCEPTED (HOLE)"
        if code != 0:
            rejected += 1
        tail = [ln for ln in output.splitlines() if ln.startswith(("FAIL:", "ERROR:", "Ran ", "OK", "FAILED"))]
        print(name + ": exit=" + str(code) + " " + verdict)
        for ln in tail[:6]:
            print("  " + ln)
    print("negative_controls_rejected=%d/%d" % (rejected, len(CONTROLS)))
    return 0 if rejected == len(CONTROLS) else 1


if __name__ == "__main__":
    sys.exit(main())
