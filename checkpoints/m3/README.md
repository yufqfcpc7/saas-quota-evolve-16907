# Checkpoint m3: Scoped rotating keys

SHA-256 digest storage, scope and tenant checks, VirtualClock TTL, dual-key grace then cutoff, revocation.

Replay: python3 audit/verify_milestones.py probes this capability behaviorally (in isolation against the committed baseline, later milestones against the reference patch in a throwaway copy).
