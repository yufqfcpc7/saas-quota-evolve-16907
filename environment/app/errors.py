"""Typed domain errors and stable wire error bodies.

Every expected fault carries a status and a machine readable code so a
caller can decide whether a retry is safe. Unexpected faults are kept
separate by the transport layer and never leak a stack trace on the wire.
"""

from .tenants import Response

STATUS_FOR_CODE = {
    "unknown_plan": 400,
    "invalid_name": 400,
    "invalid_title": 400,
    "invalid_body": 400,
    "invalid_quota": 400,
    "invalid_scope": 400,
    "invalid_operation": 400,
    "invalid_json": 400,
    "tenant_not_found": 404,
    "document_not_found": 404,
    "key_not_found": 404,
    "route_not_found": 404,
    "plan_feature_disabled": 403,
    "scope_forbidden": 403,
    "tenant_mismatch": 403,
    "unauthorized": 401,
    "quota_exhausted": 429,
    "not_implemented": 501,
    "infra_unavailable": 503,
}

RETRYABLE_CODES = {"quota_exhausted", "infra_unavailable"}


class ApiError(Exception):
    """An expected domain fault with a stable status and code."""

    def __init__(self, code, message=None, status=None, detail=None):
        self.code = code
        self.status = int(status or STATUS_FOR_CODE.get(code, 400))
        self.message = message or code.replace("_", " ")
        self.detail = dict(detail or {})
        super().__init__(self.message)

    def body(self):
        return error_body(self.code, self.message, self.detail)

    def response(self, headers=None):
        return Response(self.status, self.body(), dict(headers or {}))

    @property
    def retryable(self):
        return self.code in RETRYABLE_CODES


def error_body(code, message=None, detail=None):
    body = {"error": code}
    if message:
        body["message"] = message
    for key, value in (detail or {}).items():
        if key not in body:
            body[key] = value
    return body


def error_response(code, message=None, detail=None, headers=None):
    status = STATUS_FOR_CODE.get(code, 400)
    return Response(status, error_body(code, message, detail),
                    dict(headers or {}))


def not_found(kind):
    code = kind + "_not_found"
    return error_response(code)


def forbidden(code="scope_forbidden", detail=None):
    return error_response(code, detail=detail)


def unauthorized(detail=None):
    return error_response("unauthorized", detail=detail)


def ensure_response(value):
    if isinstance(value, Response):
        return value
    if isinstance(value, ApiError):
        return value.response()
    raise TypeError("expected a Response value")


def status_for(code):
    return STATUS_FOR_CODE.get(code, 400)


def describe_codes():
    return {code: {"status": status,
                   "retryable": code in RETRYABLE_CODES}
            for code, status in sorted(STATUS_FOR_CODE.items())}
