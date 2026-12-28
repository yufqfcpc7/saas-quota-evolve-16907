
"""Validate the milestone DAG and replay each checkpoint.

Replay is behavioral: M1 checks the committed V1 baseline CRUD, M2 to M4
apply the reference patch in a throwaway copy and probe the capability
that milestone adds. Trace timestamps must be monotonic.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _harness import ROOT, fresh_copy, apply_patch
import shutil
import subprocess


def load_json(rel):
    with open(os.path.join(ROOT, rel)) as fh:
        return json.load(fh)


def check_dag():
    dag = load_json("milestones/DAG.json")
    nodes = {n["id"]: n for n in dag["nodes"]}
    assert set(nodes) == {"m1", "m2", "m3", "m4"}, nodes.keys()
    # Kahn topological check for cycles.
    indegree = {k: 0 for k in nodes}
    edges = {}
    for edge in dag["edges"]:
        edges.setdefault(edge["from"], []).append(edge["to"])
        indegree[edge["to"]] += 1
    queue = [k for k, v in indegree.items() if v == 0]
    seen = 0
    while queue:
        node = queue.pop()
        seen += 1
        for nxt in edges.get(node, []):
            indegree[nxt] -= 1
            if indegree[nxt] == 0:
                queue.append(nxt)
    assert seen == len(nodes), "DAG has a cycle"
    for mid in ("m1", "m2", "m3", "m4"):
        state = load_json("checkpoints/%s/state.json" % mid)
        assert state["milestone"] == mid
        assert os.path.exists(os.path.join(ROOT, "checkpoints", mid, "README.md"))
    return sorted(nodes)


def check_trace():
    rows = []
    with open(os.path.join(ROOT, "milestones", "trace.jsonl")) as fh:
        for line in fh:
            if line.strip():
                rows.append(json.loads(line))
    assert len(rows) >= 4
    stamps = [r["ts"] for r in rows]
    assert stamps == sorted(stamps), "trace timestamps not monotonic"
    for r in rows:
        assert r["duration_seconds"] >= 0
        assert "tokens_estimate" in r and "steps" in r
    return len(rows)


PROBES = {
    "m1": "from app.service import Service; s=Service(); t=s.create_tenant('A',plan='pro').body['id']; d=s.create_document(t,'T').body['id']; assert s.get_document(t,d).status==200; print('m1 ok')",
    "m2": "from app.service import Service; s=Service(); t=s.create_tenant('A',plan='free',quota_units=1).body['id']; d=s.create_document(t,'T').body['id']; assert s.process_document(t,d,operation='ocr').status==403; assert s.process_document(t,d).status==200; assert s.process_document(t,d).status==429; print('m2 ok')",
    "m3": "from app.service import Service; s=Service(); t=s.create_tenant('A',plan='pro').body['id']; k=s.issue_api_key(t,['docs:read']); assert k.status==201 and s.authenticate(k.body['api_key']).status==200; r=s.rotate_api_key(t,k.body['prefix'],grace_seconds=10); assert r.status==201; print('m3 ok')",
    "m4": "from app.service import Service; s=Service(); t=s.create_tenant('A',plan='pro',quota_units=50,included_units=5).body['id']; d=s.create_document(t,'T').body['id']; [s.process_document(t,d) for _ in range(17)]; p=s.billing_preview(t).body; assert p['overage_cents']==560 and p['total_cents']==5460, p; print('m4 ok')",
}


def replay():
    outcomes = {}
    for mid, probe in PROBES.items():
        tmp, repo = fresh_copy()
        try:
            if mid != "m1":
                applied = apply_patch(repo, "solution/reference.patch")
                assert applied.returncode == 0, applied.stderr
            env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1",
                       PYTHONPATH=os.path.join(repo, "environment"))
            proc = subprocess.run([sys.executable, "-c", probe], cwd=repo,
                                  capture_output=True, text=True, env=env)
            outcomes[mid] = {"exit_code": proc.returncode,
                             "output": (proc.stdout + proc.stderr).strip()}
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    return outcomes


def main():
    nodes = check_dag()
    trace_rows = check_trace()
    outcomes = replay()
    ok = all(v["exit_code"] == 0 for v in outcomes.values())
    report = {"dag_nodes": nodes, "dag_acyclic": True, "trace_rows": trace_rows,
              "replay": outcomes, "all_replay_passed": ok}
    out = os.path.join(ROOT, "audit", "milestones_report.json")
    with open(out, "w") as fh:
        json.dump(report, fh, indent=2, sort_keys=True)
        fh.write("\n")
    for mid in sorted(outcomes):
        print(mid + ": exit=" + str(outcomes[mid]["exit_code"]) + " " + outcomes[mid]["output"])
    print("dag_acyclic=true trace_rows=%d milestones_ok=%s" % (trace_rows, str(ok).lower()))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
