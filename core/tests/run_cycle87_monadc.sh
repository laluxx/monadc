#!/usr/bin/env bash
# Native acceptance is not a source-contract or Python finite-model test.
set -euo pipefail
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
source_file="$root/Syntax/Agda/Core/Checkers/KernelLinkedExamples.mon"
if ! command -v monadc >/dev/null 2>&1; then
  echo 'BLOCKED: production monadc is not installed.' >&2
  exit 2
fi
if [[ -z "${MONAD_CYCLE87_NATIVE_DRIVER:-}" || ! -x "${MONAD_CYCLE87_NATIVE_DRIVER:-}" ]]; then
  echo 'BLOCKED: configure an executable MONAD_CYCLE87_NATIVE_DRIVER for positive/negative replay.' >&2
  exit 2
fi
exec "$MONAD_CYCLE87_NATIVE_DRIVER" "$source_file"
