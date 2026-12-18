#!/usr/bin/env bash
# Cycle 55: fail closed on native compilation and proof checking.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
export PYTHONDONTWRITEBYTECODE=1
export PYTHONPATH="$ROOT/tests"
python3 -B -m unittest -q \
  test_cycle53_agda_modules test_cycle54_agda_scope_graph \
  test_cycle54_source_contract test_cycle55_agda_generated_namespaces \
  test_cycle55_source_contract
if ! command -v monadc >/dev/null 2>&1; then
  echo 'BLOCKED (2): monadc unavailable — no native Cycle55 acceptance' >&2
  exit 2
fi
if [[ -z "${MONAD_NATIVE_AGDA_GENERATED_GATE:-}" || ! -x "${MONAD_NATIVE_AGDA_GENERATED_GATE:-/nonexistent}" ]]; then
  echo 'BLOCKED (2): MONAD_NATIVE_AGDA_GENERATED_GATE is not an executable' >&2
  echo 'Gate must compile actual Unicode Monad, inspect typed HIR and recheck independently' >&2
  exit 2
fi
"$MONAD_NATIVE_AGDA_GENERATED_GATE" "$ROOT" \
  "$ROOT/Syntax/Agda.mon" "$ROOT/Syntax/Agda/ModuleTheory.mon" \
  "$ROOT/Syntax/Agda/ScopeGraph.mon" "$ROOT/Syntax/Agda/GeneratedNamespaces.mon"
if ! command -v agda >/dev/null 2>&1; then
  echo 'BLOCKED (2): agda unavailable — Cycle55 proof candidate unverified' >&2
  exit 2
fi
for proof in Cycle53/Presentation.agda Cycle54/ScopeGraph.agda Cycle55/GeneratedNamespaces.agda; do
  agda -i "$ROOT/proofs" "$ROOT/proofs/$proof"
done
