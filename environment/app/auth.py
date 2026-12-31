"""Credential material parsing, digests and the key record store.

Plaintext credential material exists only in the response that issues
it. Records carry a SHA-256 digest, scopes and lifecycle timestamps,
which is the shape mirrored to Postgres and summarised in Redis.
"""

import hashlib
import hmac
import secrets

KEY_PREFIX = "tk_live_"
SCOPE_FOR = {"read": "docs:read", "write": "docs:write",
             "billing": "billing:read"}


def digest_key(plaintext):
    return hashlib.sha256(plaintext.encode("utf-8")).hexdigest()


def digests_match(stored_digest, plaintext):
    if not stored_digest or not plaintext:
        return False
    return hmac.compare_digest(stored_digest, digest_key(plaintext))


def new_key_material():
    prefix = secrets.token_hex(4)
    secret = secrets.token_hex(16)
    plaintext = KEY_PREFIX + prefix + "_" + secret
    return prefix, plaintext


def parse_key(api_key):
    if not isinstance(api_key, str):
        return None
    parts = api_key.strip().split("_", 3)
    if len(parts) != 4:
        return None
    if parts[0] != "tk" or parts[1] != "live":
        return None
    prefix = parts[2]
    secret = parts[3]
    if len(prefix) != 8 or not secret:
        return None
    try:
        int(prefix, 16)
    except ValueError:
        return None
    return prefix


def key_record(prefix, tenant_id, plaintext, scopes, created_at,
               expires_at=None):
    return {"prefix": prefix,
            "tenant_id": tenant_id,
            "digest": digest_key(plaintext),
            "scopes": list(scopes),
            "created_at": int(created_at),
            "expires_at": expires_at,
            "grace_until": None,
            "revoked": False}


def record_public(record):
    if record is None:
        return None
    return {"prefix": record["prefix"],
            "tenant_id": record["tenant_id"],
            "scopes": list(record.get("scopes", [])),
            "created_at": int(record.get("created_at", 0)),
            "expires_at": record.get("expires_at"),
            "grace_until": record.get("grace_until"),
            "revoked": bool(record.get("revoked", False))}


class KeyStore:
    def __init__(self, records):
        self.records = records

    def put(self, record):
        self.records[record["prefix"]] = record
        return record

    def get(self, prefix):
        if not isinstance(prefix, str):
            return None
        return self.records.get(prefix)

    def remove(self, prefix):
        return self.records.pop(prefix, None)

    def for_tenant(self, tenant_id):
        return [record for record in self.records.values()
                if record.get("tenant_id") == tenant_id]

    def count(self):
        return len(self.records)

    def summary(self):
        revoked = sum(1 for record in self.records.values()
                      if record.get("revoked"))
        return {"keys": self.count(), "revoked": revoked}
