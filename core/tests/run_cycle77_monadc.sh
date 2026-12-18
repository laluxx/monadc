#!/usr/bin/env bash
set -euo pipefail
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
python3 -B -m unittest discover -s "$root/tests" -p 'test_cycle77*.py' -q
if ! command -v monadc >/dev/null 2>&1; then
  echo 'BLOCKED: monadc not available; source-contract tests are not native Monad execution.' >&2
  exit 2
fi
echo 'BLOCKED: monadc is present but the compiler-owned HIR/signature bootstrap interface is unspecified.' >&2
exit 2
