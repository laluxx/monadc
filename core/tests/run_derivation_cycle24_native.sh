#!/usr/bin/env bash
# Cycle 24: finite metatheory checks cannot certify Monad's native proof kernel.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT"
python3 -B core/tests/check_cycle24_metatheory.py --core "$ROOT/core"
python3 -B -m unittest discover -s core/tests -p 'test_cycle24_structural_laws.py' -q
python3 -B -m unittest discover -s core/tests -p 'test_cycle24_typed_reduction.py' -q
python3 -B -m unittest discover -s core/tests -p 'test_cycle24_source_contract.py' -q
if bash core/tests/run_derivation_cycle23_native.sh; then
  :
else
  status=$?
  if [[ "$status" -ne 2 ]]; then
    printf 'FAIL: inherited native gate exited %s.\n' "$status" >&2
    exit 1
  fi
  printf 'BLOCKED: inherited native theorem checker is not certified.\n' >&2
  exit 2
fi
printf 'BLOCKED: Cycle 24 finite witnesses do not constitute a universal proof or native certification.\n' >&2
exit 2
