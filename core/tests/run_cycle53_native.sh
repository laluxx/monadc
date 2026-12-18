#!/usr/bin/env bash
# Cycle 53 must never convert a Python reference result into native acceptance.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
export PYTHONDONTWRITEBYTECODE=1
export PYTHONPATH="$ROOT/tests"
python3 -B -m unittest -q test_cycle53_agda_modules
if ! command -v monadc >/dev/null 2>&1; then
  echo 'BLOCKED (2): monadc unavailable; native Agda module theory not accepted' >&2
  exit 2
fi
if [[ -z "${MONAD_NATIVE_AGDA_MODULE_GATE:-}" || ! -x "${MONAD_NATIVE_AGDA_MODULE_GATE:-/nonexistent}" ]]; then
  echo 'BLOCKED (2): MONAD_NATIVE_AGDA_MODULE_GATE must compile Monad source and check typed HIR and kernel' >&2
  exit 2
fi
"$MONAD_NATIVE_AGDA_MODULE_GATE" "$ROOT" \
  "$ROOT/Syntax/Agda.mon" "$ROOT/Syntax/Agda/ModuleTheory.mon"
if ! command -v agda >/dev/null 2>&1; then
  echo 'BLOCKED (2): agda unavailable; Presentation.agda is not mechanically verified' >&2
  exit 2
fi
agda -i "$ROOT/proofs" "$ROOT/proofs/Cycle53/Presentation.agda"
