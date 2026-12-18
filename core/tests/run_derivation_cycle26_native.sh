#!/usr/bin/env bash
# Cycle 26: cannot infer native certification from finite checks or Agda source.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT"
python3 -B core/tests/check_cycle26_induction.py --core "$ROOT/core"
python3 -B -m unittest discover -s core/tests -p 'test_cycle26_induction_reference.py' -q
python3 -B -m unittest discover -s core/tests -p 'test_cycle26_source_contract.py' -q
if command -v agda >/dev/null 2>&1; then
  agda --safe --without-K -i core/proofs core/proofs/Cycle26/Structural.agda
  printf 'Agda accepted the raw-syntax induction proofs. Native Monad bridge still OPEN.\n'
else
  printf 'BLOCKED: Agda unavailable; the proposed induction proofs are UNVERIFIED.\n' >&2
fi
# Do not run the inherited long test chain when its native prerequisites
# are absent. This is a preflight only; the inherited gate remains mandatory
# whenever a compiler/build harness is actually present.
MONAD_BIN="${MONAD_BIN:-$ROOT/build/bin/monad}"
CORE_MAKE="${CORE_MAKE:-$ROOT/make}"
if [[ ! -x "$MONAD_BIN" || ! -x "$CORE_MAKE" ]]; then
  printf 'BLOCKED: native Monad compiler or Core build harness unavailable.\n' >&2
  exit 2
fi
if bash core/tests/run_derivation_cycle25_native.sh; then
  :
else
  status=$?
  if [[ "$status" -ne 2 ]]; then
    printf 'FAIL: inherited native acceptance gate exited %s.\n' "$status" >&2
    exit 1
  fi
  printf 'BLOCKED: inherited native theorem kernel not certified.\n' >&2
  exit 2
fi
printf 'BLOCKED: Agda raw syntax is not a native dependent theorem kernel.\n' >&2
exit 2
