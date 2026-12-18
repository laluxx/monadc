#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
python3 -B "$ROOT/tests/check_cycle36_canonical.py"
if ! command -v monadc >/dev/null 2>&1 || ! command -v agda >/dev/null 2>&1; then
  echo 'BLOCKED: Cycle 36 requires native monadc and Agda proof checking.' >&2
  exit 2
fi
# Even tool availability is insufficient: the kernel acceptance harness
# must certify GADT refinements, clause coverage and dependent proofs.
echo 'BLOCKED: native Cycle 36 kernel acceptance harness not yet wired.' >&2
exit 2
