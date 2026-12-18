#!/usr/bin/env bash
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
CORE="$(cd "$HERE/.." && pwd)"
python3 -B "$HERE/check_cycle40_universe.py"
if command -v agda >/dev/null 2>&1; then
  agda --safe --without-K -i "$CORE/proofs" "$CORE/proofs/Cycle40/UniverseMax.agda"
else
  echo 'BLOCKED (2): Agda is unavailable; universe-algebra theorem candidates unchecked.' >&2
  exit 2
fi
if command -v monadc >/dev/null 2>&1; then
  echo 'BLOCKED (2): Cycle 40 requires an integrated native typechecking/kernel acceptance harness, not merely monadc presence.' >&2
  exit 2
else
  echo 'BLOCKED (2): native Monad compiler unavailable.' >&2
  exit 2
fi
