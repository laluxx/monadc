#!/usr/bin/env bash
# Cycle 19 native investigation: 0 reserved for a COMPLETE verified kernel,
# 1 hard failure, 2 unavailable/incomplete proof verification.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT"
python3 -B core/tests/check_cycle19_dependent.py --core "$ROOT/core"
python3 -B -m unittest discover -s core/tests -p 'test_cycle19_dependent_core.py' -q
# Source-mutation tests run by package preflight, not recursively here.
MONAD_BIN="${MONAD_BIN:-$ROOT/build/bin/monad}"
CORE_MAKE="${CORE_MAKE:-$ROOT/make}"
if [[ ! -x "$MONAD_BIN" || ! -x "$CORE_MAKE" ]]; then
  printf 'BLOCKED: Cycle 19 native checker needs monad (%s) and make (%s).\n' "$MONAD_BIN" "$CORE_MAKE" >&2
  exit 2
fi
bash core/tests/run_derivation_cycle18_native.sh
"$MONAD_BIN" check core/Logic/Derivation/DependentCore.mon
"$MONAD_BIN" check core/tests/derivation_cycle19_acceptance.mon
reject_log="$(mktemp)"
trap 'rm -f "$reject_log"' EXIT
if "$MONAD_BIN" check core/tests/derivation_cycle19_reject_shape.mon >"$reject_log" 2>&1; then
  echo 'FAIL: raw candidate constructor argument type mismatch was accepted.' >&2
  exit 1
fi
if ! grep -Eiq 'type|constructor|mismatch|unification' "$reject_log"; then
  echo 'FAIL: invalid shape rejected without semantic type diagnostic.' >&2
  cat "$reject_log" >&2
  exit 1
fi
# We have no native DCExpr -> dependent judgment checker in this source tree.
# Do not return success for mere parsing/typechecking of the raw AST.
printf 'BLOCKED: Cycle 19 native raw AST compiled, but no independent native dependent kernel currently checks DCExpr judgments, J or conversion.\n' >&2
exit 2
