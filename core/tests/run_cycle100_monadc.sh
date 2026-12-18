#!/usr/bin/env bash
set -euo pipefail
# Finite-model tests do not count as successful Monad source compilation.
if [[ -z "${MONAD_CYCLE100_NATIVE_DRIVER:-}" ]]; then
  echo 'BLOCKED: MONAD_CYCLE100_NATIVE_DRIVER not configured; native monadc not verified' >&2
  exit 2
fi
if [[ ! -x "$MONAD_CYCLE100_NATIVE_DRIVER" ]]; then
  echo 'BLOCKED: configured driver is not executable' >&2
  exit 2
fi
exec "$MONAD_CYCLE100_NATIVE_DRIVER" \
  core/Syntax/Agda/Core/Rules/KernelCaseTyping.mon \
  core/Syntax/Agda/Core/Rules/KernelDefinitionalEquality.mon \
  core/Syntax/Agda/Core/Checkers/KernelFibreTransportChecking.mon \
  core/Syntax/Agda/Core/Checkers/KernelDefinitionalChecking.mon \
  core/Syntax/Agda/Core/Checkers/KernelFibreTransportExamples.mon
