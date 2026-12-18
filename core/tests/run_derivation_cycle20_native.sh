#!/usr/bin/env bash
# Cycle 20: source-model checks are NOT equivalent to a trusted theorem checker.
# Success (0) is reserved for complete native independent proof checking;
# absent compiler or native trust boundary is BLOCKED (2).
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT"
python3 -B core/tests/check_cycle20_scoped.py --core "$ROOT/core"
python3 -B -m unittest discover -s core/tests -p 'test_cycle20_scoped_kernel.py' -q
python3 -B -m unittest discover -s core/tests -p 'test_cycle20_named_lowering.py' -q
python3 -B -m unittest discover -s core/tests -p 'test_cycle20_source_contract.py' -q
MONAD_BIN="${MONAD_BIN:-$ROOT/build/bin/monad}"
CORE_MAKE="${CORE_MAKE:-$ROOT/make}"
if [[ ! -x "$MONAD_BIN" || ! -x "$CORE_MAKE" ]]; then
  printf 'BLOCKED: Cycle 20 needs native Monad compiler and make (%s, %s).\n' "$MONAD_BIN" "$CORE_MAKE" >&2
  exit 2
fi
"$MONAD_BIN" check core/Logic/Derivation/ScopedKernel.mon
"$MONAD_BIN" check core/tests/derivation_cycle20_acceptance.mon
reject_log="$(mktemp)"
trap 'rm -f "$reject_log"' EXIT
if "$MONAD_BIN" check core/tests/derivation_cycle20_reject_scope.mon >"$reject_log" 2>&1; then
  echo 'FAIL: native compiler accepted a variable into an empty Fin Z scope.' >&2
  exit 1
fi
if ! grep -Eiq 'type|constructor|Fin|mismatch|unification|index' "$reject_log"; then
  echo 'FAIL: invalid Fin Z shape rejected without semantic indexed-type diagnostic.' >&2
  cat "$reject_log" >&2
  exit 1
fi
if bash core/tests/run_derivation_cycle19_native.sh; then
  :
else
  status=$?
  # The prior gate is itself incomplete: do not silently promote failure.
  echo "BLOCKED: inherited Cycle 19 native gate unavailable/incomplete (status $status)." >&2
  exit 2
fi
printf 'BLOCKED: no independent NATIVE checker for SCExpr Γ ⊢ t : A and definitional equality.\n' >&2
exit 2
