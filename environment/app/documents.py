"""Document records and tenant scoped listing helpers.

Records carry a version and timestamps so an update is observable and a
mirror write can be replayed safely. Listing is always filtered by the
owning tenant and returned in a deterministic order.
"""

from .serialization import public_copy


def document_record(document_id, tenant_id, title, body, created_at):
    return {"id": document_id,
            "tenant_id": tenant_id,
            "title": title,
            "body": body,
            "state": "created",
            "version": 1,
            "created_at": int(created_at),
            "updated_at": int(created_at)}


def document_public(record):
    return public_copy(record)


class DocumentStore:
    def __init__(self, records):
        self.records = records
        self._by_tenant = {}

    def add(self, record):
        self.records[record["id"]] = record
        bucket = self._by_tenant.setdefault(record["tenant_id"], set())
        bucket.add(record["id"])
        return record

    def get_by_id(self, document_id):
        if not isinstance(document_id, str):
            return None
        return self.records.get(document_id)

    def list_for_tenant(self, tenant_id):
        ids = self._by_tenant.get(tenant_id, set())
        rows = [self.records[doc_id] for doc_id in ids
                if doc_id in self.records]
        rows.sort(key=lambda row: (row.get("created_at", 0), row["id"]))
        return rows

    def count_for_tenant(self, tenant_id):
        return len(self.list_for_tenant(tenant_id))

    def update(self, record, title, body, updated_at):
        if title is not None:
            record["title"] = title
        if body is not None:
            record["body"] = body
        record["version"] = int(record.get("version", 1)) + 1
        record["updated_at"] = int(updated_at)
        return record

    def remove(self, document_id):
        record = self.records.pop(document_id, None)
        if record is not None:
            bucket = self._by_tenant.get(record["tenant_id"], set())
            bucket.discard(document_id)
        return record

    def count(self):
        return len(self.records)

    def summary(self):
        states = {}
        for record in self.records.values():
            state = record.get("state", "created")
            states[state] = states.get(state, 0) + 1
        return {"documents": self.count(),
                "tenants_with_documents": len(
                    [key for key, value in self._by_tenant.items()
                     if value]),
                "states": dict(sorted(states.items()))}
