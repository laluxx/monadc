#!/usr/bin/env bash
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
python3 -B -m unittest discover -s "$HERE" -p 'test_cycle79*.py' -v
if ! command -v monadc >/dev/null 2>&1; then
  echo 'BLOCKED: monadc unavailable; Monad source has NOT been compiled or executed.' >&2
  exit 2
fi
# Actual compiler invocation intentionally cannot be inferred from a binary
# name. A validated command line and production trusted-signature API are
# required before this gate may report native success.
echo 'BLOCKED: production monadc invocation / trusted checker ABI not established' >&2
exit 2
