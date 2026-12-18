#!/usr/bin/env bash
# Cycle 50 — fail-closed dependent contextual modal native acceptance gate.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
python3 -B -m unittest discover -s "$ROOT/tests" -p 'test_cycle50_*.py' -q
if ! command -v monadc >/dev/null 2>&1; then
  echo 'BLOCKED (2): monadc absent; Python reference tests are not kernel proof.' >&2
  exit 2
fi
if ! command -v agda >/dev/null 2>&1; then
  echo 'BLOCKED (2): Agda unavailable for Cycle 50 proof validation.' >&2
  exit 2
fi
agda --safe --without-K -i "$ROOT/proofs" "$ROOT/proofs/Cycle50/DependentModal.agda"
if [[ -z "${MONAD_NATIVE_MODAL_GATE:-}" || ! -x "${MONAD_NATIVE_MODAL_GATE:-/nonexistent}" ]]; then
  echo 'BLOCKED (2): MONAD_NATIVE_MODAL_GATE executable must independently compile and verify the dependent modal source.' >&2
  exit 2
fi
"$MONAD_NATIVE_MODAL_GATE" "$ROOT/Logic/Derivation/DependentModal.mon"
