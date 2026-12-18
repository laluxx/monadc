#!/usr/bin/env bash
set -euo pipefail
CORE="$(cd "$(dirname "$0")/.." && pwd)"
python3 -B "$CORE/tools/cycle81_core_audit.py" --strict >/dev/null
if ! command -v monadc >/dev/null 2>&1; then
  echo 'BLOCKED: production monadc not found; Cycle83 Monad source was not compiled' >&2
  exit 2
fi
# Do not guess a CLI. The standalone core archive lacks the production
# compiler's entrypoint and a verified invocation of the Monad-owned checker.
echo 'BLOCKED: monadc found but no verified native proof replay driver is supplied' >&2
exit 2
