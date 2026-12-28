# SaaS multi-tenant cross-module evolution

## Fault modes first

The V1 baseline in environment/app passes plain document CRUD and fails
almost everything that matters in production. Cross-tenant reads succeed.
Free tenants can run paid OCR. Sixteen parallel jobs can overdraw a
five-unit quota. There are no API keys, no usage ledger, and no billing
preview. Your job is to evolve five coupled modules (tenants, auth,
documents, billing, audit) so each fault mode closes without breaking V1
CRUD parity, and so every failure is clean: a typed status, no partial
write, and a retry that is safe to repeat.

## Boundary invariants

1. Tenant isolation. A document owned by another tenant reads as absent:
   get, update, delete and process return 404, and lists never leak.
2. Plan feature flags. OCR and export are paid features. Free tenants get
   403 with error plan_feature_disabled and no quota is consumed. Pro and
   enterprise tenants may run them. Plain process stays available to all.
3. Atomic quota reservation. Processing reserves one unit atomically.
   Sixteen parallel calls against five units yield exactly five 200
   responses and eleven 429 responses, quota ends at exactly zero, and
   every response carries X-Quota-Remaining. Overdraft is impossible.
   Quotas are per tenant; one tenant can never starve another.
4. Idempotent retries. A repeated process call with the same
   idempotency_key returns the original result, marked with header
   X-Idempotent-Replay true, and charges quota and ledger exactly once.
5. Hashed scoped API keys. Keys look like tk_live_ plus an 8 hex prefix
   plus a secret. Only the SHA-256 digest is stored. Scopes docs:read,
   docs:write and billing:read gate reads, writes and billing preview;
   a missing scope is 403, a key from another tenant is 403, and an
   unknown, tampered, expired or revoked key is 401.
6. Rotation and TTL. Keys may carry a TTL judged by the VirtualClock.
   Rotation issues a successor while the old key keeps working for a
   grace window (dual-key), then the old key is cut off with 401.
7. Append-only metered ledger. Each accepted job appends one usage
   event with a monotonic sequence number. Failed jobs append nothing.
8. Cent-exact billing preview. Preview reports usage, included units,
   overage units and integer-cent amounts. Overage tiers: first 10 units
   at 50 cents, next 40 at 30 cents, the rest at 10 cents. Base prices:
   free 0, pro 4900, enterprise 19900 cents. Preview is pure; calling it
   twice changes nothing.
9. Audit trail. Tenant creation, document events, key issue, rotation,
   revocation and processing append audit entries with monotonic seq.
10. V1 parity. Create, read, list, update and delete keep V1 semantics,
    including 404 after delete and 400 for an unknown plan.

## HTTP contract

environment/app/http_api.py dispatches the wire contract over the service:
POST /api/v1/tenants, POST /api/v1/documents, GET /api/v1/documents/{id},
POST /api/v1/documents/{id}/process, GET /api/v1/billing/preview and
POST /api/v1/api-keys. Tenant identity travels in X-Tenant-Id, API keys in
the Authorization bearer header, and quota state returns in
X-Quota-Remaining. Unknown routes return 404 route_not_found.

## Working rules

Edit only environment/app. The implementation must stay standard-library
only so it runs offline. Data is synthetic with seed 416907; never add
real tenant data, real credentials, or network calls. The verifier is
behavior-only: it imports the service and probes outcomes, including a
16-thread quota race, so shortcuts such as plaintext keys, a global
quota counter, or a hardcoded preview will be caught.

## Recovery guarantees to preserve

A rejected job (403, 404, 429) writes nothing: no quota movement, no
ledger event. A retried job with an idempotency key is a replay, not a
second charge. A rotated key pair overlaps during grace and then the old
key dies cleanly. These guarantees are the point of the task, not polish.
