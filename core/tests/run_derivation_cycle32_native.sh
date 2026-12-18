#!/usr/bin/env bash
# Cycle 32: reference source tests do not constitute trusted kernel admission.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT"
python3 -B core/tests/check_cycle29_injections.py
python3 -B core/tests/check_cycle30_embeddings.py
python3 -B core/tests/check_cycle31_refactor.py
python3 -B core/tests/check_cycle32_setoids.py
for n in 29 30 31 32; do
  PYTHONDONTWRITEBYTECODE=1 python3 -B -m unittest discover -s core/tests -p "test_cycle${n}_*.py" -q
done
if ! command -v agda >/dev/null 2>&1; then
  printf 'BLOCKED: Agda proof candidates have not been mechanically checked.\n' >&2
fi
if [[ ! -x "${MONAD_BIN:-$ROOT/build/bin/monad}" ]]; then
  printf 'BLOCKED: native Monad compiler is absent.\n' >&2
fi
printf 'BLOCKED: proof-valued quotient construction and native admission still OPEN.\n' >&2
exit 2
