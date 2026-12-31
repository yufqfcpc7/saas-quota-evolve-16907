"""Command line entry points for serving and local exercises.

The exercise command builds one synthetic tenant and document through
the same facade the HTTP layer uses, then prints diagnostics as JSON.
It is safe to repeat: every run uses a fresh service instance and
synthetic names, and mirror writes are keyed by generated identifiers.
"""

import json
import sys

from .config import RuntimeConfig
from .serialization import pretty_json

COMMANDS = ("serve", "exercise", "health", "diagnostics")


def describe_commands():
    return {"commands": list(COMMANDS),
            "default": "serve",
            "usage": "python3 -B -m app [serve|exercise|health|diagnostics]"}


def _build_service(config=None):
    from .service import Service

    return Service(config=config or RuntimeConfig.from_env())


def run_exercise(service=None):
    svc = service or _build_service()
    tenant = svc.create_tenant("Exercise Synthetic", plan="pro",
                               quota_units=5, included_units=5)
    result = {"tenant_status": tenant.status}
    if tenant.status == 201:
        tenant_id = tenant.body["id"]
        document = svc.create_document(tenant_id, "Exercise document",
                                       "synthetic body")
        result["document_status"] = document.status
        if document.status == 201:
            processed = svc.process_document(
                tenant_id, document.body["id"], operation="process")
            result["process_status"] = processed.status
            result["quota_remaining"] = svc.quota_remaining(tenant_id)
    result["health"] = svc.health().body
    result["diagnostics"] = svc.diagnostics()
    return result


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    command = args[0] if args else "serve"
    if command not in COMMANDS:
        print(pretty_json(describe_commands()))
        return 2
    config = RuntimeConfig.from_env()
    problems = config.validate()
    if problems:
        print(json.dumps({"problems": problems}, sort_keys=True))
        return 2
    service = _build_service(config)
    if command == "serve":
        from .http_service import run_forever

        return run_forever(service, config.api_host, config.api_port)
    if command == "exercise":
        print(pretty_json(run_exercise(service)))
        return 0
    if command == "health":
        report = service.health()
        print(pretty_json(report.body))
        return 0 if report.status == 200 else 1
    print(pretty_json(service.diagnostics()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
