#!/usr/bin/env bash
# Cycle 18 native/TCB gate; 0=full native success, 1=hard failure, 2=blocked.
# It deliberately depends on the existing, strict Cycle 14-17 gate.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT"
python3 -B core/tests/check_cycle18_foundations.py --core "$ROOT/core"
python3 -B -m unittest discover -s core/tests -p 'test_cycle18_natural_deduction.py' -q
MONAD_BIN="${MONAD_BIN:-$ROOT/build/bin/monad}"
CORE_MAKE="${CORE_MAKE:-$ROOT/make}"
if [[ ! -x "$MONAD_BIN" || ! -x "$CORE_MAKE" ]]; then
  printf 'BLOCKED: Cycle 18 native checker requires monad (%s) and make (%s).\n' "$MONAD_BIN" "$CORE_MAKE" >&2
  exit 2
fi
# Fail if any inherited acceptance obligation is broken.
bash core/tests/run_derivation_cycle14_native.sh
printf 'CYCLE 18: native check of intrinsic natural deduction\n'
"$MONAD_BIN" check core/Logic/Derivation/NaturalDeduction.mon
"$MONAD_BIN" check core/tests/derivation_cycle18_acceptance.mon
"$MONAD_BIN" test core/Logic/Derivation/NaturalDeduction.mon
reject_log="$(mktemp)"
trap 'rm -f "$reject_log"' EXIT
if "$MONAD_BIN" check core/tests/derivation_cycle18_reject_postulate.mon >"$reject_log" 2>&1; then
  printf 'FAIL: native checker accepted a proof of an unassumed atom.\n' >&2
  exit 1
fi
# Mere parser errors do not count as evidence of a valid indexed rejection.
if ! grep -Eiq 'type|constructor|index|scope|unification|mismatch' "$reject_log"; then
  printf 'FAIL: invalid atom rejected without an informative type diagnostic.\n' >&2
  cat "$reject_log" >&2
  exit 1
fi
printf 'PASS: Cycle 18 native proof calculus, inherited gates and counterfeit rejection\n'
