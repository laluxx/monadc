#!/usr/bin/env bash
# Cycle 27: reference tests alone MUST NOT certify the Monad proof kernel.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT"
python3 -B core/tests/check_cycle27_fusion.py --core "$ROOT/core"
python3 -B -m unittest discover -s core/tests -p 'test_cycle27_fusion.py' -q
python3 -B -m unittest discover -s core/tests -p 'test_cycle27_source_contract.py' -q
if command -v agda >/dev/null 2>&1; then
  agda --safe --without-K -i core/proofs core/proofs/Cycle26/Structural.agda
  agda --safe --without-K -i core/proofs core/proofs/Cycle27/Fusion.agda
  printf 'Raw structural fusion typechecked by Agda. Monad bridge is still OPEN.\n'
else
  printf 'BLOCKED: Agda missing; proposed fusion proofs remain UNCHECKED.\n' >&2
fi
# Required native compiler and Core build harness are NOT in the uploaded tree.
MONAD_BIN="${MONAD_BIN:-$ROOT/build/bin/monad}"
CORE_MAKE="${CORE_MAKE:-$ROOT/make}"
if [[ ! -x "$MONAD_BIN" || ! -x "$CORE_MAKE" ]]; then
  printf 'BLOCKED: native Monad compiler or Core build harness unavailable.\n' >&2
  exit 2
fi
if bash core/tests/run_derivation_cycle26_native.sh; then :
else
  status=$?
  if [[ "$status" -ne 2 ]]; then
    printf 'FAIL: inherited gate exited %s.\n' "$status" >&2
    exit 1
  fi
  printf 'BLOCKED: inherited native checker has not been certified.\n' >&2
  exit 2
fi
printf 'BLOCKED: raw Agda fusion is not native dependent type checking.\n' >&2
exit 2
