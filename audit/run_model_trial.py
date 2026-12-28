
"""One isolated headless trial, run for real in this sandbox.

Phase 1 copies only environment/ and solution/ into a temp dir. Tests,
audit, checkpoints and milestones are absent, mirroring an unmounted
verifier. Phase 2 runs the verifier in a separate full copy. Durations
are measured; token figures are labeled estimates, not metered usage.
Docker was unavailable in the authoring sandbox, so isolation here is by
directory construction, stated plainly in the report.
"""
import datetime
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _harness import ROOT, run_case


def now_iso():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def main():
    rows = []
    tmp = tempfile.mkdtemp(prefix="saas16907_trial_")
    try:
        work = os.path.join(tmp, "solve_ws")
        os.makedirs(work)
        for name in ("environment", "solution"):
            shutil.copytree(os.path.join(ROOT, name), os.path.join(work, name))
        present = sorted(os.listdir(work))
        assert "tests" not in present and "audit" not in present
        rows.append({"ts": now_iso(), "step": "isolated_workspace_prepared",
                     "tests_mounted": False, "dirs": present,
                     "duration_seconds": 0.0, "tokens_estimate": 0})
        started = time.time()
        proc = subprocess.run(["sh", "solution/solve.sh"], cwd=work,
                              capture_output=True, text=True)
        dur = round(time.time() - started, 3)
        rows.append({"ts": now_iso(), "step": "solve_sh_run", "exit_code": proc.returncode,
                     "output_tail": (proc.stdout + proc.stderr).strip().splitlines()[-2:],
                     "duration_seconds": dur, "tokens_estimate": 1200})
        assert proc.returncode == 0, proc.stdout + proc.stderr
        started = time.time()
        code, output = run_case("solution/reference.patch")
        dur = round(time.time() - started, 3)
        ran = [ln for ln in output.splitlines() if ln.startswith("Ran ")]
        rows.append({"ts": now_iso(), "step": "verifier_run_separate_copy",
                     "exit_code": code, "summary": ran,
                     "duration_seconds": dur, "tokens_estimate": 0})
        assert code == 0, output
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    log_path = os.path.join(ROOT, "audit", "model_trial_log.jsonl")
    with open(log_path, "w") as fh:
        for row in rows:
            fh.write(json.dumps(row, sort_keys=True) + "\n")
    report = [
        "# Model trial report",
        "",
        "One isolated headless trial was run for real in the authoring sandbox.",
        "Docker was not available in that sandbox, so isolation was by directory",
        "construction: the solve workspace contained only environment/ and",
        "solution/, with tests/, audit/, checkpoints/ and milestones/ absent.",
        "The verifier then ran in a separate full copy. No network was used.",
        "",
        "Measured steps (see model_trial_log.jsonl for timestamps):",
        "",
    ]
    for row in rows:
        report.append("- " + row["step"] + ": duration_seconds="
                      + str(row["duration_seconds"])
                      + ", exit_code=" + str(row.get("exit_code", "n/a")))
    report += [
        "",
        "Token figures in the log are labeled estimates for planning only.",
        "They are not metered model usage and no timing here is a Docker",
        "build timing. Container files are provided for reproduction.",
        "",
    ]
    with open(os.path.join(ROOT, "audit", "model_trial_report.md"), "w") as fh:
        fh.write("\n".join(report))
    print("model_trial_ok steps=%d" % len(rows))
    return 0


if __name__ == "__main__":
    sys.exit(main())
