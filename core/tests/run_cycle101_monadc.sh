#!/usr/bin/env bash
# Native acceptance is deliberately NOT simulated by the Python source checks.
set -euo pipefail
cd "$(dirname "$0")/../.."
python3 -B core/tools/cycle101_bootstrap_closure.py --check
if [[ -z "${MONAD_CYCLE101_NATIVE_DRIVER:-}" ]]; then
  echo 'BLOCKED: no native driver. Set MONAD_CYCLE101_NATIVE_DRIVER to a compiler+evaluator runner.' >&2
  exit 2
fi
if [[ ! -x "$MONAD_CYCLE101_NATIVE_DRIVER" ]]; then
  echo 'BLOCKED: native driver does not exist or is not executable.' >&2
  exit 2
fi
mapfile -t MODULES < <(python3 -B core/tools/cycle101_bootstrap_closure.py --list)
# Native driver contract: compile the supplied modules in topological order,
# execute bootstrap-result and emit exactly "MONAD_C101_NATIVE_PASS 24" only
# if all 24 cases actually passed, including the specified rejection phases.
# Exit nonzero on any compiler, evaluator or conformance failure.
output="$("$MONAD_CYCLE101_NATIVE_DRIVER" "${MODULES[@]}")" || {
  echo 'FAIL: native compilation, evaluation or test run failed.' >&2
  exit 1
}
printf '%s\n' "$output"
if ! grep -qx 'MONAD_C101_NATIVE_PASS 24' <<< "$output"; then
  echo 'FAIL: no native conformance result from compiled Monad.' >&2
  exit 1
fi
