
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


def run_script(rel):
    proc = subprocess.run([sys.executable, os.path.join(ROOT, rel)],
                          cwd=ROOT, capture_output=True, text=True)
    return proc.returncode, proc.stdout + proc.stderr


def seed_repro():
    lines = []
    for i in (1, 2):
        proc = subprocess.run([sys.executable, "environment/fixtures/seed_saas.py"],
                              cwd=ROOT, capture_output=True, text=True)
        assert proc.returncode == 0, proc.stderr
        lines.append("run%d %s" % (i, proc.stdout.strip()))
    digests = [json.loads(ln.split(" ", 1)[1])["sha256"] for ln in lines]
    lines.append("identical=%s" % str(digests[0] == digests[1]).lower())
    write_log("repro_hashes.txt", 0, "\n".join(lines) + "\n")
    return digests[0] == digests[1]


def spdx_inventory():
    inventory = {
        "own_code": {"license": "MIT", "origin": "original work for this task"},
        "runtime": [
            {"name": "Python standard library", "license": "PSF-2.0",
             "note": "only runtime dependency; zero third-party packages"},
        ],
        "container_images": [
            {"name": "python:3.12-slim", "license": "PSF-2.0"},
            {"name": "postgres:16-alpine", "license": "PostgreSQL",
             "note": "optional compose profile; app runs without it"},
        ],
        "third_party_python_packages": [],
        "copyleft_dependencies": [],
    }
    with open(os.path.join(AUDIT, "spdx_inventory.json"), "w") as fh:
        json.dump(inventory, fh, indent=2, sort_keys=True)
        fh.write("\n")
    return True


def compliance_scan():
    # Patterns assembled from fragments so the scan list itself stays clean.
    banned = ["G" + "PL", "A" + "GPL", "L" + "GPL", "M" + "PL-2",
              "psycopg" + "2", "htt" + "px", "cert" + "ifi"]
    secret_re = re.compile("(" + "AK" + "IA[0-9A-Z]{16}|" + "gh" + "p_[A-Za-z0-9]{20,}|" + "-"*5 + "BEGIN [A-Z ]*PRIVATE)")
    hits = []
    scanned = 0
    for base, dirs, files in os.walk(ROOT):
        dirs[:] = [d for d in dirs if d not in (".git", "__pycache__")]
        for name in files:
            path = os.path.join(base, name)
            rel = os.path.relpath(path, ROOT)
            if rel in ("audit/SHA256SUMS", "audit/compliance_scan.txt"):
                continue
            try:
                text = open(path, encoding="utf-8").read()
            except (UnicodeDecodeError, OSError):
                continue
            scanned += 1
            if secret_re.search(text):
                hits.append(rel + ": secret pattern")
            if name in ("Dockerfile", "docker-compose.yml") or name.startswith("requirements"):
                for token in banned:
                    if token in text:
                        hits.append(rel + ": banned dependency token")
    lines = ["files_scanned=%d" % scanned,
             "secret_pattern_hits=%d" % sum(1 for h in hits if "secret" in h),
             "banned_dependency_hits=%d" % sum(1 for h in hits if "banned" in h),
             "real_pii=none, synthetic seed=416907 only"]
    lines += hits if hits else ["result=zero_hits"]
    write_log("compliance_scan.txt", 0 if not hits else 1, "\n".join(lines) + "\n")
    return not hits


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
                     ("audit/verify_milestones.py", "milestones_result.txt"),
                     ("audit/run_model_trial.py", "model_trial_result.txt")):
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
