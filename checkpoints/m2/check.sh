#!/bin/sh
# Checkpoint m2 entry point delegating to verify.sh.
exec "$(dirname "$0")/verify.sh"
