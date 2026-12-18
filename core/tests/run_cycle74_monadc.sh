#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
python3 -B -m unittest discover -s "$ROOT/tests" -p 'test_cycle74*.py' -q
if ! command -v monadc >/dev/null 2>&1; then
  echo 'BLOCKED: monadc unavailable; Cycle 74 mathematical Monad source not compiled.' >&2
  exit 2
fi
echo 'BLOCKED: proof-producing indexed constructor admission and TyCase integration not certified by production monadc.' >&2
exit 2
