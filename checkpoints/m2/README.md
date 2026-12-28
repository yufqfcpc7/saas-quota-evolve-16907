# Checkpoint m2: Flags, isolation, quota

Free plan 403 on OCR and export, cross-tenant 404, atomic reservation with X-Quota-Remaining and idempotent replay.

Replay: python3 audit/verify_milestones.py probes this capability behaviorally (in isolation against the committed baseline, later milestones against the reference patch in a throwaway copy).
