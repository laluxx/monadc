#!/usr/bin/env bash
# Real Cycle 10 native acceptance (source models never count as native tests).
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT"
if [[ ! -x build/bin/monad ]]; then
  echo 'BLOCKED: build/bin/monad missing; no Monad check/test was run.' >&2
  exit 2
fi
if [[ ! -x ./make ]]; then
  echo 'BLOCKED: ./make missing; Core integration gate cannot run.' >&2
  exit 2
fi
printf '%s\n' '=== Cycle 10: checked Core IO foundations ==='
build/bin/monad check core/IO.mon
build/bin/monad check core/IO/Console.mon
build/bin/monad check core/IO/Readline.mon
printf '%s\n' '=== Cycle 10: native source-embedded assertions ==='
build/bin/monad test core/IO/Console.mon
build/bin/monad test core/IO/Readline.mon
printf '%s\n' '=== Cycle 10: OS references and source contracts (NOT native Monad) ==='
python3 -B -m unittest -v core.tests.test_cycle10_console_line
printf '%s\n' '=== Cycle 10: complete native Core regression suite ==='
./make test-core
printf '%s\n' 'PASS: all Cycle 10 native commands and Core gate returned zero.'
