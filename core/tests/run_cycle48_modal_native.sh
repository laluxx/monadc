#!/usr/bin/env bash
# Native acceptance is separate from reference execution; never fake a pass.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
if [[ -z "${MONADC:-}" || ! -x "${MONADC:-}" ]]; then
  echo 'BLOCKED (2): MONADC must name an executable production Monad compiler' >&2
  exit 2
fi
if [[ -z "${MONAD_MODAL_NATIVE_HARNESS:-}" || ! -x "${MONAD_MODAL_NATIVE_HARNESS:-}" ]]; then
  echo 'BLOCKED (2): provide an independent native modal acceptance harness' >&2
  exit 2
fi
exec "$MONAD_MODAL_NATIVE_HARNESS" "$MONADC" \
  "$ROOT/Logic/Derivation/ModalCode.mon" \
  "$ROOT/Logic/Derivation/ModalStage.mon"
