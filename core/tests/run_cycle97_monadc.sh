#!/usr/bin/env bash
set -euo pipefail
if [[ -z "${MONAD_CYCLE97_NATIVE_DRIVER:-}" ]]; then
  echo 'BLOCKED: MONAD_CYCLE97_NATIVE_DRIVER must designate an executable native monadc acceptance driver. Python source-contract tests are not native execution.' >&2
  exit 2
fi
if [[ ! -x "$MONAD_CYCLE97_NATIVE_DRIVER" ]]; then
  echo 'BLOCKED: MONAD_CYCLE97_NATIVE_DRIVER is not executable.' >&2
  exit 2
fi
exec "$MONAD_CYCLE97_NATIVE_DRIVER" "$@"
