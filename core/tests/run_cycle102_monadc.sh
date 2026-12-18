#!/usr/bin/env bash
# No Python model, interpreter stub, or print-only shell script is a native pass.
# The caller supplies a REAL compiler + evaluator driver, which must compile
# dependency-first sources and execute the entrypoint for each stage.
set -euo pipefail
cd "$(dirname "$0")/../.."
python3 -B core/tools/cycle101_bootstrap_closure.py --check
python3 -B core/tools/cycle102_bootstrap_stages.py --check

if [[ -z "${MONAD_CYCLE102_NATIVE_DRIVER:-}" ]]; then
  echo 'BLOCKED: production compiler/evaluator driver is unavailable.' >&2
  exit 2
fi
if [[ ! -f "$MONAD_CYCLE102_NATIVE_DRIVER" || ! -x "$MONAD_CYCLE102_NATIVE_DRIVER" ]]; then
  echo 'BLOCKED: native driver path is not an executable file.' >&2
  exit 2
fi

for stage in syntax equality algebra canaries full; do
  case "$stage" in
    syntax) entry=Syntax.Agda.Core.Syntax.Term; count=0 ;;
    equality) entry=Syntax.Agda.Core.Checkers.StructuralEquality; count=0 ;;
    algebra) entry=Syntax.Agda.Core.Checkers.KernelBootstrapFoundation; count=0 ;;
    canaries) entry=Syntax.Agda.Core.Checkers.KernelBootstrapFoundationCanaries; count=24 ;;
    full) entry=Syntax.Agda.Core.Checkers.KernelBootstrapCanaries; count=24 ;;
  esac
  mapfile -t sources < <(python3 -B core/tools/cycle102_bootstrap_stages.py --list --stage "$stage")
  # Driver ABI: --stage <id> --entry <qualified-module> <topological-sources...>
  # The driver must compile all sources and, for conformance stages, execute
  # every Monad-owned case and validate its expected rejection reason.
  # Only a *driver's observed* pass token qualifies; never emit one here.
  if ! result="$("$MONAD_CYCLE102_NATIVE_DRIVER" --stage "$stage" --entry "$entry" "${sources[@]}")"; then
    echo "FAIL: native compile/evaluation at $stage" >&2
    exit 1
  fi
  printf '%s\n' "$result"
  if ! grep -qx "MONAD_C102_NATIVE_PASS $stage $count" <<< "$result"; then
    echo "FAIL: no native evidence of successful $stage stage" >&2
    exit 1
  fi
done
