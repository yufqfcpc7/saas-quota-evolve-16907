#!/bin/sh
# Local sandbox mode (default): pure standard library, no Docker needed.
# Container mode: VERIFY_DOCKER=1 sh audit/verify_all.sh
# In container mode the compose solve service runs with only the workspace
# mounted; tests, solution, checkpoints and audit stay unmounted there.
set -eu
cd "$(dirname "$0")/.."
if [ "${VERIFY_DOCKER:-0}" = "1" ]; then
  if command -v docker >/dev/null 2>&1; then
    docker compose run --rm solve python3 -c "import sys; sys.path.insert(0,'environment'); from app.service import Service; print('container smoke ok')"
  else
    echo "docker not available on this host; falling back to local sandbox mode"
  fi
fi
python3 audit/verify_all.py
