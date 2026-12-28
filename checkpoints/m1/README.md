# Checkpoint m1: V1 baseline

CRUD parity and deterministic seed digest; new features absent, verifier must fail.

Replay: python3 audit/verify_milestones.py probes this capability behaviorally (directly against the committed baseline, later milestones against the reference patch in a throwaway copy).
