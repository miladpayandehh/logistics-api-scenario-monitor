#!/bin/sh
set -eu
umask 077
ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
cd "$ROOT"
# Private environment file must be owned and writable only by the operator.
if [ -f "$ROOT/config/runtime.env" ]; then
  set -a; . "$ROOT/config/runtime.env"; set +a
fi
exec "$ROOT/.venv/bin/python" -m monitor "$@"
