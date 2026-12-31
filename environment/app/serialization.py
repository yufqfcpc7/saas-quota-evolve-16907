"""Canonical JSON, header lookup and bearer credential extraction.

The wire layer and the cache mirror share one encoding so a payload
written to Redis reads back byte for byte. Digests are computed over the
canonical form, which keeps diagnostics stable across dict orderings.
"""

import copy
import hashlib
import json
from urllib.parse import parse_qs, urlparse

from .errors import ApiError


def canonical_json(payload):
    return json.dumps(payload, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False)


def pretty_json(payload):
    return json.dumps(payload, sort_keys=True, indent=2,
                      ensure_ascii=False)


def encode_payload(payload):
    return canonical_json(payload).encode("utf-8")


def loads_object(raw):
    if raw is None or raw == b"" or raw == "":
        return {}
    if isinstance(raw, dict):
        return dict(raw)
    if isinstance(raw, (bytes, bytearray)):
        raw = bytes(raw).decode("utf-8")
    if not isinstance(raw, str):
        raise ApiError("invalid_json", "request body must be an object")
    try:
        value = json.loads(raw)
    except ValueError:
        raise ApiError("invalid_json", "request body is not valid JSON")
    if not isinstance(value, dict):
        raise ApiError("invalid_json", "request body must be an object")
    return value


def public_copy(record, drop=()):
    if record is None:
        return None
    result = copy.deepcopy(dict(record))
    for key in drop:
        result.pop(key, None)
    return result


def digest_payload(payload):
    return hashlib.sha256(encode_payload(payload)).hexdigest()


def short_digest(payload, length=12):
    return digest_payload(payload)[:length]


def header_lookup(headers, name):
    if not headers:
        return None
    wanted = name.lower()
    for key, value in headers.items():
        if str(key).lower() == wanted:
            return value
    return None


def decode_bearer(headers):
    raw = header_lookup(headers, "Authorization")
    if not raw or not isinstance(raw, str):
        return None
    parts = raw.strip().split(None, 1)
    if len(parts) == 2 and parts[0].lower() == "bearer":
        token = parts[1].strip()
        return token or None
    return None


def parse_path(raw_path):
    parsed = urlparse(raw_path or "/")
    query = {key: values[0] for key, values in
             parse_qs(parsed.query).items() if values}
    path = parsed.path or "/"
    if len(path) > 1 and path.endswith("/"):
        path = path.rstrip("/")
    return path, query


def split_route(path):
    return [segment for segment in (path or "").split("/") if segment]


def merge_headers(base, extra):
    merged = dict(base or {})
    for key, value in (extra or {}).items():
        merged[key] = str(value)
    return merged
