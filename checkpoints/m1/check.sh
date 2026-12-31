#!/bin/sh
# Checkpoint m1 entry point delegating to verify.sh.
exec "$(dirname "$0")/verify.sh"
