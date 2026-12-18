#!/usr/bin/env bash
# Cycle 31: source-only real finite-map refactor; not trusted proof certification.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT"
python3 -B core/tests/check_cycle29_injections.py
python3 -B core/tests/check_cycle30_embeddings.py
python3 -B core/tests/check_cycle31_refactor.py
PYTHONDONTWRITEBYTECODE=1 python3 -B -m unittest discover -s core/tests -p 'test_cycle29_*.py' -q
PYTHONDONTWRITEBYTECODE=1 python3 -B -m unittest discover -s core/tests -p 'test_cycle30_*.py' -q
PYTHONDONTWRITEBYTECODE=1 python3 -B -m unittest discover -s core/tests -p 'test_cycle31_*.py' -q
# A Python reference test cannot certify Monad source semantics.
# To avoid false positive status, this research/native gate stays BLOCKED.
if ! command -v agda >/dev/null 2>&1; then
  printf 'BLOCKED: Agda proof candidates from Cycles 29-30 not checked.\n' >&2
fi
MONAD_BIN="${MONAD_BIN:-$ROOT/build/bin/monad}"
if [[ ! -x "$MONAD_BIN" ]]; then
  printf 'BLOCKED: native Monad compiler is absent.\n' >&2
fi
printf 'BLOCKED: prove native finite algebra, dependent context transport, and totality.\n' >&2
exit 2
