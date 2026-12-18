#!/usr/bin/env bash
# The receipt is a compiler-driver protocol, not authenticated proof.
set -euo pipefail
cd "$(dirname "$0")/../.."
if [[ -z "${MONAD_PI_DOMAIN_NATIVE_DRIVER:-}" ]]; then
  echo 'BLOCKED: no production monadc compile-and-execute driver' >&2
  exit 2
fi
if [[ ! -f "$MONAD_PI_DOMAIN_NATIVE_DRIVER" || ! -x "$MONAD_PI_DOMAIN_NATIVE_DRIVER" ]]; then
  echo 'BLOCKED: native driver must exist and be executable' >&2
  exit 2
fi
python3 -B core/tools/cycle111_pi_conversion.py --check
sources_text=$(python3 -B core/tools/cycle111_pi_conversion.py --list)
mapfile -t sources <<< "$sources_text"
if ! receipt=$("$MONAD_PI_DOMAIN_NATIVE_DRIVER" \
    --stage converted-domain-pi-congruence \
    --entry Syntax.Agda.Core.Checkers.KernelPiDomainConversionCanaries \
    --cases 14 "${sources[@]}"); then
  echo 'FAIL: native compilation or canary execution failed' >&2
  exit 1
fi
if [[ "$receipt" != 'MONAD_PI_DOMAIN_NATIVE_PASS converted-domain-pi-congruence 14' ]]; then
  echo 'FAIL: invalid native execution receipt' >&2
  exit 1
fi
printf '%s\n' "$receipt"
