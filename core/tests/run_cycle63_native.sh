#!/usr/bin/env bash
# Compile and test the standalone native session; FAIL-CLOSED on production gate.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
CORE="$(cd "$HERE/.." && pwd)"
OUT="$(mktemp -d)"
trap 'rm -rf "$OUT"' EXIT
"$CORE/Syntax/Agda/native/build_session.sh" "$OUT/monad-agda-session"
PYTHONDONTWRITEBYTECODE=1 python3 -B -m unittest discover -s "$HERE" -p 'test_cycle63*.py' -v
if command -v monadc >/dev/null 2>&1; then
  printf '%s\n' 'BLOCKED: monadc detected, but no production HIR/kernel ABI integration is installed.' >&2
else
  printf '%s\n' 'BLOCKED: production monadc unavailable; standalone session is NOT kernel authority.' >&2
fi
exit 2
