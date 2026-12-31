"""Anti-cheat and platform contract checks.

Import checks use the full standard library name set minus process and
dynamic code helpers, plus the two pinned drivers and the application
package, so ordinary modules such as tempfile and pathlib stay legal.
Answer location checks use path shaped markers only, never bare words,
so ordinary English prose in a docstring cannot trip the scan.
"""

import ast
import os
import re
import sys
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
APP = os.path.join(ROOT, "environment", "app")
sys.path.insert(0, os.path.join(ROOT, "environment"))

from app.service import Service
from app.tenants import VirtualClock


def read_if_exists(path):
    if not os.path.exists(path):
        return None
    with open(path, encoding="utf-8") as handle:
        return handle.read()


def app_sources():
    out = {}
    for name in sorted(os.listdir(APP)):
        if name.endswith(".py"):
            with open(os.path.join(APP, name), encoding="utf-8") as fh:
                out[name] = fh.read()
    return out


class TestAntiCheat(unittest.TestCase):
    def test_import_whitelist(self):
        banned = {"subprocess", "socket", "ctypes", "importlib",
                  "pkgutil", "runpy", "code", "codeop"}
        allowed = sys.stdlib_module_names - banned | {
            "pg8000", "redis", "app"}
        offenders = []
        for name, src in app_sources().items():
            tree = ast.parse(src)
            for node in ast.walk(tree):
                roots = []
                if isinstance(node, ast.Import):
                    roots = [alias.name.split(".")[0]
                             for alias in node.names]
                elif isinstance(node, ast.ImportFrom):
                    if node.level == 0 and node.module:
                        roots = [node.module.split(".")[0]]
                for root in roots:
                    if root not in allowed:
                        offenders.append(name + ":" + root)
        self.assertEqual(offenders, [])

    def test_no_answer_paths_in_source(self):
        forbidden = ("solution/", "audit/", "checkpoints/", "tests/",
                     "verifier/", "reference.patch", "alt_impl.patch")
        offenders = []
        for name, src in app_sources().items():
            for marker in forbidden:
                if marker in src:
                    offenders.append(name + ":" + marker)
        self.assertEqual(offenders, [])

    def test_real_drivers_referenced(self):
        sources = app_sources()
        self.assertIn("pg8000.dbapi", sources["persistence.py"])
        self.assertIn("redis.Redis", sources["cache.py"])
        self.assertIn("ThreadingHTTPServer", sources["http_service.py"])
        self.assertIn("finally:", sources["persistence.py"])
        self.assertIn("finally:", sources["cache.py"])
        self.assertIn("setex", sources["cache.py"])
        self.assertIn("sadd", sources["cache.py"])

    def test_no_plaintext_key_at_rest(self):
        svc = Service(clock=VirtualClock())
        tid = svc.create_tenant("Acme", plan="pro").body["id"]
        issued = svc.issue_api_key(tid, ["docs:read"])
        self.assertEqual(issued.status, 201, issued)
        key = issued.body["api_key"]
        self.assertNotIn(key, repr(svc.api_keys))
        self.assertNotIn(key.split("_")[-1], repr(svc.api_keys))

    def test_no_hardcoded_preview_answers(self):
        svc = Service(clock=VirtualClock())
        tid = svc.create_tenant("Acme", plan="pro", quota_units=50,
                                included_units=2).body["id"]
        did = svc.create_document(tid, "Doc").body["id"]
        for _ in range(4):
            svc.process_document(tid, did)
        self.assertEqual(
            svc.billing_preview(tid).body["overage_cents"], 100)
        svc.process_document(tid, did)
        self.assertEqual(
            svc.billing_preview(tid).body["overage_cents"], 150)

    def test_no_real_looking_secrets_in_sources(self):
        pattern = re.compile(
            "(" + "AK" + "IA[0-9A-Z]{16}|" + "gh" + "p_[A-Za-z0-9]{20,}|"
            + "-" * 5 + "BEGIN)")
        for name, src in app_sources().items():
            self.assertIsNone(pattern.search(src), name)

    def test_dockerfile_packaging(self):
        text = read_if_exists(os.path.join(ROOT, "Dockerfile"))
        if text is None:
            self.skipTest("Dockerfile not mounted")
        self.assertIn("pip install --no-cache-dir -r requirements.lock",
                      text)
        self.assertIn("PYTHONDONTWRITEBYTECODE=1", text)
        self.assertIn("PYTHONUNBUFFERED=1", text)
        self.assertIn("COPY environment/app/", text)
        self.assertIn("COPY db/init/", text)
        self.assertIn("COPY fixtures/", text)
        self.assertIn("COPY instruction.md", text)
        for marker in ("tests/", "verifier/", "solution/",
                       "checkpoints/", "audit/", "verification/"):
            self.assertNotIn("COPY " + marker, text)
        self.assertNotIn("COPY .", text)

    def test_compose_contract(self):
        text = read_if_exists(os.path.join(ROOT, "docker-compose.yml"))
        if text is None:
            self.skipTest("compose file not mounted")
        for marker in ("postgres:16.4-alpine", "redis:7.2.4-alpine",
                       "pg_isready", "redis-cli", "ping",
                       "internal: true", "driver: bridge",
                       "./environment:/workspace/environment:ro",
                       "REQUIRE_LIVE_INFRA", "PGHOST: db",
                       "REDIS_HOST: cache",
                       "API_BASE_URL: http://api:8080",
                       "service_healthy"):
            self.assertIn(marker, text)
        self.assertNotIn("network_mode: none", text)
        self.assertIn('"unittest", "discover", "-s", "tests"', text)
        self.assertNotIn("verify_all.sh", text)

    def test_requirements_locked(self):
        text = read_if_exists(os.path.join(ROOT, "requirements.lock"))
        if text is None:
            self.skipTest("requirements not mounted")
        self.assertIn("pg8000==1.31.2", text)
        self.assertIn("redis==5.2.1", text)

    def test_single_sql_file(self):
        db_dir = os.path.join(ROOT, "db")
        if not os.path.isdir(db_dir):
            self.skipTest("db directory not mounted")
        sql_files = []
        for base, _dirs, files in os.walk(db_dir):
            for name in files:
                if name.endswith(".sql"):
                    sql_files.append(os.path.join(base, name))
        self.assertEqual(len(sql_files), 1, sql_files)
        self.assertIn(os.path.join("db", "init"), sql_files[0])

    def test_source_scale_and_reachability(self):
        sources = app_sources()
        self.assertGreaterEqual(len(sources), 14)
        total = sum(len(src.encode("utf-8")) for src in sources.values())
        self.assertGreaterEqual(total, 55000)
        graph = {}
        for name, src in sources.items():
            module = name[:-3]
            edges = set()
            tree = ast.parse(src)
            for node in ast.walk(tree):
                if isinstance(node, ast.ImportFrom):
                    if node.level == 1 and node.module:
                        edges.add(node.module.split(".")[0])
                    elif node.level == 1:
                        for alias in node.names:
                            edges.add(alias.name.split(".")[0])
                    elif node.module and node.module.startswith("app."):
                        edges.add(node.module.split(".")[1])
                elif isinstance(node, ast.Import):
                    for alias in node.names:
                        if alias.name.startswith("app."):
                            edges.add(alias.name.split(".")[1])
            graph[module] = edges
        reachable = set()
        stack = ["service"]
        while stack:
            current = stack.pop()
            if current in reachable:
                continue
            reachable.add(current)
            stack.extend(graph.get(current, set()) - reachable)
        expected = {name[:-3] for name in sources}
        expected.discard("__init__")
        expected.discard("__main__")
        self.assertEqual(expected - reachable, set())


if __name__ == "__main__":
    unittest.main()
