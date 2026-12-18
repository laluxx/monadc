#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
python3 -B -m unittest discover -s "$ROOT/tests" -p 'test_cycle71*.py' -q
if ! command -v monadc >/dev/null 2>&1; then
  echo 'BLOCKED: monadc unavailable; Cycle 71 Monad source was not compiled.' >&2
  exit 2
fi
echo 'BLOCKED: no validated monadc Agda Core/HIR acceptance protocol supplied.' >&2
exit 2
