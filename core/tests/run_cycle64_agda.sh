#!/usr/bin/env bash
# Strict mechanical proof gate. Exit 2 when the toolchain is unavailable.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
if ! command -v agda >/dev/null 2>&1; then
  printf '%s\n' 'BLOCKED: Agda executable absent; proof candidates NOT typechecked.' >&2
  exit 2
fi
agda --version
for file in \
    "$ROOT/proofs/Cycle59/ScopedRenaming.agda" \
    "$ROOT/proofs/Cycle62/TopologicalAdmission.agda" \
    "$ROOT/proofs/Cycle63/PolynomialFoldNaturality.agda" \
    "$ROOT/proofs/Cycle64/ScopedCore.agda" \
    "$ROOT/proofs/Cycle64/DependentSemanticPreservation.agda" \
    "$ROOT/proofs/Cycle64/PolynomialFoldFusion.agda"; do
  printf 'TYPECHECK %s\n' "${file##*/}"
  agda --safe --no-libraries -i "$ROOT/proofs" "$file"
done
printf '%s\n' 'AGDA_CYCLE64_TARGETS_MECHANICALLY_TYPECHECKED'
