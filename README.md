# saas-quota-evolve-16907

Harbor task environment for a cross-module evolution of a multi-tenant
B2B document SaaS. Reliability stance: name the fault modes first, hold
the boundary invariants under races and retries, and make every failure
recover cleanly with no partial write.

Layout:

- task.yaml and instruction.md define the task and its invariants.
- environment/app holds the V1 baseline across tenants, auth, documents,
  billing and audit modules, plus the service facade.
- environment/fixtures/seed_saas.py builds deterministic synthetic data
  (seed 416907, 25 tenants, 2000 documents) and prints its digest.
- environment/db/schema.sql mirrors the model for optional Postgres runs.
- solution/solve.sh applies solution/reference.patch idempotently.
  solution/alt_impl.patch is a second, distinct valid implementation
  (per-tenant locks and incremental usage counters).
- tests holds the behavior-only verifier and anti-cheat checks.
- milestones and checkpoints hold the M1 to M4 dependency graph, trace
  and replayable checkpoint state.
- audit holds negative controls, mutation testing, milestone replay,
  the isolated model trial, compliance scan and SHA256SUMS.

Verify everything locally, offline, standard library only:

    sh audit/verify_all.sh

That runs the nop baseline (must fail), the reference and alternate
implementations (must pass), four negative controls (must be rejected),
the mutation suite, milestone replay, the model trial, the seed
reproducibility check, the SPDX inventory, the compliance scan, and a
final sha256sum check. Each case runs in a throwaway copy, so the
committed tree is never mutated by verification and reruns are safe.

Docker files are provided for containerized runs. The authoring sandbox
had no Docker, so no Docker build timing is claimed anywhere in this
repo; all recorded timings are local sandbox measurements.
