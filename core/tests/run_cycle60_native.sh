#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
bash "$ROOT/Syntax/Agda/native/build.sh" "$TMP/native-kernel" >/dev/null
PYTHONPATH="$ROOT/tests" python3 -B "$ROOT/tests/cycle60_native_hir_bridge.py" \
  "$ROOT/tests/fixtures/Cycle59-Good.agda" "$TMP/good.json"
"$TMP/native-kernel" "$TMP/good.json"
(cd "$ROOT" && python3 -B -m unittest discover -s tests -p 'test_cycle60*.py' -q)
if ! command -v monadc >/dev/null 2>&1; then
  echo 'BLOCKED (2): production monadc not installed; standalone C++ checker is NOT monadc' >&2
  exit 2
fi
# Even with a binary present, the compiler HIR/kernel ABI remains unavailable.
echo 'BLOCKED (2): production compiler-owned signature / atomic publication ABI is absent' >&2
exit 2
