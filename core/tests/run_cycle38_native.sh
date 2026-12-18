#!/usr/bin/env bash
# The source is a normative future-compiler acceptance target, not a parser workaround.
set -euo pipefail
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
python3 -B "$root/tests/check_cycle38_mathematical_source.py"
if ! command -v monadc >/dev/null 2>&1; then
  echo 'BLOCKED (2): native compiler unavailable; source accepted only as specification.' >&2
  exit 2
fi
# Do not report success until the installed compiler actually checks the new grammar,
# dependent elaboration, GADT-language registration, and independent proof boundary.
echo 'BLOCKED (2): no complete native conformance suite wired to the installed compiler.' >&2
exit 2
