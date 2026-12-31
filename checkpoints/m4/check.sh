#!/bin/sh
# Checkpoint m4 entry point delegating to verify.sh.
exec "$(dirname "$0")/verify.sh"
