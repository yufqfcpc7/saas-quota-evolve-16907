# Checkpoint m2: Plan flags, tenant isolation, atomic quota

Capability: 403 plan gate, 404 cross tenant, quota race.

Run checkpoints/m2/verify.sh from the repository root. The script sets PYTHONDONTWRITEBYTECODE, runs python3 -B, redirects output to a temporary file, checks the exit code explicitly, and runs the compliance scan with a temporary output directory so the audited tree stays clean.
