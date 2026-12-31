"""Boundary validation for names, quotas, scopes and operations.

Validation runs before any write so a rejected call leaves no partial
state behind. Each helper either returns a cleaned value or raises a
typed ApiError that the service converts into a Response.
"""

from .errors import ApiError
from .tenants import OPERATIONS, known_plan

KNOWN_SCOPES = ("docs:read", "docs:write", "billing:read")
MAX_NAME_CHARS = 200
MAX_TITLE_CHARS = 500
MAX_BODY_CHARS = 100000
MAX_QUOTA_UNITS = 1000000


def clean_name(value):
    if not isinstance(value, str) or not value.strip():
        raise ApiError("invalid_name", "tenant name is required")
    cleaned = value.strip()
    if len(cleaned) > MAX_NAME_CHARS:
        raise ApiError("invalid_name", "tenant name is too long")
    return cleaned


def clean_title(value):
    if not isinstance(value, str) or not value.strip():
        raise ApiError("invalid_title", "document title is required")
    cleaned = value.strip()
    if len(cleaned) > MAX_TITLE_CHARS:
        raise ApiError("invalid_title", "document title is too long")
    return cleaned


def clean_body(value):
    if value is None:
        return ""
    if not isinstance(value, str):
        raise ApiError("invalid_body", "document body must be text")
    if len(value) > MAX_BODY_CHARS:
        raise ApiError("invalid_body", "document body is too long")
    return value


def validate_plan(plan):
    if not known_plan(plan):
        raise ApiError("unknown_plan", "unknown plan",
                       detail={"plan": plan})
    return plan


def coerce_units(value, default, field):
    if value is None:
        return int(default)
    if isinstance(value, bool):
        raise ApiError("invalid_quota", field + " must be an integer")
    try:
        number = int(value)
    except (TypeError, ValueError):
        raise ApiError("invalid_quota", field + " must be an integer")
    if number < 0 or number > MAX_QUOTA_UNITS:
        raise ApiError("invalid_quota", field + " is out of range")
    return number


def validate_scopes(scopes):
    if scopes is None:
        return []
    if isinstance(scopes, str):
        scopes = [part.strip() for part in scopes.split(",") if part.strip()]
    if not isinstance(scopes, (list, tuple)):
        raise ApiError("invalid_scope", "scopes must be a list")
    cleaned = []
    for scope in scopes:
        if scope not in KNOWN_SCOPES:
            raise ApiError("invalid_scope", "unknown scope",
                           detail={"scope": scope})
        if scope not in cleaned:
            cleaned.append(scope)
    return cleaned


def validate_operation(operation):
    value = operation or "process"
    if value not in OPERATIONS:
        raise ApiError("invalid_operation", "unknown operation",
                       detail={"operation": operation})
    return value


def validate_idempotency_key(value):
    if value is None:
        return None
    if not isinstance(value, str) or not value.strip():
        raise ApiError("invalid_operation",
                       "idempotency key must be non empty text")
    cleaned = value.strip()
    if len(cleaned) > 200:
        raise ApiError("invalid_operation", "idempotency key is too long")
    return cleaned


def validate_ttl(value):
    if value is None:
        return None
    try:
        seconds = int(value)
    except (TypeError, ValueError):
        raise ApiError("invalid_operation", "ttl must be an integer")
    if seconds < 0 or seconds > 31536000:
        raise ApiError("invalid_operation", "ttl is out of range")
    return seconds


def validate_grace(value):
    try:
        seconds = int(value)
    except (TypeError, ValueError):
        raise ApiError("invalid_operation", "grace must be an integer")
    if seconds < 0 or seconds > 31536000:
        raise ApiError("invalid_operation", "grace is out of range")
    return seconds


def parse_limit(value, default=50, maximum=500):
    if value is None:
        return default
    try:
        number = int(value)
    except (TypeError, ValueError):
        return default
    return max(1, min(maximum, number))


def validation_limits():
    return {"max_name_chars": MAX_NAME_CHARS,
            "max_title_chars": MAX_TITLE_CHARS,
            "max_body_chars": MAX_BODY_CHARS,
            "max_quota_units": MAX_QUOTA_UNITS,
            "scopes": list(KNOWN_SCOPES),
            "operations": list(OPERATIONS)}
