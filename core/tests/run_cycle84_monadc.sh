#!/usr/bin/env bash
# Cycle 84 native acceptance. A source-contract result is never a native pass.
set -euo pipefail
CORE="$(cd "$(dirname "$0")/.." && pwd)"
python3 -B "$CORE/tools/cycle81_core_audit.py" --strict >/dev/null
if ! command -v monadc >/dev/null 2>&1; then
  echo 'BLOCKED: monadc not available; no Monad source compiled or executed' >&2
  exit 2
fi
if [[ -z "${MONAD_CYCLE84_NATIVE_DRIVER:-}" ]]; then
  echo 'BLOCKED: monadc exists but verified CLI and Cycle84 native driver are not configured' >&2
  echo 'Set MONAD_CYCLE84_NATIVE_DRIVER to an executable that compiles and runs the Monad fixtures using monadc.' >&2
  exit 2
fi
if [[ ! -x "$MONAD_CYCLE84_NATIVE_DRIVER" ]]; then
  echo 'BLOCKED: configured Cycle84 native driver is not executable' >&2
  exit 2
fi
# The driver must independently compile, execute, and verify the positive
# and eight negative Monad fixtures. No printf-based success proxy is valid.
"$MONAD_CYCLE84_NATIVE_DRIVER" "$CORE/Syntax/Agda/Core/Checkers/KernelTypedExamples.mon"
