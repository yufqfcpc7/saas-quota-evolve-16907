"""Wire contract dispatch over the service facade.

Transport concerns stay here: route shapes, tenant and credential
headers, and JSON body fields. Domain decisions stay in the service,
so a behaviour change in the core is reflected on the wire without
touching socket code.
"""

from .errors import error_body
from .serialization import decode_bearer, header_lookup, split_route


class HttpApi:
    def __init__(self, service):
        self.service = service

    def _tenant_id(self, headers, body):
        return (header_lookup(headers, "X-Tenant-Id")
                or body.get("tenant_id"))

    def _api_key(self, headers, body):
        return decode_bearer(headers) or body.get("api_key")

    def _respond(self, response):
        return response.status, dict(response.headers), dict(response.body)

    def handle(self, method, path, headers=None, body=None):
        method = (method or "GET").upper()
        headers = headers or {}
        body = body or {}
        segments = split_route(path)

        if method == "GET" and segments == ["health"]:
            return self._respond(self.service.health())

        if segments[:2] != ["api", "v1"]:
            return 404, {}, error_body("route_not_found")

        rest = segments[2:]
        tenant_id = self._tenant_id(headers, body)
        api_key = self._api_key(headers, body)

        if method == "POST" and rest == ["tenants"]:
            return self._respond(self.service.create_tenant(
                body.get("name"), plan=body.get("plan", "free"),
                quota_units=body.get("quota_units"),
                included_units=body.get("included_units")))

        if method == "POST" and rest == ["documents"]:
            return self._respond(self.service.create_document(
                tenant_id, body.get("title"), body.get("body", ""),
                api_key=api_key))

        if method == "GET" and len(rest) == 2 and rest[0] == "documents":
            return self._respond(self.service.get_document(
                tenant_id, rest[1], api_key=api_key))

        if (method == "POST" and len(rest) == 3
                and rest[0] == "documents" and rest[2] == "process"):
            idempotency_key = (
                body.get("idempotency_key")
                or header_lookup(headers, "X-Idempotency-Key"))
            return self._respond(self.service.process_document(
                tenant_id, rest[1],
                operation=body.get("operation", "process"),
                api_key=api_key, idempotency_key=idempotency_key))

        return 404, {}, error_body("route_not_found")

    def routes(self):
        return [
            "GET /health",
            "POST /api/v1/tenants",
            "POST /api/v1/documents",
            "GET /api/v1/documents/{id}",
            "POST /api/v1/documents/{id}/process",
        ]
