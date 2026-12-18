#!/usr/bin/env bash
# A native acceptance gate; source contracts are not compiler execution.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
DRIVER="${MONAD_CYCLE89_NATIVE_DRIVER:-}"
if [[ -z "$DRIVER" || ! -x "$DRIVER" ]]; then
    echo 'BLOCKED: supply an executable MONAD_CYCLE89_NATIVE_DRIVER using production monadc.' >&2
    echo 'Required: compile the head replay modules; execute positive and rejecting examples; independently replay proof objects.' >&2
    exit 2
fi
"$DRIVER" "$ROOT/Syntax/Agda/Core/Checkers/KernelHeadExamples.mon"
