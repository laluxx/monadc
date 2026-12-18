#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
python3 -B "$ROOT/tests/check_cycle37_agda_style.py"
if ! command -v agda >/dev/null 2>&1; then
  echo 'BLOCKED: Agda unavailable; Cycle 37 theorems not mechanically checked.' >&2
  exit 2
fi
# Only the Agda typecheck can discharge the submitted proof candidates.
agda --safe --without-K -i "$ROOT/proofs" "$ROOT/proofs/Cycle37/Puncture.agda"
if ! command -v monadc >/dev/null 2>&1; then
  echo 'BLOCKED: production monadc unavailable.' >&2
  exit 2
fi
# Even compiler presence is not proof of native dependent kernel acceptance.
echo 'BLOCKED: native kernel acceptance harness not provided.' >&2
exit 2
