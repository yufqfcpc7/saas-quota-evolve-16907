# Checkpoint m1: V1 baseline CRUD and synthetic seed

Capability: tenant and document CRUD parity.

Run checkpoints/m1/verify.sh from the repository root. The script sets PYTHONDONTWRITEBYTECODE, runs python3 -B, redirects output to a temporary file, checks the exit code explicitly, and runs the compliance scan with a temporary output directory so the audited tree stays clean.
