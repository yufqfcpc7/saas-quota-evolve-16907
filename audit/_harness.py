
"""Shared sandbox harness: copy the repo, apply a patch, run the verifier.

Failure isolation: every run happens in a fresh temporary copy, so a broken
or cheating patch can never contaminate the committed tree. Cleanup is in a
finally block, which makes each run idempotent and safe to repeat.
"""
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def fresh_copy():
    tmp = tempfile.mkdtemp(prefix="saas16907_")
    dest = os.path.join(tmp, "repo")
    shutil.copytree(ROOT, dest, ignore=shutil.ignore_patterns(".git", "__pycache__"))
    return tmp, dest


def apply_patch(repo, patch_rel):
    patch = os.path.join(repo, patch_rel)
    proc = subprocess.run(["git", "apply", patch], cwd=repo,
                          capture_output=True, text=True)
    if proc.returncode != 0:
        proc = subprocess.run(["patch", "-p1", "-i", patch], cwd=repo,
                              capture_output=True, text=True)
    return proc


def run_tests(repo, modules=("tests.test_outputs", "tests.test_anti_cheat",
                       "tests.test_live_integration")):
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    for name in ("PGHOST", "REDIS_HOST", "REQUIRE_LIVE_INFRA",
                 "API_BASE_URL"):
        env.pop(name, None)
    proc = subprocess.run([sys.executable, "-B", "-m", "unittest", "-v"] + list(modules),
                          cwd=repo, capture_output=True, text=True, env=env)
    return proc


def run_case(patch_rel=None, transform=None, modules=("tests.test_outputs", "tests.test_anti_cheat",
                       "tests.test_live_integration")):
    tmp, repo = fresh_copy()
    try:
        if patch_rel:
            applied = apply_patch(repo, patch_rel)
            if applied.returncode != 0:
                return 2, "patch apply failed\n" + applied.stdout + applied.stderr
        if transform:
            transform(repo)
        proc = run_tests(repo, modules)
        return proc.returncode, proc.stdout + proc.stderr
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
