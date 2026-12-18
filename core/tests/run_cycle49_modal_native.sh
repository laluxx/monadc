#!/usr/bin/env bash
# Native acceptance must never be inferred from Python/reference results.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
if [[ -z "${MONADC:-}" || ! -x "${MONADC:-}" ]]; then
  echo 'BLOCKED (2): set MONADC to the production Monad compiler' >&2
  exit 2
fi
if ! command -v agda >/dev/null 2>&1; then
  echo 'BLOCKED (2): Agda is required to check the submitted proof candidates' >&2
  exit 2
fi
if [[ -z "${MONAD_MODAL_NATIVE_HARNESS:-}" || ! -x "${MONAD_MODAL_NATIVE_HARNESS:-}" ]]; then
  echo 'BLOCKED (2): independent native modal acceptance harness required' >&2
  exit 2
fi
agda --safe --without-K -i "$ROOT/proofs" "$ROOT/proofs/Cycle49/Fusion.agda"
exec "$MONAD_MODAL_NATIVE_HARNESS" "$MONADC" \
  "$ROOT/Logic/Derivation/ModalCode.mon" \
  "$ROOT/Logic/Derivation/ModalStage.mon" \
  "$ROOT/Logic/Derivation/ModalFusion.mon"
