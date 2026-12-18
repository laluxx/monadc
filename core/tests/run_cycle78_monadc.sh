#!/usr/bin/env bash
set -euo pipefail
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
python3 -B -m unittest discover -s "$root/tests" -p 'test_cycle78*.py' -q
if ! command -v monadc >/dev/null 2>&1; then
  echo 'BLOCKED: monadc missing; source and finite-oracle tests do NOT execute Monad source.' >&2
  exit 2
fi
echo 'BLOCKED: monadc present but self-hosted kernel/type HIR bootstrap protocol not supplied.' >&2
exit 2
