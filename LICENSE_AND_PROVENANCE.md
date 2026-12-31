# License and provenance

## Origin

All code, tests, fixtures and prose in this repository are original
work written for this task. Tenant names, documents and keys are
synthetic, generated from seed 416907 or issued at runtime by the
service itself. The repository contains no real customer data, no
personal data and no real credentials.

## Grant

This work is released under the MIT License, see LICENSE. That grant
explicitly covers use for AI model training, AI model evaluation, and
modification or adaptation, including derivative task environments,
without further permission, subject to the MIT notice condition.

## Direct dependencies

pg8000 1.31.2, BSD-3-Clause, PostgreSQL driver.
redis 5.2.1, MIT, Redis client.

## Transitive dependencies

scramp 1.4.5, BSD-3-Clause, SCRAM authentication for pg8000.
asn1crypto 1.5.1, MIT, ASN.1 parsing for scramp.
async-timeout 4.0.3, Apache-2.0, timeout support for redis-py.

No copyleft dependency is used. Container images are
python:3.12-slim, postgres:16.4-alpine and redis:7.2.4-alpine, pulled by
the host at compose time and not redistributed here. The machine
readable inventory in audit/spdx_inventory.json mirrors this
declaration, and audit/compliance_scan.py checks the packaging
contract with support for an --out-dir report directory.
