#!/usr/bin/env bash
# Cycle 06 native acceptance: must run from the actual Monad compiler checkout.
# Fails closed when the compiler or test runner is absent. Do not use old *.ll.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT"
if [[ ! -x build/bin/monad ]]; then
  echo 'BLOCKED: build/bin/monad is unavailable; native acceptance NOT run.' >&2
  exit 2
fi
printf '%s\n' '=== Native source checking ==='
build/bin/monad check core/prelude/Data/Eq.mon
build/bin/monad check core/prelude/Data/Ord.mon
build/bin/monad check core/Data/Json.mon
printf '%s\n' '=== Native embedded assertions ==='
build/bin/monad test core/prelude/Data/Eq.mon
build/bin/monad test core/prelude/Data/Ord.mon
build/bin/monad test core/Data/Json.mon
printf '%s\n' '=== Whole-Core tests ==='
if [[ ! -x ./make ]]; then
  echo 'BLOCKED: ./make test-core unavailable; cannot claim full native acceptance.' >&2
  exit 2
fi
./make test-core
printf '%s\n' 'Native check/test commands returned success; inspect generated IR and run the JSONL probe before closing acceptance.'
