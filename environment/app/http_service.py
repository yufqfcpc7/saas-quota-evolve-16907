"""Real TCP HTTP service on the standard ThreadingHTTPServer.

The handler is built around an injected dispatch callback that calls
the service facade, so transport framing stays separate from domain
rules. Bodies are length framed JSON and every response carries a
request identifier header.
"""

import json
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .errors import ApiError, error_body
from .serialization import loads_object, parse_path

EXPOSE_HEADERS = "Content-Type, X-Quota-Remaining, X-Idempotent-Replay, X-Request-Id"
ALLOW_HEADERS = ("Content-Type, Authorization, X-Tenant-Id, "
                 "X-Idempotency-Key, X-Request-Id")
ALLOW_METHODS = "GET, POST, PUT, PATCH, DELETE, OPTIONS"


def make_dispatch(service):
    """Build the dispatch callback injected into the TCP handler."""

    def dispatch(method, raw_path, headers, body_bytes):
        path, _query = parse_path(raw_path)
        try:
            payload = loads_object(body_bytes) if body_bytes else {}
        except ApiError as exc:
            return exc.status, {}, exc.body()
        return service.handle_http(method, path, headers, payload)

    return dispatch


def make_handler(dispatch):
    class SaasHandler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        server_version = "SaasQuota/3.0"

        def log_message(self, format, *args):
            return

        def _handle(self, method):
            length = int(self.headers.get("Content-Length") or 0)
            body = self.rfile.read(length) if length else b""
            headers = dict(self.headers.items())
            try:
                status, extra, payload = dispatch(
                    method, self.path, headers, body)
            except Exception:
                status, extra, payload = 500, {}, error_body(
                    "infra_unavailable", "internal error")
            raw = json.dumps(payload, sort_keys=True).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("X-Request-Id", uuid.uuid4().hex[:16])
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Expose-Headers",
                             EXPOSE_HEADERS)
            self.send_header("Access-Control-Allow-Headers",
                             ALLOW_HEADERS)
            self.send_header("Access-Control-Allow-Methods",
                             ALLOW_METHODS)
            for key, value in (extra or {}).items():
                self.send_header(key, str(value))
            self.end_headers()
            if method != "HEAD":
                self.wfile.write(raw)

        def do_GET(self):
            self._handle("GET")

        def do_POST(self):
            self._handle("POST")

        def do_PUT(self):
            self._handle("PUT")

        def do_PATCH(self):
            self._handle("PATCH")

        def do_DELETE(self):
            self._handle("DELETE")

        def do_OPTIONS(self):
            self._handle("OPTIONS")

        def do_HEAD(self):
            self._handle("HEAD")

    return SaasHandler


def make_server(service, host, port, dispatch=None):
    callback = dispatch or make_dispatch(service)
    server = ThreadingHTTPServer((host, int(port)),
                                 make_handler(callback))
    server.daemon_threads = True
    return server


def run_forever(service, host, port):
    server = make_server(service, host, port)
    try:
        server.serve_forever()
    finally:
        server.server_close()
    return 0


def describe_transport():
    return {"server": "ThreadingHTTPServer",
            "expose_headers": EXPOSE_HEADERS,
            "allow_methods": ALLOW_METHODS}
