#!/usr/bin/env bash
# Native syntax-law cross-check is real; the final monadc gate is distinct.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT
"${CXX:-c++}" -std=c++17 -O2 -Wall -Wextra -Wpedantic -Werror \
  "$ROOT/tests/cycle64_native_substitution_laws.cpp" -o "$TMP/subst-laws"
"$TMP/subst-laws"
PYTHONDONTWRITEBYTECODE=1 python3 -B -m unittest discover -s "$ROOT/tests" -p 'test_cycle64*.py' -v
if ! command -v monadc >/dev/null 2>&1; then
  printf '%s\n' 'BLOCKED: monadc production HIR/kernel ABI still unavailable.' >&2
else
  printf '%s\n' 'BLOCKED: monadc executable found, but no supported production ABI was supplied.' >&2
fi
exit 2
