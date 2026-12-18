#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
if ! command -v monadc >/dev/null 2>&1; then
  echo 'BLOCKED: monadc unavailable; Cycle 80 Monad source not compiled' >&2
  exit 2
fi
# Native execution requires a real stable monadc invocation and registered
# Agda-compatible module path, which the supplied core-only tree lacks.
echo 'BLOCKED: native self-hosted Agda Core acceptance runner not yet wired' >&2
exit 2
