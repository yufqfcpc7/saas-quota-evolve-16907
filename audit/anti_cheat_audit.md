# Anti-cheat audit

Scope: confirm the verifier measures behaviour, not memorised
answers, and that known shortcut strategies fail loudly.

Controls run for real by audit/run_negative_controls.py, each starting
from the reference patch with one cheat injected. Plaintext API keys
stored instead of SHA-256 digests are rejected by digest at rest
assertions. A quota check that never exhausts is rejected by the
parallel quota race. A hardcoded billing preview is rejected by
multiple preview scenarios at different usage levels. A broken delete
is rejected by CRUD parity expecting 404 after delete.

Static checks in tests/test_anti_cheat.py parse the application with
the ast module. The import whitelist is the full standard library
name set minus process and dynamic code helpers, plus pg8000, redis
and the app package. Answer location checks use path shaped markers
only. Packaging checks confirm the Dockerfile installs the pinned
drivers and does not package tests, solution, checkpoints or audit,
and that Compose mounts environment read only into api and solve,
uses Postgres 16.4 and Redis 7.2.4 health checks, and runs verify on
an internal bridge network with live infrastructure required.

Isolation: the solve service mounts only environment. Tests, solution,
checkpoints, audit and milestones stay unmounted there. The verify
service mounts the verifier and platform files read only and checks
Postgres rows, Redis keys and TCP HTTP behaviour independently.

Honesty note: Docker was unavailable in the authoring sandbox. No
container timing or external model trial evidence is claimed in this
tree. Host acceptance runs the live Compose suite and any real blind
trial, then seals that evidence separately.
