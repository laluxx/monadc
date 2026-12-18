#!/usr/bin/env bash
# Cycle 29: finite injection evidence is not native theorem authority.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT"
python3 -B core/tests/check_cycle29_injections.py --core "$ROOT/core"
python3 -B -m unittest discover -s core/tests -p 'test_cycle29_injections.py' -q
python3 -B -m unittest discover -s core/tests -p 'test_cycle29_source_contract.py' -q
if command -v agda >/dev/null 2>&1; then
  agda --safe --without-K -i core/proofs core/proofs/Cycle29/Injections.agda
else
  printf 'BLOCKED: Agda unavailable, total-injection proof submission UNCHECKED.\n' >&2
fi
MONAD_BIN="${MONAD_BIN:-$ROOT/build/bin/monad}"
CORE_MAKE="${CORE_MAKE:-$ROOT/make}"
if [[ ! -x "$MONAD_BIN" || ! -x "$CORE_MAKE" ]]; then
  printf 'BLOCKED: Monad compiler or native Core harness unavailable.\n' >&2
  exit 2
fi
printf 'BLOCKED: native totality/effect checker and proof certification bridge OPEN.\n' >&2
exit 2
