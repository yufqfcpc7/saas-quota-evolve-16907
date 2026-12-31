# Checkpoint m4: Append only ledger and cent exact preview

Capability: metered usage, tiered overage, audit trail, HTTP layer.

Run checkpoints/m4/verify.sh from the repository root. The script sets PYTHONDONTWRITEBYTECODE, runs python3 -B, redirects output to a temporary file, checks the exit code explicitly, and runs the compliance scan with a temporary output directory so the audited tree stays clean.
