#!/usr/bin/env bash
# Fail closed until a real monadc driver compiles and executes the Monad code.
set -euo pipefail
cd "$(dirname "$0")/../.."
python3 -B core/tools/cycle106_scrutinee_stage.py --check
if [[ -z "${MONAD_CYCLE106_NATIVE_DRIVER:-}" ]]; then
  echo 'BLOCKED: production monadc compiler/evaluator unavailable' >&2
  exit 2
fi
if [[ ! -f "$MONAD_CYCLE106_NATIVE_DRIVER" || ! -x "$MONAD_CYCLE106_NATIVE_DRIVER" ]]; then
  echo 'BLOCKED: native compiler driver missing or not executable' >&2
  exit 2
fi
mapfile -t sources < <(python3 -B core/tools/cycle106_scrutinee_stage.py --list)
if ! receipt="$("$MONAD_CYCLE106_NATIVE_DRIVER" \
  --stage typed-case-scrutinee --entry Syntax.Agda.Core.Checkers.KernelScrutineeExposureCanaries \
  --cases 12 "${sources[@]}")"; then
  echo 'FAIL: native compile/execute/conformance did not succeed' >&2
  exit 1
fi
if [[ "$receipt" != 'MONAD_C106_NATIVE_PASS typed-case-scrutinee 12' ]]; then
  echo 'FAIL: unexpected native acceptance receipt' >&2
  exit 1
fi
printf '%s\n' "$receipt"
