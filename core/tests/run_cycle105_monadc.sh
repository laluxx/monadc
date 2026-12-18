#!/usr/bin/env bash
# A source-contract pass is NOT a native pass; require the real compiler.
set -euo pipefail
cd "$(dirname "$0")/../.."
python3 -B core/tools/cycle105_mixed_bootstrap.py --check
if [[ -z "${MONAD_CYCLE105_NATIVE_DRIVER:-}" ]]; then
  echo 'BLOCKED: production monadc compiler/evaluator not supplied' >&2
  exit 2
fi
if [[ ! -x "$MONAD_CYCLE105_NATIVE_DRIVER" || ! -f "$MONAD_CYCLE105_NATIVE_DRIVER" ]]; then
  echo 'BLOCKED: native driver missing or not executable' >&2
  exit 2
fi
mapfile -t sources < <(python3 -B core/tools/cycle105_mixed_bootstrap.py --list)
if ! receipt="$("$MONAD_CYCLE105_NATIVE_DRIVER" \
  --stage typed-certified-iota --entry Syntax.Agda.Core.Checkers.KernelBootstrapCaseCanaries \
  --cases 14 "${sources[@]}")"; then
  echo 'FAIL: monadc compilation, native execution or conformance failed' >&2
  exit 1
fi
if [[ "$receipt" != 'MONAD_C105_NATIVE_PASS typed-certified-iota 14' ]]; then
  echo 'FAIL: invalid native receipt from compiler/evaluator' >&2
  exit 1
fi
printf '%s\n' "$receipt"
