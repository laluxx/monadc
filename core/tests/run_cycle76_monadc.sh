#!/usr/bin/env bash
set -euo pipefail
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
python3 -B -m unittest discover -s "$root/tests" -p 'test_cycle76*.py' -q
if ! command -v monadc >/dev/null 2>&1; then
  echo 'BLOCKED: monadc unavailable; newly written Monad source is not compiled.' >&2
  exit 2
fi
echo 'BLOCKED: monadc exists but the authenticated compiler/kernel invocation was not supplied.' >&2
exit 2
