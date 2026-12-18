#!/usr/bin/env bash
# Local standalone session checker. Not the production monadc compiler.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
OUT="${1:-/tmp/monad-agda-session-kernel}"
"${CXX:-c++}" -std=c++17 -O2 -Wall -Wextra -Wpedantic -Werror "$HERE/session_signature_kernel.cpp" -o "$OUT"
printf '%s\n' "$OUT"
