#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
python3 -B -m unittest discover -s "$ROOT/tests" -p 'test_cycle73*.py' -q
if ! command -v monadc >/dev/null 2>&1; then
  echo 'BLOCKED: monadc not found; Cycle 73 Monad source uncompiled.' >&2
  exit 2
fi
echo 'BLOCKED: production kernel ABI and trusted inductive publication not demonstrated.' >&2
exit 2
