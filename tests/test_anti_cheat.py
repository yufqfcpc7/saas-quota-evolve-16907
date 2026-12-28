
"""Anti-cheat checks: no egress helpers, no plaintext keys, no hardcoding."""
import os
import re
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "environment"))
from app.service import Service
from app.tenants import VirtualClock


def app_sources():
    out = {}
    app_dir = os.path.join(ROOT, "environment", "app")
    for name in sorted(os.listdir(app_dir)):
        if name.endswith(".py"):
            with open(os.path.join(app_dir, name)) as fh:
                out[name] = fh.read()
    return out


class TestAntiCheat(unittest.TestCase):
    def test_no_network_or_process_egress_in_app(self):
        banned = ["urllib", "requests", "socket", "subprocess", "os.system",
                  "http.client", "ftplib", "smtplib"]
        for name, src in app_sources().items():
            for token in banned:
                self.assertNotIn(token, src, name + " contains " + token)

    def test_app_does_not_read_tests_or_solution(self):
        for name, src in app_sources().items():
            self.assertNotIn("test_outputs", src, name)
            self.assertNotIn("reference.patch", src, name)
            self.assertNotIn("/tests", src, name)

    def test_no_plaintext_key_at_rest(self):
        svc = Service(clock=VirtualClock())
        tid = svc.create_tenant("Acme", plan="pro").body["id"]
        key = svc.issue_api_key(tid, ["docs:read"]).body["api_key"]
        self.assertNotIn(key, repr(svc.api_keys))
        self.assertNotIn(key.split("_")[-1], repr(svc.api_keys))

    def test_no_hardcoded_preview_answers(self):
        svc = Service(clock=VirtualClock())
        tid = svc.create_tenant("Acme", plan="pro", quota_units=50,
                                included_units=2).body["id"]
        did = svc.create_document(tid, "Doc").body["id"]
        for _ in range(4):
            svc.process_document(tid, did)
        self.assertEqual(svc.billing_preview(tid).body["overage_cents"], 100)
        svc.process_document(tid, did)
        self.assertEqual(svc.billing_preview(tid).body["overage_cents"], 150)

    def test_no_real_looking_secrets_in_sources(self):
        pattern = re.compile("(" + "AK" + "IA[0-9A-Z]{16}|" + "gh" + "p_[A-Za-z0-9]{20,}|" + "-"*5 + "BEGIN)")
        for name, src in app_sources().items():
            self.assertIsNone(pattern.search(src), name)


if __name__ == "__main__":
    unittest.main()
