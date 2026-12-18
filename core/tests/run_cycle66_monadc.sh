#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
python3 -B -m unittest discover -s tests -p 'test_cycle66*.py' -q
if ! command -v monadc >/dev/null 2>&1; then
  echo 'BLOCKED: monadc is unavailable; Monad source was NOT compiled.' >&2
  exit 2
fi
# Do not invent an invocation syntax for a compiler absent from this repo.
# The production compiler integration must provide an explicit adapter.
if [[ ! -x tools/agda-core-monadc-driver ]]; then
  echo 'BLOCKED: no verified monadc Agda-Core driver/ABI is installed.' >&2
  exit 2
fi
tools/agda-core-monadc-driver Syntax/Agda/Core
