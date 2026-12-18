#!/usr/bin/env bash
# Fail-closed native acceptance for the scope-indexed substitution calculus.
# Python models are intentionally NOT treated as compiled Monad evidence.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT"
if [[ ! -x build/bin/monad ]]; then
  echo 'BLOCKED: build/bin/monad missing; no Monad typechecking has run.' >&2
  exit 2
fi
if [[ ! -x ./make ]]; then
  echo 'BLOCKED: ./make missing; no native Core regression gate.' >&2
  exit 2
fi
printf '%s\n' '=== Native typechecking of existing indexed dependencies ==='
build/bin/monad check core/Logic/Derivation/Indexed.mon
build/bin/monad check core/Logic/Derivation/Judgment.mon
printf '%s\n' '=== Native typechecking of scope-indexed substitution ==='
build/bin/monad check core/Logic/Derivation/Substitution.mon
printf '%s\n' '=== Native source-embedded substitution laws ==='
build/bin/monad test core/Logic/Derivation/Substitution.mon
printf '%s\n' '=== Native derivation demonstration ==='
build/bin/monad run core/tests/substitution_derivation_demo.mon
printf '%s\n' '=== Independent reference model (not native evidence) ==='
python3 -B -m unittest -v core.tests.test_derivation_substitution_reference
printf '%s\n' '=== Full native Core integration gate ==='
./make test-core
printf '%s\n' 'PASS: native substitution and entire Core checks succeeded.'
