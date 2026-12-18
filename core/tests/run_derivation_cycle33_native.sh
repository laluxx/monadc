#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
python3 -B "$ROOT/core/tests/check_cycle33_module_ownership.py"
PYTHONPATH="$ROOT/core/tests" python3 -B -m unittest -q test_cycle33_module_ownership test_cycle33_structural_injection
if ! command -v agda >/dev/null 2>&1 || [ ! -x "$ROOT/build/bin/monad" ] || [ ! -x "$ROOT/make" ]; then
  echo 'BLOCKED (2): Agda and native Monad compiler/build are required to certify GADTs.'
  exit 2
fi
# Native integration is not yet specified with a canonical executable proof fixture.
echo 'BLOCKED (2): no native typechecking/certification fixture for the GADT surface.'
exit 2
