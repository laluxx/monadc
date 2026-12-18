#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
python3 -B -m unittest discover -s "$ROOT/tests" -p 'test_cycle70*.py' -q
if ! command -v monadc >/dev/null 2>&1; then
  echo 'BLOCKED: monadc unavailable; Monad-written Agda Core not native accepted.' >&2
  exit 2
fi
# No documented kernel/HIR API has been provided: never guess CLI flags or
# interpret a process exit code from an unknown command as trusted admission.
echo 'BLOCKED: monadc exists but the Cycle 70 native acceptance protocol is not configured.' >&2
exit 2
