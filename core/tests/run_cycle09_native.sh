#!/usr/bin/env bash
# Cycle 09 strict acceptance: preserve exit 0=PASS, 1=FAIL, 2=BLOCKED.
# Run from the full Monad checkout, or pass --root to the Python runner.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
exec python3 -B "$ROOT/core/tests/native_gate.py" --root "$ROOT" "$@"
