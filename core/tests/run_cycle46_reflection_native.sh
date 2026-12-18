#!/usr/bin/env bash
# Native acceptance gate: fail closed if monadc/Agda are missing.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
python3 -m unittest discover -s tests -p 'test_cycle46_reflection_*.py' -q
python3 tools/align_gadt_constructors.py --check
MONADC="${MONADC:-monadc}"
if ! command -v "$MONADC" >/dev/null 2>&1; then
  echo 'BLOCKED (2): production monadc not available; reflection NOT native-certified.' >&2
  exit 2
fi
# No fabricated invocation: exact compiler build harness and native target
# contract must be supplied by the full monadc checkout.
if [[ ! -f "$ROOT/tests/run_derivation_cycle21_native.sh" ]]; then
  echo 'BLOCKED (2): native build harness unavailable.' >&2
  exit 2
fi
echo 'BLOCKED (2): no validated native reflection test harness yet.' >&2
exit 2
