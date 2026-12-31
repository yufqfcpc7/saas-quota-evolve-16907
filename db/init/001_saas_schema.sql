-- SaaS quota catalogue schema for PostgreSQL 16.4.
-- Synthetic data only. Quota and included units are integer counts,
-- billing amounts stay in integer cents in the application layer, and
-- credential rows store a SHA-256 digest rather than plaintext.

CREATE TABLE tenants (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    plan TEXT NOT NULL CHECK (plan IN ('free', 'pro', 'enterprise')),
    quota_total INTEGER NOT NULL CHECK (quota_total >= 0),
    quota_remaining INTEGER NOT NULL CHECK (quota_remaining >= 0),
    included_units INTEGER NOT NULL CHECK (included_units >= 0),
    created_at BIGINT NOT NULL DEFAULT 0,
    CHECK (quota_remaining <= quota_total)
);

CREATE TABLE documents (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    title TEXT NOT NULL,
    body TEXT NOT NULL DEFAULT '',
    state TEXT NOT NULL DEFAULT 'created'
        CHECK (state IN ('created', 'done')),
    version INTEGER NOT NULL DEFAULT 1 CHECK (version >= 1),
    created_at BIGINT NOT NULL DEFAULT 0,
    updated_at BIGINT NOT NULL DEFAULT 0
);

CREATE TABLE api_keys (
    prefix TEXT PRIMARY KEY CHECK (char_length(prefix) = 8),
    tenant_id TEXT NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    digest_sha256 TEXT NOT NULL CHECK (char_length(digest_sha256) = 64),
    scopes TEXT NOT NULL DEFAULT '',
    expires_at BIGINT,
    grace_until BIGINT,
    revoked BOOLEAN NOT NULL DEFAULT FALSE,
    created_at BIGINT NOT NULL DEFAULT 0
);

CREATE TABLE usage_events (
    id BIGSERIAL PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    document_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    operation TEXT NOT NULL
        CHECK (operation IN ('process', 'ocr', 'export')),
    units INTEGER NOT NULL CHECK (units > 0),
    ts BIGINT NOT NULL DEFAULT 0,
    service_seq BIGINT NOT NULL DEFAULT 0
);

CREATE TABLE audit_entries (
    id BIGSERIAL PRIMARY KEY,
    ts BIGINT NOT NULL DEFAULT 0,
    action TEXT NOT NULL,
    tenant_id TEXT NOT NULL,
    subject TEXT,
    service_seq BIGINT NOT NULL DEFAULT 0
);

CREATE INDEX documents_tenant_idx ON documents (tenant_id, created_at, id);
CREATE INDEX api_keys_tenant_idx ON api_keys (tenant_id, revoked);
CREATE INDEX usage_events_tenant_idx
    ON usage_events (tenant_id, ts, id);
CREATE INDEX usage_events_document_idx ON usage_events (document_id);
CREATE INDEX audit_entries_tenant_idx
    ON audit_entries (tenant_id, ts, id);
CREATE INDEX audit_entries_action_idx ON audit_entries (action, id);
