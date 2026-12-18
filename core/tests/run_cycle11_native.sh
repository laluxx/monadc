#!/usr/bin/env bash
# Cycle 11: fail-closed compiler, embedded assertions, full Core and native PTY.
# Source tests and reference PTYs are never substituted for a compiled probe.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT"
if [[ ! -x build/bin/monad ]]; then
  echo 'BLOCKED: build/bin/monad missing; no Monad source executed.' >&2
  exit 2
fi
if [[ ! -x ./make ]]; then
  echo 'BLOCKED: ./make missing; native whole-Core gate unavailable.' >&2
  exit 2
fi
printf '%s\n' '=== Cycle 11: typecheck Core dependencies and rich editor ==='
build/bin/monad check core/IO.mon
build/bin/monad check core/System/Posix/Term.mon
build/bin/monad check core/prelude/Text/LineEditor.mon
build/bin/monad check core/IO/Readline.mon
printf '%s\n' '=== Cycle 11: native embedded contracts ==='
build/bin/monad test core/prelude/Text/LineEditor.mon
build/bin/monad test core/IO/Readline.mon
printf '%s\n' '=== Cycle 11: offline contracts (NOT native execution) ==='
python3 -B -m unittest -v core.tests.test_cycle11_checked_editor
printf '%s\n' '=== Cycle 11: entire Core suite ==='
./make test-core
PROBE="${MONAD_CYCLE11_PTY_PROBE:-$ROOT/core/tests/cycle11_checked_readline_probe}"
if [[ -z "${MONAD_CYCLE11_PTY_PROBE:-}" ]]; then
  printf '%s\n' '=== Cycle 11: building the current-source Monad PTY probe ==='
  # Run once with closed stdin to build the executable and exercise its
  # structured EOF/error marker path; the PTY runner below supplies a terminal.
  build/bin/monad run core/tests/cycle11_checked_readline_probe.mon </dev/null
fi
printf '%s\n' '=== Cycle 11: compiled Monad black-box PTY acceptance ==='
python3 -B core/tests/cycle11_native_pty.py "$PROBE"
printf '%s\n' 'PASS: source, embedded, full Core and compiled PTY checks all passed.'
