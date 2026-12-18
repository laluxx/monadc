#!/usr/bin/env bash
# Fail closed unless a real native acceptance harness is available.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
if [[ -z "${MONADC:-}" || ! -x "${MONADC:-}" ]]; then
  echo 'BLOCKED (2): set MONADC to a production Monad compiler executable' >&2
  exit 2
fi
if [[ -z "${MONAD_CBC_NATIVE_HARNESS:-}" || ! -x "${MONAD_CBC_NATIVE_HARNESS:-}" ]]; then
  echo 'BLOCKED (2): native CbC acceptance harness is not available' >&2
  exit 2
fi
exec "$MONAD_CBC_NATIVE_HARNESS" "$MONADC" "$ROOT/Logic/Derivation/CorrectByConstruction.mon"
