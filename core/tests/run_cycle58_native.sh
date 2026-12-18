#!/usr/bin/env bash
# Cycle 58 native gate: reference PASS is not a native proof.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
(cd "$HERE" && python3 -B -m unittest test_cycle58_agda_source_elaboration test_cycle58_source_contract test_cycle58_runner -q)
if ! command -v monadc >/dev/null 2>&1; then
  echo 'BLOCKED (2): monadc not found; native source-to-HIR acceptance unverified' >&2
  exit 2
fi
if ! command -v agda >/dev/null 2>&1; then
  echo 'BLOCKED (2): agda not found; mechanical proof typechecking unverified' >&2
  exit 2
fi
echo 'BLOCKED (2): native Cycle58 source/independent-kernel fixtures are not yet wired' >&2
exit 2
