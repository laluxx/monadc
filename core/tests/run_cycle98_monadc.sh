#!/usr/bin/env bash
set -euo pipefail
if [[ -z "${MONAD_CYCLE98_NATIVE_DRIVER:-}" || ! -x "${MONAD_CYCLE98_NATIVE_DRIVER:-/dev/null}" ]]; then
  echo 'BLOCKED: production monadc acceptance driver unavailable (MONAD_CYCLE98_NATIVE_DRIVER)' >&2
  exit 2
fi
exec "$MONAD_CYCLE98_NATIVE_DRIVER"
