#!/bin/sh
set -eu
export PYTHONDONTWRITEBYTECODE=1
cd "$(dirname "$0")/.."
if [ "${ALT:-0}" = "1" ]; then
  PATCH="solution/alt_impl.patch"
  LABEL="alt_impl"
else
  PATCH="solution/reference.patch"
  LABEL="reference"
fi
if git apply --check "$PATCH" 2>/dev/null; then
  git apply "$PATCH"
  echo "$LABEL patch applied"
elif git apply --reverse --check "$PATCH" 2>/dev/null; then
  echo "$LABEL patch already applied, nothing to do"
else
  echo "$LABEL patch does not apply cleanly" >&2
  exit 1
fi
python3 -B -c "import sys; sys.path.insert(0, 'environment'); from app.service import Service; s=Service(); t=s.create_tenant('smoke', plan='pro').body['id']; d=s.create_document(t,'smoke').body['id']; assert s.process_document(t,d,operation='ocr').status==200; print('solve smoke ok')"
