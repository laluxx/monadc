#!/usr/bin/env bash
# No simulated compiler receipt: require real native compilation and execution.
set -euo pipefail
cd "$(dirname "$0")/../.."
python3 -B core/tools/cycle109_branch_congruence.py --check
if [[ -z "${MONAD_CYCLE109_NATIVE_DRIVER:-}" ]]; then
  echo 'BLOCKED: no production monadc compile-and-execute driver' >&2
  exit 2
fi
if [[ ! -f "$MONAD_CYCLE109_NATIVE_DRIVER" || ! -x "$MONAD_CYCLE109_NATIVE_DRIVER" ]]; then
  echo 'BLOCKED: the native driver must exist and be executable' >&2
  exit 2
fi
mapfile -t sources < <(python3 -B core/tools/cycle109_branch_congruence.py --list)
if ! receipt=$("$MONAD_CYCLE109_NATIVE_DRIVER" \
    --stage dependent-pointwise-branch-congruence \
    --entry Syntax.Agda.Core.Checkers.KernelBranchCongruenceCanaries \
    --cases 11 "${sources[@]}"); then
  echo 'FAIL: native compiler or conformance execution failed' >&2
  exit 1
fi
if [[ "$receipt" != 'MONAD_C109_NATIVE_PASS dependent-pointwise-branch-congruence 11' ]]; then
  echo 'FAIL: invalid native acceptance receipt' >&2
  exit 1
fi
printf '%s\n' "$receipt"
