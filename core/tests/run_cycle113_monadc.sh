#!/usr/bin/env bash
# The receipt is a compiler-driver protocol, not authenticated proof.
set -euo pipefail
cd "$(dirname "$0")/../.."
if [[ -z "${MONAD_CYCLE113_NATIVE_DRIVER:-}" ]]; then
  echo 'BLOCKED: no production monadc compile-and-execute driver' >&2
  exit 2
fi
if [[ ! -f "$MONAD_CYCLE113_NATIVE_DRIVER" || ! -x "$MONAD_CYCLE113_NATIVE_DRIVER" ]]; then
  echo 'BLOCKED: native driver must exist and be executable' >&2
  exit 2
fi
python3 -B core/tools/cycle113_lambda_domains.py --check
sources_text=$(python3 -B core/tools/cycle113_lambda_domains.py --list)
mapfile -t sources <<< "$sources_text"
if ! receipt=$("$MONAD_CYCLE113_NATIVE_DRIVER" \
    --stage converted-lambda-domains \
    --entry Syntax.Agda.Core.Checkers.KernelConvertedLambdaCanaries \
    --cases 14 "${sources[@]}"); then
  echo 'FAIL: native compilation or canary execution failed' >&2
  exit 1
fi
if [[ "$receipt" != 'MONAD_C113_NATIVE_PASS converted-lambda-domains 14' ]]; then
  echo 'FAIL: invalid native execution receipt' >&2
  exit 1
fi
printf '%s\n' "$receipt"
