#!/usr/bin/env bash
set -euo pipefail

if ! command -v monadc >/dev/null 2>&1; then
  printf '%s\n' 'NOT VERIFIED: monadc executable not available on PATH.' >&2
  exit 77
fi

root="$(cd "$(dirname "$0")/.." && pwd)"
modules=(
  "Syntax/Agda/Core/Rules/KernelTypedSubstitutions.mon"
  "Syntax/Agda/Core/Checkers/KernelTypedSubstitutionChecking.mon"
  "Syntax/Agda/Core/Rules/KernelSubstitutionPreservation.mon"
  "Syntax/Agda/Core/Checkers/KernelSubstitutionPreservationChecking.mon"
  "Syntax/Agda/Core/Rules/KernelSubstitutionCoherence.mon"
  "Syntax/Agda/Core/Checkers/KernelSubstitutionCoherenceChecking.mon"
  "Syntax/Agda/Core/Rules/KernelTelescopeMorphismBridge.mon"
  "Syntax/Agda/Core/Checkers/KernelTelescopeMorphismChecking.mon"
  "Syntax/Agda/Core/Checkers/KernelSubstitutionProgram.mon"
  "Syntax/Agda/Core/Checkers/KernelSubstitutionExamples.mon"
)

cd "$root"
for module in "${modules[@]}"; do
  echo "Compiling $module"
  monadc "$module"
done
printf '%s\n' 'Cycle 103 native compile commands returned success.'
