#!/bin/sh
# Checkpoint m3 entry point delegating to verify.sh.
exec "$(dirname "$0")/verify.sh"
