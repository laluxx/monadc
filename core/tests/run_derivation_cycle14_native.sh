#!/usr/bin/env bash
# Strict release gate for the original Derivation design.
# Exit 0: ALL native acceptance criteria passed.
# Exit 1: native compiler/build present but a stage failed.
# Exit 2: the full native acceptance prerequisites are missing.
# Portable reference tests are deliberately not a substitute for this gate.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT"
# Reject an incomplete source distribution before attempting native compilation.
python3 -B core/tests/check_core_snapshot.py --core "$ROOT/core"
# Source notation is a dependency of executable law checks, not proof evidence.
python3 -B core/tests/check_derivation_laws.py --core "$ROOT/core"
MONAD_BIN="${MONAD_BIN:-$ROOT/build/bin/monad}"
CORE_MAKE="${CORE_MAKE:-$ROOT/make}"
if [[ ! -x "$MONAD_BIN" || ! -x "$CORE_MAKE" ]]; then
  printf 'BLOCKED: native derivation integration requires executable monad (%s) AND make (%s).\n' "$MONAD_BIN" "$CORE_MAKE" >&2
  exit 2
fi

# The order is the dependency order. Never skip a failing module.
modules=(
  core/Logic/Derivation.mon
  core/Logic/Derivation/Indexed.mon
  core/Logic/Derivation/Judgment.mon
  core/Logic/Derivation/Schema.mon
  core/Logic/Derivation/Admissibility.mon
  core/Logic/Derivation/Notation.mon
  core/Logic/Derivation/SymbolicSearch.mon
  core/Logic/Derivation/ConcreteSearch.mon
  core/Logic/Derivation/Refinement.mon
  core/Logic/Derivation/Navigation.mon
  core/Logic/Derivation/Session.mon
  core/Logic/Derivation/Unification.mon
  core/Logic/Derivation/Elaboration.mon
  core/Logic/Derivation/Substitution.mon
  core/Logic/Derivation/NaturalDeduction.mon
)
for source in "${modules[@]}"; do
  printf 'NATIVE CHECK: %s\n' "$source"
  "$MONAD_BIN" check "$source"
done

printf '%s\n' 'NATIVE: ordinary first-class derivation, independent check, substitution'
"$MONAD_BIN" check core/tests/derivation_cycle14_acceptance.mon
output="$("$MONAD_BIN" run core/tests/derivation_cycle14_acceptance.mon)"
# These Unicode lines are not optional; presentation is an observable contract.
grep -Fq 'Derivation' <<<"$output"
grep -Fq '└── Lambda' <<<"$output"
grep -Fq '└── Plus' <<<"$output"
grep -Fq 'IntegerLiteral' <<<"$output"
grep -Fq 'True' <<<"$output"

printf '%s\n' 'NATIVE: module-owned Unicode inference bar and schema instance'
"$MONAD_BIN" check core/tests/derivation_cycle14_unicode_schema.mon
"$MONAD_BIN" run core/tests/derivation_cycle14_unicode_schema.mon >/dev/null

printf '%s\n' 'NATIVE: forged inference rule must fail at admissibility (not syntax)'
reject_log="$(mktemp)"
trap 'rm -f "$reject_log"' EXIT
if "$MONAD_BIN" check core/tests/derivation_cycle14_reject_axiom.mon >"$reject_log" 2>&1; then
  echo 'FAILED: a counterfeit inference bar compiled successfully.' >&2
  exit 1
fi
if ! grep -Eiq 'UnadmittedRule|inadmissib|unadmitted.rule' "$reject_log"; then
  echo 'FAILED: counterfeit diagram rejected without an admissibility diagnostic.' >&2
  cat "$reject_log" >&2
  exit 1
fi

printf '%s\n' 'NATIVE: embedded proof-calculus laws'
for source in "${modules[@]}"; do
  "$MONAD_BIN" test "$source"
done

printf '%s\n' 'NATIVE: full Core regression suite'
"$CORE_MAKE" test-core

printf '%s\n' 'PASS: native indexed GADTs, Unicode reader, admissibility, proofs, and Core'
