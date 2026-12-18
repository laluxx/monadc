#!/usr/bin/env bash
# Build outside the source tree; never install a fake monadc binary.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
OUT="${1:-/tmp/monad-agda-independent-kernel}"
"${CXX:-c++}" -std=c++17 -O2 -Wall -Wextra -Wpedantic -Werror "$HERE/independent_kernel.cpp" -o "$OUT"
printf '%s\n' "$OUT"
