#!/usr/bin/env bash
# Cycle 51: no reference success may substitute for native kernel rechecking.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
export PYTHONDONTWRITEBYTECODE=1
PYTHONPATH="$ROOT/tests" python3 -B -m unittest -q \
  test_cycle51_transactional_elaboration test_cycle51_source_contract
python3 -B "$ROOT/tools/align_gadt_constructors.py" --check
if ! command -v monadc >/dev/null 2>&1; then
  echo 'BLOCKED (2): monadc missing; no native TC transaction/kernel result' >&2
  exit 2
fi
if ! command -v agda >/dev/null 2>&1; then
  echo 'BLOCKED (2): Agda missing; structural rollback proof unchecked' >&2
  exit 2
fi
agda --safe --without-K -i "$ROOT/proofs" "$ROOT/proofs/Cycle51/Transactional.agda"
if [[ -z "${MONAD_NATIVE_TRANSACTION_GATE:-}" || ! -x "${MONAD_NATIVE_TRANSACTION_GATE:-/nonexistent}" ]]; then
  echo 'BLOCKED (2): MONAD_NATIVE_TRANSACTION_GATE required for compiler acceptance' >&2
  exit 2
fi
"$MONAD_NATIVE_TRANSACTION_GATE" "$ROOT/Logic/Derivation/TransactionalElaboration.mon"
