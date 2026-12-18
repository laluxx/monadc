#!/usr/bin/env bash
# Cycle 86 native acceptance is NEVER inferred from Python tests.
set -euo pipefail
CORE="$(cd "$(dirname "$0")/.." && pwd)"
python3 -B "$CORE/tools/cycle81_core_audit.py" --strict >/dev/null
if ! command -v monadc >/dev/null 2>&1; then
  echo 'BLOCKED: monadc not available; no Monad source compiled or executed' >&2
  exit 2
fi
if [[ -z "${MONAD_CYCLE86_NATIVE_DRIVER:-}" || ! -x "${MONAD_CYCLE86_NATIVE_DRIVER:-}" ]]; then
  echo 'BLOCKED: configure executable MONAD_CYCLE86_NATIVE_DRIVER with a real monadc invocation' >&2
  exit 2
fi
# Compile and run this MONAD module. All two positive reports MUST accept,
# and all 13 negative reports MUST reject; otherwise native gate fails.
"$MONAD_CYCLE86_NATIVE_DRIVER" "$CORE/Syntax/Agda/Core/Checkers/KernelNativeTelescopeExamples.mon"
