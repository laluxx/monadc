#!/usr/bin/env bash
# This gate is NOT passed by Python reference success alone.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
export PYTHONDONTWRITEBYTECODE=1
export PYTHONPATH="$ROOT/tests"
python3 -B -m unittest -q test_cycle52_convergence test_cycle52_source_contract
python3 -B "$ROOT/tools/align_gadt_constructors.py" --check
if ! command -v monadc >/dev/null 2>&1; then
  echo 'BLOCKED (2): monadc unavailable; native modal convergence not certified' >&2
  exit 2
fi
if [[ -z "${MONAD_NATIVE_MODAL_GATE:-}" || ! -x "${MONAD_NATIVE_MODAL_GATE:-/nonexistent}" ]]; then
  echo 'BLOCKED (2): MONAD_NATIVE_MODAL_GATE must run real native compile/HIR/kernel acceptance' >&2
  exit 2
fi
"$MONAD_NATIVE_MODAL_GATE" "$ROOT" \
  "$ROOT/tests/fixtures/cycle52/eval-unit.json" \
  "$ROOT/tests/fixtures/cycle52/reject-false-proof.json"
