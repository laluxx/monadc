#!/usr/bin/env bash
# Cycle 57: fail-closed reference + native acceptance gate.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
python3 -B -m unittest discover -s tests -p 'test_cycle57*.py' -q
if ! command -v monadc >/dev/null 2>&1; then
  echo 'BLOCKED: monadc unavailable; Unicode native acceptance not tested' >&2
  exit 2
fi
if ! command -v agda >/dev/null 2>&1; then
  echo 'BLOCKED: Agda unavailable; Cycle57 proof candidate not mechanically checked' >&2
  exit 2
fi
agda -i proofs proofs/Cycle57/SubstitutionNaturality.agda
# Invoke the compiler's own front end; never regard Python as a certificate.
# The specific production compiler invocation remains repository/toolchain
# dependent; fail closed until the native acceptance driver is wired.
echo 'BLOCKED: monadc native module acceptance driver not configured' >&2
exit 2
