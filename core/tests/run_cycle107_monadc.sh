#!/usr/bin/env bash
# Native compiler acceptance is distinct from Python source-contract tests.
set -euo pipefail
cd "$(dirname "$0")/../.."
python3 -B core/tools/cycle107_neutral_case_stage.py --check
if [[ -z "${MONAD_CYCLE107_NATIVE_DRIVER:-}" ]]; then
  echo 'BLOCKED: production monadc compiler/evaluator unavailable' >&2
  exit 2
fi
if [[ ! -f "$MONAD_CYCLE107_NATIVE_DRIVER" || ! -x "$MONAD_CYCLE107_NATIVE_DRIVER" ]]; then
  echo 'BLOCKED: native compiler driver missing or not executable' >&2
  exit 2
fi
mapfile -t sources < <(python3 -B core/tools/cycle107_neutral_case_stage.py --list)
if ! receipt="$("$MONAD_CYCLE107_NATIVE_DRIVER" \
 --stage typed-neutral-case --entry Syntax.Agda.Core.Checkers.KernelNeutralCaseCanaries \
 --cases 13 "${sources[@]}")"; then
 echo 'FAIL: native compile/execute/conformance rejected' >&2
 exit 1
fi
if [[ "$receipt" != 'MONAD_C107_NATIVE_PASS typed-neutral-case 13' ]]; then
 echo 'FAIL: unexpected native acceptance receipt' >&2
 exit 1
fi
printf '%s\n' "$receipt"
