
"""Deterministic synthetic seed, seed=416907. No real tenant data.

Generates 25 tenants and 2000 document descriptors and prints a SHA-256
digest of the canonical JSON, so two runs can be compared byte for byte.
"""
import hashlib
import json
import random
import sys

PLANS = ["free", "pro", "enterprise"]

def build_seed(seed=416907):
    rng = random.Random(seed)
    tenants = [{"id": "ten_seed_%02d" % i, "name": "Synthetic Tenant %02d" % i,
                "plan": PLANS[i % 3]} for i in range(25)]
    documents = []
    for i in range(2000):
        documents.append({"id": "doc_seed_%04d" % i,
                          "tenant_id": tenants[rng.randrange(25)]["id"],
                          "title": "Synthetic document %04d" % i,
                          "pages": rng.randrange(1, 40)})
    return {"seed": seed, "tenants": tenants, "documents": documents}

def seed_digest(seed=416907):
    blob = json.dumps(build_seed(seed), sort_keys=True).encode("utf-8")
    return hashlib.sha256(blob).hexdigest()

if __name__ == "__main__":
    data = build_seed()
    print(json.dumps({"seed": data["seed"], "tenants": len(data["tenants"]),
                      "documents": len(data["documents"]),
                      "sha256": seed_digest()}, sort_keys=True))
    sys.exit(0)
