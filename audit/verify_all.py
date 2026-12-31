
"""Full verification pipeline. Local sandbox mode needs no Docker.

Order matters for rollback safety: each case runs in a throwaway copy,
logs are written only after the case finishes, and SHA256SUMS is
regenerated last so it always describes the tree that was just verified.
"""
import hashlib
import json
import os
import re
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _harness import ROOT, run_case

AUDIT = os.path.join(ROOT, "audit")


def write_log(name, code, output):
    with open(os.path.join(AUDIT, name), "w") as fh:
        fh.write("exit_code=%d\n" % code)
        fh.write(output)
        if not output.endswith("\n"):
            fh.write("\n")


def run_script(rel, args=()):
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    for name in ("PGHOST", "REDIS_HOST", "REQUIRE_LIVE_INFRA",
                 "API_BASE_URL"):
        env.pop(name, None)
    proc = subprocess.run(
        [sys.executable, "-B", os.path.join(ROOT, rel)] + list(args),
        cwd=ROOT, capture_output=True, text=True, env=env)
    return proc.returncode, proc.stdout + proc.stderr


def seed_repro():
    lines = []
    for i in (1, 2):
        proc = subprocess.run([sys.executable, "-B", "fixtures/seed_saas.py"],
                              cwd=ROOT, capture_output=True, text=True)
        assert proc.returncode == 0, proc.stderr
        lines.append("run%d %s" % (i, proc.stdout.strip()))
    digests = [json.loads(ln.split(" ", 1)[1])["sha256"] for ln in lines]
    lines.append("identical=%s" % str(digests[0] == digests[1]).lower())
    write_log("repro_hashes.txt", 0, "\n".join(lines) + "\n")
    return digests[0] == digests[1]


def spdx_inventory():
    inventory = {
        "version": "3.0.0",
        "own_code": {"name": "saas-quota-evolve-16907",
                     "license": "MIT",
                     "origin": "original work for this task"},
        "direct_dependencies": [
            {"name": "pg8000", "version": "1.31.2",
             "license": "BSD-3-Clause"},
            {"name": "redis", "version": "5.2.1", "license": "MIT"},
        ],
        "transitive_dependencies": [
            {"name": "scramp", "version": "1.4.5",
             "license": "BSD-3-Clause"},
            {"name": "asn1crypto", "version": "1.5.1",
             "license": "MIT"},
            {"name": "async-timeout", "version": "4.0.3",
             "license": "Apache-2.0"},
        ],
        "copyleft_present": False,
        "images": ["python:3.12-slim", "postgres:16.4-alpine",
                   "redis:7.2.4-alpine"],
        "runtime": [{"name": "Python standard library",
                     "license": "PSF-2.0"}],
    }
    with open(os.path.join(AUDIT, "spdx_inventory.json"), "w") as fh:
        json.dump(inventory, fh, indent=2, sort_keys=True)
        fh.write(chr(10))
    return True

def compliance_scan():
    code, out = run_script("audit/compliance_scan.py",
                           ("--out-dir", AUDIT))
    print(out.strip())
    return code == 0

def sha256sums():
    entries = []
    for base, dirs, files in os.walk(ROOT):
        dirs[:] = [d for d in dirs if d not in (".git", "__pycache__")]
        for name in files:
            path = os.path.join(base, name)
            rel = os.path.relpath(path, ROOT)
            if rel == "audit/SHA256SUMS":
                continue
            digest = hashlib.sha256(open(path, "rb").read()).hexdigest()
            entries.append("%s  %s" % (digest, rel))
    entries.sort(key=lambda ln: ln.split("  ", 1)[1])
    with open(os.path.join(AUDIT, "SHA256SUMS"), "w") as fh:
        fh.write("\n".join(entries) + "\n")
    proc = subprocess.run(["sha256sum", "-c", "audit/SHA256SUMS"],
                          cwd=ROOT, capture_output=True, text=True)
    ok_lines = [ln for ln in proc.stdout.splitlines() if ln.endswith(": OK")]
    print("sha256sum_check exit=%d ok_files=%d" % (proc.returncode, len(ok_lines)))
    return proc.returncode == 0


def main():
    started = time.time()
    failures = []
    code, out = run_case(None)
    write_log("nop_result.txt", code, out)
    print("nop exit=%d (non-zero required)" % code)
    if code == 0:
        failures.append("nop unexpectedly passed")
    code, out = run_case("solution/reference.patch")
    write_log("oracle_result.txt", code, out)
    print("oracle exit=%d" % code)
    if code != 0:
        failures.append("oracle failed")
    code, out = run_case("solution/alt_impl.patch")
    write_log("alt_impl_result.txt", code, out)
    print("alt_impl exit=%d" % code)
    if code != 0:
        failures.append("alt_impl failed")
    for rel, log in (("audit/run_negative_controls.py", "negative_controls.txt"),
                     ("audit/run_mutants.py", "mutants_result.txt"),
                     ("audit/verify_milestones.py", "milestones_result.txt")):
        code, out = run_script(rel)
        write_log(log, code, out)
        print(rel + " exit=%d" % code)
        if code != 0:
            failures.append(rel)
    if not seed_repro():
        failures.append("seed repro")
    spdx_inventory()
    if not compliance_scan():
        failures.append("compliance scan")
    if not sha256sums():
        failures.append("sha256sums")
    print("verify_all duration_seconds=%.2f failures=%s"
          % (time.time() - started, failures if failures else "none"))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
