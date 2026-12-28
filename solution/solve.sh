#!/bin/sh
# Idempotent reference solver. Safe to rerun: a second run detects the
# applied patch and exits cleanly without touching the tree again.
set -eu
cd "$(dirname "$0")/.."
if git apply --check solution/reference.patch 2>/dev/null; then
  git apply solution/reference.patch
  echo "reference patch applied"
elif git apply --reverse --check solution/reference.patch 2>/dev/null; then
  echo "reference patch already applied, nothing to do"
else
  patch -p1 --forward -i solution/reference.patch || true
  echo "reference patch applied via patch fallback"
fi
python3 -c "import sys; sys.path.insert(0, 'environment'); from app.service import Service; s=Service(); t=s.create_tenant('smoke', plan='pro').body['id']; d=s.create_document(t,'smoke').body['id']; assert s.process_document(t,d,operation='ocr').status==200; print('solve smoke ok')"
