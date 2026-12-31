#!/bin/sh
set -u
export PYTHONDONTWRITEBYTECODE=1
cd "$(dirname "$0")/.."
TMP_OUT="$(mktemp)"
python3 -B audit/verify_all.py > "$TMP_OUT" 2>&1
CODE=$?
cat "$TMP_OUT"
rm -f "$TMP_OUT"
if [ "$CODE" -ne 0 ]; then
  exit 1
fi
exit 0
