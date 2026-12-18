#!/usr/bin/env bash
set -euo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
python3 -B -m unittest discover -s "$here/tests" -p 'test_cycle75*.py' -q
if ! command -v monadc >/dev/null 2>&1; then
  echo 'BLOCKED: monadc unavailable; Monad source has not been native-compiled.' >&2
  exit 2
fi
# Do not infer a compiler CLI or HIR ABI from the existence of a binary.
# Native acceptance needs an authenticated project-specific runner.
echo 'BLOCKED: monadc found, but trusted compiler invocation/ABI is unspecified.' >&2
exit 2
