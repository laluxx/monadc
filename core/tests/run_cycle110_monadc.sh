#!/usr/bin/env bash
# Requires a real production compiler AND execution of the generated Monad suite.
# Never accept a source-contract test or Python reference model as a native pass.
set -euo pipefail
cd "$(dirname "$0")/../.."
python3 -B core/tools/cycle110_motive_congruence.py --check
if [[ -z "${MONAD_CYCLE110_NATIVE_DRIVER:-}" ]]; then
  echo 'BLOCKED: no production monadc compile-and-execute driver' >&2
  exit 2
fi
if [[ ! -f "$MONAD_CYCLE110_NATIVE_DRIVER" || ! -x "$MONAD_CYCLE110_NATIVE_DRIVER" ]]; then
  echo 'BLOCKED: native driver must be an existing executable file' >&2
  exit 2
fi
mapfile -t sources < <(python3 -B core/tools/cycle110_motive_congruence.py --list)
if ! receipt=$("$MONAD_CYCLE110_NATIVE_DRIVER" \
    --stage canonical-dependent-motive-congruence \
    --entry Syntax.Agda.Core.Checkers.KernelMotiveCongruenceCanaries \
    --cases 13 "${sources[@]}"); then
  echo 'FAIL: production compilation or conformance execution failed' >&2
  exit 1
fi
if [[ "$receipt" != 'MONAD_C110_NATIVE_PASS canonical-dependent-motive-congruence 13' ]]; then
  echo 'FAIL: invalid native acceptance receipt' >&2
  exit 1
fi
printf '%s\n' "$receipt"
