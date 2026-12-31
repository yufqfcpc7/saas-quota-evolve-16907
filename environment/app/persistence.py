"""Durable Postgres mirror through the real pg8000 driver.

When PGHOST is present catalogue mutations are mirrored into Postgres.
Each operation opens one connection, commits whole or rolls back whole,
and closes cursor and connection in finally blocks, so a failed mirror
cannot leak a socket or leave half a transaction behind. Without a host
the mirror reports disabled and the in process catalogue serves alone.
"""


class PostgresMirror:
    def __init__(self, config):
        self.config = config

    @property
    def enabled(self):
        return bool(self.config.pg_host)

    def describe(self):
        return {"configured": self.enabled,
                "host": self.config.pg_host or None,
                "port": self.config.pg_port,
                "database": self.config.pg_database,
                "user": self.config.pg_user,
                "driver": "pg8000.dbapi"}

    def _connect(self):
        import pg8000.dbapi

        return pg8000.dbapi.connect(
            host=self.config.pg_host,
            port=self.config.pg_port,
            database=self.config.pg_database,
            user=self.config.pg_user,
            password=self.config.pg_password or None,
            timeout=5,
        )

    def ping(self):
        if not self.enabled:
            return False
        connection = self._connect()
        try:
            cursor = connection.cursor()
            try:
                cursor.execute("SELECT 1")
                row = cursor.fetchone()
                return bool(row) and int(row[0]) == 1
            finally:
                cursor.close()
        finally:
            connection.close()

    def _execute(self, statements):
        connection = self._connect()
        try:
            cursor = connection.cursor()
            try:
                for sql, params in statements:
                    cursor.execute(sql, params)
                connection.commit()
            except Exception:
                connection.rollback()
                raise
            finally:
                cursor.close()
        finally:
            connection.close()

    def _query(self, sql, params=()):
        connection = self._connect()
        try:
            cursor = connection.cursor()
            try:
                cursor.execute(sql, params)
                return cursor.fetchall()
            finally:
                cursor.close()
        finally:
            connection.close()

    def record_tenant(self, tenant):
        if not self.enabled:
            return False
        self._execute([(
            "INSERT INTO tenants (id, name, plan, quota_total, "
            "quota_remaining, included_units, created_at) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s) "
            "ON CONFLICT (id) DO UPDATE SET name = EXCLUDED.name, "
            "plan = EXCLUDED.plan, quota_total = EXCLUDED.quota_total, "
            "quota_remaining = EXCLUDED.quota_remaining, "
            "included_units = EXCLUDED.included_units",
            (tenant["id"], tenant["name"], tenant["plan"],
             int(tenant["quota_total"]), int(tenant["quota_remaining"]),
             int(tenant["included_units"]),
             int(tenant.get("created_at", 0))),
        )])
        return True

    def update_quota(self, tenant_id, remaining):
        if not self.enabled:
            return False
        self._execute([(
            "UPDATE tenants SET quota_remaining = %s WHERE id = %s",
            (int(remaining), tenant_id),
        )])
        return True

    def record_document(self, document):
        if not self.enabled:
            return False
        self._execute([(
            "INSERT INTO documents (id, tenant_id, title, body, state, "
            "version, created_at, updated_at) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s) "
            "ON CONFLICT (id) DO UPDATE SET tenant_id = EXCLUDED.tenant_id, "
            "title = EXCLUDED.title, body = EXCLUDED.body, "
            "state = EXCLUDED.state, version = EXCLUDED.version, "
            "updated_at = EXCLUDED.updated_at",
            (document["id"], document["tenant_id"], document["title"],
             document.get("body", ""), document.get("state", "created"),
             int(document.get("version", 1)),
             int(document.get("created_at", 0)),
             int(document.get("updated_at", 0))),
        )])
        return True

    def delete_document(self, document_id):
        if not self.enabled:
            return False
        self._execute([("DELETE FROM documents WHERE id = %s",
                        (document_id,))])
        return True

    def record_api_key(self, record):
        if not self.enabled:
            return False
        self._execute([(
            "INSERT INTO api_keys (prefix, tenant_id, digest_sha256, "
            "scopes, expires_at, grace_until, revoked, created_at) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s) "
            "ON CONFLICT (prefix) DO UPDATE SET "
            "tenant_id = EXCLUDED.tenant_id, "
            "digest_sha256 = EXCLUDED.digest_sha256, "
            "scopes = EXCLUDED.scopes, expires_at = EXCLUDED.expires_at, "
            "grace_until = EXCLUDED.grace_until, "
            "revoked = EXCLUDED.revoked",
            (record["prefix"], record["tenant_id"], record["digest"],
             ",".join(record.get("scopes", [])),
             record.get("expires_at"), record.get("grace_until"),
             bool(record.get("revoked", False)),
             int(record.get("created_at", 0))),
        )])
        return True

    def record_usage(self, event):
        if not self.enabled:
            return False
        self._execute([self._usage_statement(event)])
        return True

    def _usage_statement(self, event):
        return (
            "INSERT INTO usage_events (tenant_id, document_id, operation, "
            "units, ts, service_seq) VALUES (%s, %s, %s, %s, %s, %s)",
            (event["tenant_id"], event["document_id"], event["operation"],
             int(event.get("units", 1)), int(event.get("ts", 0)),
             int(event.get("seq", 0))),
        )

    def _audit_statement(self, entry):
        return (
            "INSERT INTO audit_entries (ts, action, tenant_id, subject, "
            "service_seq) VALUES (%s, %s, %s, %s, %s)",
            (int(entry.get("ts", 0)), entry["action"], entry["tenant_id"],
             entry.get("subject"), int(entry.get("seq", 0))),
        )

    def record_audit(self, entry):
        if not self.enabled:
            return False
        self._execute([self._audit_statement(entry)])
        return True

    def record_process(self, event, tenant, audit_entry):
        if not self.enabled:
            return False
        statements = [self._usage_statement(event), (
            "UPDATE tenants SET quota_remaining = %s WHERE id = %s",
            (int(tenant["quota_remaining"]), tenant["id"]),
        ), (
            "UPDATE documents SET state = %s, updated_at = %s WHERE id = %s",
            ("done", int(event.get("ts", 0)), event["document_id"]),
        )]
        if audit_entry is not None:
            statements.append(self._audit_statement(audit_entry))
        self._execute(statements)
        return True

    def counts(self):
        if not self.enabled:
            return {}
        rows = self._query(
            "SELECT (SELECT count(*) FROM tenants), "
            "(SELECT count(*) FROM documents), "
            "(SELECT count(*) FROM api_keys), "
            "(SELECT count(*) FROM usage_events), "
            "(SELECT count(*) FROM audit_entries)")
        row = rows[0]
        return {"tenants": int(row[0]), "documents": int(row[1]),
                "api_keys": int(row[2]), "usage_events": int(row[3]),
                "audit_entries": int(row[4])}

    def table_columns(self, table):
        if not self.enabled:
            return []
        rows = self._query(
            "SELECT column_name FROM information_schema.columns "
            "WHERE table_name = %s ORDER BY ordinal_position", (table,))
        return [row[0] for row in rows]
