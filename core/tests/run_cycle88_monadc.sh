#!/usr/bin/env bash
# Native acceptance is a separate gate. Never silently replace it with
# source scanning or Python finite-model tests.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
DRIVER="${MONAD_CYCLE88_NATIVE_DRIVER:-}"
if [[ -z "$DRIVER" || ! -x "$DRIVER" ]]; then
    echo 'BLOCKED: production monadc driver not provided (MONAD_CYCLE88_NATIVE_DRIVER).' >&2
    echo 'Required: compile and execute KernelLinkedEliminationExamples.mon, validate accepting and rejecting programs.' >&2
    exit 2
fi
"$DRIVER" "$ROOT/Syntax/Agda/Core/Checkers/KernelLinkedEliminationExamples.mon"
