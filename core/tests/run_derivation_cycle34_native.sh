#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
python3 -B "$ROOT/core/tests/check_cycle34_structural_completeness.py"
PYTHONPATH="$ROOT/core/tests" python3 -B -m unittest -q test_cycle34_structural_completeness test_cycle34_source_contract
if ! command -v agda >/dev/null 2>&1 || [ ! -x "$ROOT/build/bin/monad" ] || [ ! -x "$ROOT/make" ]; then
  echo 'BLOCKED (2): requires Agda and native Monad compiler/build to check indexed GADTs.'
  exit 2
fi
# Until native fixtures verify constructor interpretation, no certification.
echo 'BLOCKED (2): no production kernel certification fixture for Cycle 34.'
exit 2
