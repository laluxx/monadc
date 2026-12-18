#!/usr/bin/env bash
# Cycle 22: never confuse differential reference agreement with kernel proof.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT"
python3 -B core/tests/check_cycle22_independence.py --core "$ROOT/core"
python3 -B -m unittest discover -s core/tests -p 'test_cycle22_independent_kernel.py' -q
python3 -B -m unittest discover -s core/tests -p 'test_cycle22_source_contract.py' -q
python3 -B core/tests/review_kernel_artifact_dual.py core/tests/fixtures/cycle21-identity.json
if bash core/tests/run_derivation_cycle21_native.sh; then
  :
else
  code=$?
  if [[ "$code" -ne 2 ]]; then
    printf 'FAIL: prior native gate exited unexpectedly: %s\n' "$code" >&2
    exit 1
  fi
  printf 'BLOCKED: inherited native kernel integration unavailable.\n' >&2
  exit 2
fi
# Even when the inherited gate improves, BOTH Python reference models are
# inadequate to grant privileged theorem admission. A different native proof
# checker, private checked constructors, and compiler-observed tests are needed.
printf 'BLOCKED: no independent, native, audited dependent theorem kernel.\n' >&2
exit 2
