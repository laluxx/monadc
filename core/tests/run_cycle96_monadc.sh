#!/usr/bin/env bash
set -euo pipefail
if [[ -z "${MONAD_CYCLE96_NATIVE_DRIVER:-}" ]]; then
  echo 'BLOCKED: set MONAD_CYCLE96_NATIVE_DRIVER to a working native monadc acceptance driver; structural tests are not native execution.' >&2
  exit 2
fi
if [[ ! -x "$MONAD_CYCLE96_NATIVE_DRIVER" ]]; then
  echo 'BLOCKED: the supplied MONAD_CYCLE96_NATIVE_DRIVER is not executable.' >&2
  exit 2
fi
exec "$MONAD_CYCLE96_NATIVE_DRIVER" "$@"
