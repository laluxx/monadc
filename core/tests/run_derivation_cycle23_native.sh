#!/usr/bin/env bash
# Cycle 23: structural metatheory references do NOT confer theorem authority.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT"
python3 -B core/tests/check_cycle23_context_morphisms.py --core "$ROOT/core"
python3 -B -m unittest discover -s core/tests -p 'test_cycle23_context_morphisms.py' -q
python3 -B -m unittest discover -s core/tests -p 'test_cycle23_source_contract.py' -q
if bash core/tests/run_derivation_cycle22_native.sh; then
  :
else
  status=$?
  if [[ "$status" -ne 2 ]]; then
    printf 'FAIL: inherited native proof gate exited %s.\n' "$status" >&2
    exit 1
  fi
  printf 'BLOCKED: inherited native proof kernel remains unavailable.\n' >&2
  exit 2
fi
# Even if the inherited gate becomes available, finite Python tests are
# not inductive proofs of substitution, subject reduction or normalization.
printf 'BLOCKED: native compiled context morphisms and mechanized metatheory not certified.\n' >&2
exit 2
