#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
REPO_ROOT="$(cd "$ROOT/.." && pwd)"
MONAD_BIN="${MONAD_BIN:-$REPO_ROOT/build/bin/monad}"
if [[ ! -x "$MONAD_BIN" ]]; then
  echo "BLOCKED: Monad compiler is not executable at '$MONAD_BIN'; run ./make all first." >&2
  exit 2
fi
cd "$REPO_ROOT"
"$MONAD_BIN" test "core/Syntax/Agda/Core/Syntax/GeneratedGrammar.mon"
