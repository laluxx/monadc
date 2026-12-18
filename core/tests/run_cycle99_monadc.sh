#!/usr/bin/env bash
set -euo pipefail
# A passing Python source-contract suite is NOT Monad compilation.
if [[ -z "${MONAD_CYCLE99_NATIVE_DRIVER:-}" ]]; then
  echo 'BLOCKED: MONAD_CYCLE99_NATIVE_DRIVER not configured; no native monadc execution verified' >&2
  exit 2
fi
if [[ ! -x "$MONAD_CYCLE99_NATIVE_DRIVER" ]]; then
  echo 'BLOCKED: configured native driver is not executable' >&2
  exit 2
fi
exec "$MONAD_CYCLE99_NATIVE_DRIVER" \
  core/Syntax/Agda/Core/Rules/KernelCaseTyping.mon \
  core/Syntax/Agda/Core/Rules/KernelDefinitionalEquality.mon \
  core/Syntax/Agda/Core/Checkers/KernelDefinitionalChecking.mon \
  core/Syntax/Agda/Core/Checkers/KernelDependentCongruenceExamples.mon
