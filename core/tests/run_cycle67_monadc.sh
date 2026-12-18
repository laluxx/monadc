#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
python3 -B -m unittest discover -s tests -p 'test_cycle67*.py' -q
if ! command -v monadc >/dev/null 2>&1; then
  echo 'BLOCKED: monadc unavailable; Monad source has NOT been compiled.' >&2
  exit 2
fi
if [[ ! -x tools/agda-core-monadc-driver ]]; then
  echo 'BLOCKED: kernel/HIR adapter for monadc is unavailable.' >&2
  exit 2
fi
tools/agda-core-monadc-driver Syntax/Agda/Core
