#!/usr/bin/env sh
set -eu

SCRIPT_DIR="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"
TARGET="/usr/local/bin/srctrace-blame"

install -m 0755 "$SCRIPT_DIR/srctrace_blame.py" "$TARGET"
echo "installed: $TARGET"
