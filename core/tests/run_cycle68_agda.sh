#!/usr/bin/env bash
set -euo pipefail
if ! command -v agda >/dev/null 2>&1; then
  echo 'BLOCKED: agda toolchain unavailable; StackPlug.agda is unchecked' >&2
  exit 2
fi
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
agda --safe --without-K --no-libraries -i "$root/proofs/Cycle68" \
  "$root/proofs/Cycle68/StackPlug.agda"
