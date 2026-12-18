#!/usr/bin/env bash
# Cycle 21: a Python reference recheck does not admit native Monad theorems.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT"
python3 -B core/tests/check_cycle21_artifacts.py --core "$ROOT/core"
python3 -B -m unittest discover -s core/tests -p 'test_cycle21_artifact_reference.py' -q
python3 -B -m unittest discover -s core/tests -p 'test_cycle21_source_contract.py' -q
python3 -B -m unittest discover -s core/tests -p 'test_cycle21_cli.py' -q
if bash core/tests/run_derivation_cycle20_native.sh; then
  :
else
  status=$?
  if [[ "$status" -ne 2 ]]; then
    echo "FAIL: inherited native gate failed unexpectedly with status $status." >&2
    exit 1
  fi
  printf 'BLOCKED: inherited native Cycle 20 checker unavailable or incomplete.\n' >&2
  exit 2
fi
# Even if the compiler is present, there is as yet NO native artifact decoder
# plus independently implemented theorem checker. Never promote a Python model.
printf 'BLOCKED: no independently trusted native kernel admission of canonical closed artifacts.\n' >&2
exit 2
