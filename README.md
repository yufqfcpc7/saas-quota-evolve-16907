# saas-quota-evolve-16907

Version 3.0.0. A cross module evolution of a multi tenant B2B document
SaaS, written from a reliability stance: name the fault modes first,
hold the boundary invariants under races and retries, and make every
failure recover cleanly with no partial write.

## Layout

task.yaml and instruction.md define the task and its invariants.
environment/app holds the baseline service across tenant, credential,
document, billing, audit, quota, persistence, cache and HTTP modules.
db/init holds the single Postgres schema file. fixtures/seed_saas.py
builds deterministic synthetic data with seed 416907, 25 tenants and
2000 documents, and prints its digest. solution/solve.sh applies
solution/reference.patch idempotently. solution/alt_impl.patch is a
second distinct valid implementation using per tenant locks and
incremental usage counters. tests holds the behaviour verifier,
anti-cheat checks and live integration checks. milestones and
checkpoints hold the M1 to M4 dependency graph and replayable
checkpoint state. audit holds negative controls, mutation testing,
milestone replay, the compliance scan, the SPDX inventory and
SHA256SUMS.

## Runtime

requirements.lock pins pg8000 1.31.2 and redis 5.2.1 plus transitive
dependencies. The Dockerfile installs that lock file and packages only
environment/app, db/init, fixtures and instruction.md. Docker Compose
runs Postgres 16.4, Redis 7.2.4, the api HTTP service, a solve workspace
that mounts only environment, and a verify service on an internal
bridge network. The api service mounts environment read only so
patched source is what the long running HTTP service executes.

## Verification

Run the local pipeline with sh audit/verify_all.sh. It runs the
baseline case, which must fail, the reference and alternate
implementations, which must pass, negative controls, the mutation
suite, milestone replay, seed reproducibility, the SPDX inventory, the
compliance scan and a final sha256sum check. Each case runs in a
throwaway copy, so the committed tree is never mutated by a case and
reruns are safe. Live integration checks skip when no live host is
configured locally and run for real under docker compose run --rm
verify on a host with Docker.

The authoring sandbox had no Docker CLI, so no container build timing
is claimed in this repository. Recorded timings are local sandbox
measurements, and container acceptance is a host step.
