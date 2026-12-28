
-- Optional Postgres 16 mirror of the in-process model, for container runs.
-- The reference implementation is standard-library only and needs no server;
-- this schema documents the durable shape and its boundary invariants.
CREATE TABLE tenants (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    plan TEXT NOT NULL CHECK (plan IN ('free', 'pro', 'enterprise')),
    quota_total INTEGER NOT NULL CHECK (quota_total >= 0),
    quota_remaining INTEGER NOT NULL CHECK (quota_remaining >= 0),
    included_units INTEGER NOT NULL CHECK (included_units >= 0)
);
CREATE TABLE documents (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(id),
    title TEXT NOT NULL,
    body TEXT NOT NULL DEFAULT ''
);
CREATE TABLE api_keys (
    prefix TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(id),
    digest_sha256 TEXT NOT NULL,
    scopes TEXT NOT NULL,
    expires_at BIGINT,
    grace_until BIGINT,
    revoked BOOLEAN NOT NULL DEFAULT FALSE
);
CREATE TABLE usage_events (
    seq BIGINT PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(id),
    document_id TEXT NOT NULL,
    operation TEXT NOT NULL,
    ts BIGINT NOT NULL,
    units INTEGER NOT NULL CHECK (units > 0)
);
CREATE TABLE audit_entries (
    seq BIGINT PRIMARY KEY,
    ts BIGINT NOT NULL,
    action TEXT NOT NULL,
    tenant_id TEXT NOT NULL,
    subject TEXT
);
