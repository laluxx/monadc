#!/usr/bin/env bash
# Cycle 85: real native proof-producing lambda/ADT acceptance gate.
set -euo pipefail
CORE="$(cd "$(dirname "$0")/.." && pwd)"
python3 -B "$CORE/tools/cycle81_core_audit.py" --strict >/dev/null
if ! command -v monadc >/dev/null 2>&1; then
  echo 'BLOCKED: monadc not available; no Monad source compiled or executed' >&2
  exit 2
fi
if [[ -z "${MONAD_CYCLE85_NATIVE_DRIVER:-}" || ! -x "${MONAD_CYCLE85_NATIVE_DRIVER:-}" ]]; then
  echo 'BLOCKED: configure executable MONAD_CYCLE85_NATIVE_DRIVER for this compiler version' >&2
  exit 2
fi
# Driver contract: use monadc to compile and run KernelNativeExamples.mon;
# verify native-positive-report succeeds and all 8 negative reports reject.
# A text grep, static fixture inspection, or Python model is not an acceptance.
"$MONAD_CYCLE85_NATIVE_DRIVER" "$CORE/Syntax/Agda/Core/Checkers/KernelNativeExamples.mon"
