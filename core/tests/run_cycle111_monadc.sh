#!/usr/bin/env bash
# Compile AND execute all Monad canaries. This is not a source-contract gate.
set -euo pipefail
cd "$(dirname "$0")/../.."
python3 -B core/tools/cycle111_case_cube.py --check
if [[ -z "${MONAD_CYCLE111_NATIVE_DRIVER:-}" ]]; then
  echo 'BLOCKED: no production monadc compile-and-execute driver' >&2
  exit 2
fi
if [[ ! -f "$MONAD_CYCLE111_NATIVE_DRIVER" || ! -x "$MONAD_CYCLE111_NATIVE_DRIVER" ]]; then
  echo 'BLOCKED: native driver must be an existing executable file' >&2
  exit 2
fi
mapfile -t sources < <(python3 -B core/tools/cycle111_case_cube.py --list)
if ! receipt=$("$MONAD_CYCLE111_NATIVE_DRIVER" \
    --stage canonical-three-axis-case-congruence \
    --entry Syntax.Agda.Core.Checkers.KernelCaseCongruenceCubeCanaries \
    --cases 18 "${sources[@]}"); then
  echo 'FAIL: native compile-and-execute stage failed' >&2
  exit 1
fi
if [[ "$receipt" != 'MONAD_C111_NATIVE_PASS canonical-three-axis-case-congruence 18' ]]; then
  echo 'FAIL: invalid native stage receipt' >&2
  exit 1
fi
printf '%s\n' "$receipt"
