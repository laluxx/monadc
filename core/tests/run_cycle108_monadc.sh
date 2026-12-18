#!/usr/bin/env bash
# Source hashes are necessary; native compilation is a SEPARATE obligation.
set -euo pipefail
cd "$(dirname "$0")/../.."
python3 -B core/tools/cycle108_neutral_conversion.py --check
if [[ -z "${MONAD_CYCLE108_NATIVE_DRIVER:-}" ]]; then
  echo 'BLOCKED: a real monadc compile-and-run driver was not supplied' >&2
  exit 2
fi
if [[ ! -f "$MONAD_CYCLE108_NATIVE_DRIVER" || ! -x "$MONAD_CYCLE108_NATIVE_DRIVER" ]]; then
  echo 'BLOCKED: native driver must exist and be executable' >&2
  exit 2
fi
mapfile -t sources < <(python3 -B core/tools/cycle108_neutral_conversion.py --list)
if ! receipt=$("$MONAD_CYCLE108_NATIVE_DRIVER" \
    --stage typed-neutral-case-congruence \
    --entry Syntax.Agda.Core.Checkers.KernelNeutralCaseConversionCanaries \
    --cases 12 "${sources[@]}"); then
  echo 'FAIL: native compilation or conformance execution failed' >&2
  exit 1
fi
if [[ "$receipt" != 'MONAD_C108_NATIVE_PASS typed-neutral-case-congruence 12' ]]; then
  echo 'FAIL: unexpected native receipt' >&2
  exit 1
fi
printf '%s\n' "$receipt"
