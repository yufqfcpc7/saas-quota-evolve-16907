"""Deterministic synthetic catalogue descriptors for exercises.

Data is generated from a fixed seed and contains no real tenant names,
documents or credentials. The digest lets two runs prove they built the
same synthetic catalogue without comparing every row.
"""

import hashlib
import json
import random

PLANS = ("free", "pro", "enterprise")
WORDS = ("invoice", "contract", "receipt", "report", "ledger",
         "shipment", "policy", "archive", "statement", "permit")


def sample_tenants(count=25, seed=416907):
    rng = random.Random(seed)
    tenants = []
    for index in range(int(count)):
        tenants.append({
            "id": "ten_seed_%02d" % index,
            "name": "Synthetic Tenant %02d" % index,
            "plan": PLANS[rng.randrange(len(PLANS))],
            "quota_units": rng.choice((5, 25, 100, 500)),
        })
    return tenants


def sample_documents(count=2000, seed=416907, tenants=None):
    pool = tenants or sample_tenants(seed=seed)
    rng = random.Random(seed + 17)
    documents = []
    for index in range(int(count)):
        owner = pool[rng.randrange(len(pool))]
        documents.append({
            "id": "doc_seed_%04d" % index,
            "tenant_id": owner["id"],
            "title": "Synthetic %s %04d" % (
                WORDS[rng.randrange(len(WORDS))], index),
            "pages": rng.randrange(1, 40),
        })
    return documents


def build_catalogue(seed=416907, tenant_count=25, document_count=2000):
    tenants = sample_tenants(tenant_count, seed=seed)
    documents = sample_documents(document_count, seed=seed,
                                 tenants=tenants)
    return {"seed": int(seed), "tenants": tenants,
            "documents": documents}


def catalogue_digest(seed=416907, tenant_count=25, document_count=2000):
    catalogue = build_catalogue(seed, tenant_count, document_count)
    blob = json.dumps(catalogue, sort_keys=True).encode("utf-8")
    return hashlib.sha256(blob).hexdigest()


def catalogue_summary(seed=416907):
    catalogue = build_catalogue(seed, tenant_count=5, document_count=20)
    return {"seed": int(seed),
            "sample_tenants": len(catalogue["tenants"]),
            "sample_documents": len(catalogue["documents"]),
            "digest": catalogue_digest(seed, 5, 20)}
