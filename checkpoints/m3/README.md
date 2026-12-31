# Checkpoint m3: Hashed scoped keys, TTL, dual key rotation

Capability: SHA-256 digests, scopes, VirtualClock expiry and grace.

Run checkpoints/m3/verify.sh from the repository root. The script sets PYTHONDONTWRITEBYTECODE, runs python3 -B, redirects output to a temporary file, checks the exit code explicitly, and runs the compliance scan with a temporary output directory so the audited tree stays clean.
