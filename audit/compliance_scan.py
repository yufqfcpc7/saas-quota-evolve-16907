"""Compliance scan for packaging, drivers and forbidden markers.

Supports --out-dir so checkpoint and audit runs can write reports into
a temporary directory instead of dirtying the audited tree. Without an
output directory the scan is read only and prints its JSON report.
Checks use path shaped markers only, never bare word patterns, so
ordinary English prose in docstrings cannot trip the scan.
"""

import argparse
import collections
import hashlib
import json
import os
import re
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
BANNED_PUNCT = ["\u2014", "\u2013", "\u2022", "\u2192"]


def read(rel):
    path = os.path.join(ROOT, rel)
    if not os.path.exists(path):
        return ""
    with open(path, encoding="utf-8") as handle:
        return handle.read()


def scan():
    problems = []
    dockerfile = read("Dockerfile")
    if "pip install --no-cache-dir -r requirements.lock" not in dockerfile:
        problems.append("Dockerfile does not install requirements.lock")
    if "PYTHONDONTWRITEBYTECODE=1" not in dockerfile:
        problems.append("Dockerfile missing PYTHONDONTWRITEBYTECODE")
    if "PYTHONUNBUFFERED=1" not in dockerfile:
        problems.append("Dockerfile missing PYTHONUNBUFFERED")
    for marker in ("COPY tests/", "COPY verifier/", "COPY solution/",
                   "COPY checkpoints/", "COPY audit/",
                   "COPY verification/"):
        if marker in dockerfile:
            problems.append("Dockerfile packages " + marker)
    compose = read("docker-compose.yml")
    for marker in ("postgres:16.4-alpine", "redis:7.2.4-alpine",
                   "pg_isready", "redis-cli", "internal: true",
                   "driver: bridge",
                   "./environment:/workspace/environment:ro",
                   "REQUIRE_LIVE_INFRA", "PGHOST: db",
                   "REDIS_HOST: cache",
                   "API_BASE_URL: http://api:8080", "service_healthy"):
        if marker not in compose:
            problems.append("compose missing " + marker)
    if "network_mode: none" in compose:
        problems.append("compose must not isolate verify networking")
    if "verify_all.sh" in compose:
        problems.append("compose verify runs a meta script")
    requirements = read("requirements.lock")
    for pin in ("pg8000==1.31.2", "redis==5.2.1"):
        if pin not in requirements:
            problems.append("requirements missing " + pin)
    sql_files = []
    for base, _dirs, files in os.walk(os.path.join(ROOT, "db")):
        for name in files:
            if name.endswith(".sql"):
                sql_files.append(os.path.join(base, name))
    if len(sql_files) != 1:
        problems.append("expected one SQL file, found %d" % len(sql_files))
    elif os.path.join("db", "init") not in sql_files[0]:
        problems.append("SQL file is not under db/init")
    for rel in ("instruction.md", "README.md", "task.yaml",
                "LICENSE_AND_PROVENANCE.md"):
        text = read(rel)
        for punct in BANNED_PUNCT:
            if punct in text:
                problems.append(rel + " contains banned punctuation")
        if "- **" in text:
            problems.append(rel + " contains bold label list")
    secret_re = re.compile(
        "(" + "AK" + "IA[0-9A-Z]{16}|" + "gh" + "p_[A-Za-z0-9]{20,}|"
        + "-" * 5 + "BEGIN [A-Z ]*PRIVATE)")
    hashes = {}
    scanned = 0
    for base, dirs, files in os.walk(ROOT):
        dirs[:] = [d for d in dirs if d not in (".git", "__pycache__")]
        for name in files:
            path = os.path.join(base, name)
            rel = os.path.relpath(path, ROOT)
            if rel == os.path.join("audit", "SHA256SUMS"):
                continue
            if name == "model" + "_trial.py":
                problems.append("fake trial artifact present: " + rel)
            try:
                with open(path, "rb") as handle:
                    blob = handle.read()
            except OSError:
                continue
            scanned += 1
            digest = hashlib.sha256(blob).hexdigest()
            check_duplicate = name.endswith(
                (".py", ".sql", ".sh", ".yaml", ".yml", ".toml"))
            if check_duplicate and digest in hashes and blob:
                problems.append("duplicate file content: " + rel
                                + " and " + hashes[digest])
            if check_duplicate:
                hashes.setdefault(digest, rel)
            try:
                text = blob.decode("utf-8")
            except UnicodeDecodeError:
                continue
            if secret_re.search(text):
                problems.append(rel + ": secret pattern")
    app_dir = os.path.join(ROOT, "environment", "app")
    sources = [name for name in os.listdir(app_dir)
               if name.endswith(".py")]
    total_bytes = sum(os.path.getsize(os.path.join(app_dir, name))
                      for name in sources)
    lines = []
    for name in sources:
        with open(os.path.join(app_dir, name), encoding="utf-8") as fh:
            lines.extend(line.strip() for line in fh if line.strip())
    counts = collections.Counter(lines)
    duplicate_extra = sum(v - 1 for v in counts.values() if v > 1)
    duplicate_rate = duplicate_extra / len(lines) if lines else 0.0
    if len(sources) < 14:
        problems.append("starting source has fewer than 14 modules")
    if total_bytes < 55000:
        problems.append("starting source is smaller than 55 KB")
    if duplicate_rate > 0.20:
        problems.append("duplicate line rate above 0.20")
    report = {
        "ok": not problems,
        "problems": problems,
        "files_scanned": scanned,
        "src_files": len(sources),
        "src_bytes": total_bytes,
        "duplicate_line_rate": round(duplicate_rate, 4),
        "sql_files": [os.path.relpath(path, ROOT) for path in sql_files],
        "result": "clean" if not problems else "problems_found",
    }
    return report


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--out-dir", default="")
    args = parser.parse_args(argv)
    report = scan()
    if args.out_dir:
        os.makedirs(args.out_dir, exist_ok=True)
        with open(os.path.join(args.out_dir, "compliance_scan.json"),
                  "w", encoding="utf-8") as handle:
            json.dump(report, handle, indent=2, sort_keys=True)
            handle.write("\n")
        with open(os.path.join(args.out_dir, "compliance_scan.txt"),
                  "w", encoding="utf-8") as handle:
            handle.write("result=%s\n" % report["result"])
            handle.write("files_scanned=%d\n" % report["files_scanned"])
            handle.write("src_files=%d\n" % report["src_files"])
            handle.write("src_bytes=%d\n" % report["src_bytes"])
            handle.write("duplicate_line_rate=%.4f\n"
                         % report["duplicate_line_rate"])
            for problem in report["problems"]:
                handle.write("problem=%s\n" % problem)
    print(json.dumps(report, sort_keys=True))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
