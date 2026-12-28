# Checkpoint m4: Ledger and preview

Append-only usage events, tiered integer-cent overage preview, audit trail with monotonic sequence.

Replay: python3 audit/verify_milestones.py probes this capability behaviorally (in isolation against the committed baseline, later milestones against the reference patch in a throwaway copy).
