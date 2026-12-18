#!/usr/bin/env bash
# Cycle 56 — native and mechanical gates are strict, NOT optional success.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
export PYTHONDONTWRITEBYTECODE=1
export PYTHONPATH="$ROOT/tests"
python3 -B -m unittest -q \
  test_cycle53_agda_modules test_cycle54_agda_scope_graph \
  test_cycle54_source_contract test_cycle55_agda_generated_namespaces \
  test_cycle55_source_contract test_cycle56_agda_dependent_modules \
  test_cycle56_contextual_publication test_cycle56_source_contract
if ! command -v monadc >/dev/null 2>&1; then
  echo 'BLOCKED (2): monadc unavailable — Cycle56 native acceptance unverified' >&2
  exit 2
fi
if [[ -z "${MONAD_NATIVE_AGDA_TELESCOPE_GATE:-}" || ! -x "${MONAD_NATIVE_AGDA_TELESCOPE_GATE:-/nonexistent}" ]]; then
  echo 'BLOCKED (2): MONAD_NATIVE_AGDA_TELESCOPE_GATE not executable' >&2
  echo 'Gate must check actual Unicode source, typed HIR, dependent substitution, independent kernel and rollback' >&2
  exit 2
fi
"$MONAD_NATIVE_AGDA_TELESCOPE_GATE" "$ROOT" \
  "$ROOT/Syntax/Agda.mon" \
  "$ROOT/Syntax/Agda/ModuleTheory.mon" \
  "$ROOT/Syntax/Agda/ScopeGraph.mon" \
  "$ROOT/Syntax/Agda/GeneratedNamespaces.mon" \
  "$ROOT/Syntax/Agda/DependentModules.mon"
if ! command -v agda >/dev/null 2>&1; then
  echo 'BLOCKED (2): agda unavailable — Cycle56 mechanization unverified' >&2
  exit 2
fi
for file in Cycle53/Presentation.agda Cycle54/ScopeGraph.agda \
            Cycle55/GeneratedNamespaces.agda Cycle56/DependentReindexing.agda; do
  agda -i "$ROOT/proofs" "$ROOT/proofs/$file"
done
