#!/usr/bin/env bash
# The receipt is a compiler-driver protocol, not authenticated proof.
set -euo pipefail
cd "$(dirname "$0")/../.."
if [[ -z "${MONAD_CYCLE112_NATIVE_DRIVER:-}" ]]; then
  echo 'BLOCKED: no production monadc compile-and-execute driver' >&2
  exit 2
fi
if [[ ! -f "$MONAD_CYCLE112_NATIVE_DRIVER" || ! -x "$MONAD_CYCLE112_NATIVE_DRIVER" ]]; then
  echo 'BLOCKED: native driver must exist and be executable' >&2
  exit 2
fi
python3 -B core/tools/cycle112_general_pi.py --check
sources_text=$(python3 -B core/tools/cycle112_general_pi.py --list)
mapfile -t sources <<< "$sources_text"
if ! receipt=$("$MONAD_CYCLE112_NATIVE_DRIVER" \
    --stage general-converted-pi-congruence \
    --entry Syntax.Agda.Core.Checkers.KernelGeneralPiCanaries \
    --cases 12 "${sources[@]}"); then
  echo 'FAIL: native compilation or canary execution failed' >&2
  exit 1
fi
if [[ "$receipt" != 'MONAD_C112_NATIVE_PASS general-converted-pi-congruence 12' ]]; then
  echo 'FAIL: invalid native execution receipt' >&2
  exit 1
fi
printf '%s\n' "$receipt"
