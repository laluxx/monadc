#!/usr/bin/env bash
# Cycle 28: the reference agreement is NOT authority for a native Proof.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT"
python3 -B core/tests/check_cycle28_typed_contexts.py --core "$ROOT/core"
python3 -B -m unittest discover -s core/tests -p 'test_cycle28_typed_telescope.py' -q
python3 -B -m unittest discover -s core/tests -p 'test_cycle28_source_contract.py' -q
if command -v agda >/dev/null 2>&1; then
  agda --safe --without-K -i core/proofs core/proofs/Cycle26/Structural.agda
  agda --safe --without-K -i core/proofs core/proofs/Cycle27/Fusion.agda
  agda --safe --without-K -i core/proofs core/proofs/Cycle28/TypedContexts.agda
  printf 'Agda submissions typechecked. Monad/native bridge remains OPEN.\n'
else
  printf 'BLOCKED: Agda unavailable; source proof candidates remain UNCHECKED.\n' >&2
fi
MONAD_BIN="${MONAD_BIN:-$ROOT/build/bin/monad}"
CORE_MAKE="${CORE_MAKE:-$ROOT/make}"
if [[ ! -x "$MONAD_BIN" || ! -x "$CORE_MAKE" ]]; then
  printf 'BLOCKED: Monad native compiler or Core build harness unavailable.\n' >&2
  exit 2
fi
# Even when the prerequisites are installed, a reference witness cannot
# be promoted to native kernel certification without a separate bridge.
printf 'BLOCKED: trusted dependent native kernel bridge remains OPEN.\n' >&2
exit 2
