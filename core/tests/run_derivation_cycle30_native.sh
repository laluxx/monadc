#!/usr/bin/env bash
# Cycle 30 is a library/research milestone, not a production proof issuer.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT"
python3 -B core/tests/check_cycle30_embeddings.py --core "$ROOT/core"
PYTHONDONTWRITEBYTECODE=1 python3 -B -m unittest discover -s core/tests -p 'test_cycle30_*.py' -q
if command -v agda >/dev/null 2>&1; then
  agda --safe --without-K -i core/proofs core/proofs/Cycle29/Injections.agda
  agda --safe --without-K -i core/proofs core/proofs/Cycle30/Embeddings.agda
else
  printf 'BLOCKED: Agda not installed; proof submissions UNCHECKED.\n' >&2
fi
MONAD_BIN="${MONAD_BIN:-$ROOT/build/bin/monad}"
CORE_MAKE="${CORE_MAKE:-$ROOT/make}"
if [[ ! -x "$MONAD_BIN" || ! -x "$CORE_MAKE" ]]; then
  printf 'BLOCKED: production Monad compiler / native core harness unavailable.\n' >&2
  exit 2
fi
printf 'BLOCKED: kernel-certified totality, dependent-context preservation, and proof boundary OPEN.\n' >&2
exit 2
