#!/bin/sh
# Checkpoint m4: Append only ledger and cent exact preview
set -u
export PYTHONDONTWRITEBYTECODE=1
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$ROOT"
TMP_OUT="$(mktemp)"
TMP_DIR="$(mktemp -d)"
python3 -B -m unittest tests.test_outputs.TestBilling tests.test_outputs.TestBoundaryEdges tests.test_outputs.TestHttpLayer > "$TMP_OUT" 2>&1
CODE=$?
tail -n 20 "$TMP_OUT"
if [ "$CODE" -eq 0 ]; then
  python3 -B audit/compliance_scan.py --out-dir "$TMP_DIR" > "$TMP_OUT" 2>&1
  CODE=$?
  tail -n 5 "$TMP_OUT"
fi
rm -f "$TMP_OUT"
rm -rf "$TMP_DIR"
if [ "$CODE" -ne 0 ]; then
  exit 1
fi
exit 0
