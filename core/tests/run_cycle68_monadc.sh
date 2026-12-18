#!/usr/bin/env bash
set -euo pipefail
if ! command -v monadc >/dev/null 2>&1; then
  echo 'BLOCKED: monadc unavailable; Monad source and self-hosting gate not compiled' >&2
  exit 2
fi
# There is currently no stable, validated monadc CLI or native module ABI in
# the supplied Core. Do not invent arguments or claim acceptance by running
# a program that merely greps Monad source.
echo 'BLOCKED: native Agda Core acceptance requires a documented monadc CLI and HIR/kernel ABI' >&2
exit 2
