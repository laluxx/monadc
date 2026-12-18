#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
python3 -B "$ROOT/core/tests/check_cycle35_synthesis.py"
PYTHONPATH="$ROOT/core/tests" python3 -B -m unittest -q \
  test_cycle35_native_synthesis test_cycle35_source_contract
if ! command -v agda >/dev/null 2>&1 || [ ! -x "$ROOT/build/bin/monad" ] || [ ! -x "$ROOT/make" ]; then
  echo 'BLOCKED (2): Agda and the production Monad compiler/build are required.'
  exit 2
fi
# A native fixture must check indexed constructor refinement, method
# dispatch, termination/effects, and accepted proof terms before success.
echo 'BLOCKED (2): native proof/kernel acceptance fixture not yet supplied.'
exit 2
