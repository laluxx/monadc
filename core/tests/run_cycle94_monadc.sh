#!/usr/bin/env bash
set -euo pipefail

# The native gate is intentionally fail-closed: source-contract tests are
# NOT a replacement for compilation, evaluation, and independent replay.
if [[ -z "${MONAD_CYCLE94_NATIVE_DRIVER:-}" ]]; then
  echo 'BLOCKED: MONAD_CYCLE94_NATIVE_DRIVER is unset; native monadc execution was not verified.' >&2
  exit 2
fi
if [[ ! -x "$MONAD_CYCLE94_NATIVE_DRIVER" ]]; then
  echo 'BLOCKED: MONAD_CYCLE94_NATIVE_DRIVER is not executable.' >&2
  exit 2
fi
exec "$MONAD_CYCLE94_NATIVE_DRIVER" "$(cd "$(dirname "$0")/.." && pwd)" \
  'Syntax.Agda.Core.Checkers.KernelFusionExamples'
