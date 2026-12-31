# SaaS multi tenant cross module evolution

Version 3.0.0. Category B4. Main language Python.

## Fault modes first

The baseline in environment/app passes plain document CRUD and fails
almost everything that matters in production. Cross tenant reads
succeed. Free tenants can run paid OCR. Sixteen parallel jobs can
overdraw a five unit quota. Credential issue, metered ledger entries
and billing preview are not yet wired into the service. Your job is to
evolve the coupled modules so each fault mode closes without breaking
CRUD parity, and so every failure is clean: a typed status, no partial
write, and a retry that is safe to repeat.

## Boundary invariants

1. Tenant isolation. A document owned by another tenant reads as
   absent: get, update, delete and process return 404, and lists never
   leak another tenant document.
2. Plan feature flags. OCR and export are paid features. Free tenants
   get 403 with error plan_feature_disabled and no quota is consumed.
   Pro and enterprise tenants may run them. Plain process stays
   available to all plans.
3. Atomic quota reservation. Processing reserves one unit atomically.
   Sixteen parallel calls against five units yield exactly five 200
   responses and eleven 429 responses, quota ends at exactly zero, and
   every processing response carries X-Quota-Remaining. Overdraft is
   impossible. Quotas are per tenant.
4. Idempotent retries. A repeated process call with the same
   idempotency_key returns the original result, marked with header
   X-Idempotent-Replay true, and charges quota and ledger exactly
   once. The same key name under another tenant is a separate job.
5. Hashed scoped API keys. Keys look like tk_live_ plus an 8 hex
   prefix plus a secret. Only the SHA-256 digest is stored. Scopes
   docs:read, docs:write and billing:read gate reads, writes and
   billing preview. A missing scope is 403, a key from another tenant
   is 403, and an unknown, tampered, expired or revoked key is 401.
6. Rotation and TTL. Keys may carry a TTL judged by the VirtualClock.
   Rotation issues a successor while the old key keeps working for a
   grace window, then the old key is cut off with 401. Rotation
   preserves scopes.
7. Append only metered ledger. Each accepted job appends one usage
   event with a monotonic sequence number. Failed jobs append nothing.
8. Cent exact billing preview. Preview reports usage, included units,
   overage units and integer cent amounts. Overage tiers are the first
   10 units at 50 cents, the next 40 at 30 cents and the rest at 10
   cents. Base prices are free 0, pro 4900 and enterprise 19900 cents.
   Preview is pure, calling it twice changes nothing.
9. Audit trail. Tenant creation, document events, key issue, rotation,
   revocation and processing append audit entries with monotonic seq.
10. CRUD parity. Create, read, list, update and delete keep baseline
    semantics, including 404 after delete and 400 for an unknown plan.

## Runtime contract

The service is a real multi service system, not an offline sketch.

Postgres is reached through pg8000.dbapi when PGHOST is present.
Redis is reached through redis.Redis when REDIS_HOST is present, with
real ping, setex, get, delete and sadd commands. The HTTP listener is
a ThreadingHTTPServer that dispatches through an injected callback
into the service facade, so core behaviour is reflected on the wire.

Docker Compose defines an internal bridge network with five services.
The db service runs postgres:16.4-alpine with a pg_isready health
check and mounts db/init as its init directory. The cache service runs
redis:7.2.4-alpine with a redis-cli ping health check. The api service
mounts environment read only, waits for db and cache health, and
serves GET /health plus the business routes. The solve service mounts
only environment. The verify service waits for db, cache and api
health, sets PGHOST, REDIS_HOST, API_BASE_URL and
REQUIRE_LIVE_INFRA, and runs the full unittest discovery suite,
including live integration checks against Postgres rows, Redis keys
and TTL values, and TCP HTTP end to end flows.

Accepted processing must mirror to the durable and cache layers when
they are configured: a usage row, an audit row and the tenant quota
balance in Postgres, plus the quota key, document state and tenant
operation set in Redis. Issued keys mirror as digest records. A
rejected job writes no usage row and moves no quota key.

## HTTP contract

environment/app/http_api.py dispatches the wire contract over the
service: POST /api/v1/tenants, POST /api/v1/documents,
GET /api/v1/documents/{id}, POST /api/v1/documents/{id}/process,
GET /api/v1/billing/preview and POST /api/v1/api-keys. Tenant identity
travels in X-Tenant-Id, API keys travel in the Authorization bearer
header, an idempotency key may travel in X-Idempotency-Key or the JSON
body, and quota state returns in X-Quota-Remaining. Unknown routes
return 404 route_not_found. GET /health reports database and cache
probe results.

## Working rules

Edit only environment/app. Direct dependencies are pinned in
requirements.lock: pg8000 1.31.2 and redis 5.2.1, with their pinned
transitive dependencies. Data is synthetic with seed 416907. Never add
real tenant data, real credentials or unrelated network calls. The
verifier is behaviour only: it imports the service, probes outcomes
including a 16 thread quota race, and in live mode checks Postgres,
Redis and HTTP state independently, so shortcuts such as plaintext
keys, a global quota counter or a hardcoded preview will be caught.

## Recovery guarantees

A rejected job writes nothing: no quota movement, no ledger event, no
usage row. A retried job with an idempotency key is a replay, not a
second charge. A rotated key pair overlaps during grace and then the
old key dies cleanly. These guarantees are the point of the task, not
polish.
