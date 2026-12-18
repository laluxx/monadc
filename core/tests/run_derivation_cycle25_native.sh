#!/usr/bin/env bash
# Cycle 25: finite dual-checker observations are never native Proof evidence.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT"
python3 -B core/tests/check_cycle25_preservation.py --core "$ROOT/core"
python3 -B -m unittest discover -s core/tests -p 'test_cycle25_preservation.py' -q
python3 -B -m unittest discover -s core/tests -p 'test_cycle25_source_contract.py' -q
if bash core/tests/run_derivation_cycle24_native.sh; then
  :
else
  status=$?
  if [[ "$status" -ne 2 ]]; then
    printf 'FAIL: inherited native gate exited %s.\n' "$status" >&2
    exit 1
  fi
  printf 'BLOCKED: inherited theorem kernel is not certified.\n' >&2
  exit 2
fi
printf 'BLOCKED: Cycle 25 open dual checks do not imply native theorem certification.\n' >&2
exit 2
