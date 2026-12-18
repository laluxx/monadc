#!/usr/bin/env bash
set -euo pipefail
if ! command -v monadc >/dev/null 2>&1; then
  echo 'BLOCKED: monadc is not installed; cannot compile self-hosted Agda Core.' >&2
  exit 2
fi
# No stable documented native Core checker CLI is available in the supplied
# archive. Do not report success by invoking --help or compiling C++ instead.
echo 'BLOCKED: production monadc Agda Core module admission ABI is not supplied.' >&2
exit 2
