#!/usr/bin/env bash
set -euo pipefail
CORE="$(cd "$(dirname "$0")/.." && pwd)"
python3 -B "$CORE/tools/cycle81_core_audit.py" --strict >/dev/null
if ! command -v monadc >/dev/null 2>&1; then
  echo 'BLOCKED: production monadc executable is not present; source contracts are not native execution' >&2
  exit 2
fi
# A working compiler alone is insufficient without its known correct
# invocation/loader and an independent native proof replay entrypoint.
# The Monad Core archive contains no monadc binary or executable bootstrap.
echo 'BLOCKED: monadc exists but no verified Cycle82 compiler/rechecker invocation is integrated' >&2
exit 2
