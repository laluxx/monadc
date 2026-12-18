#!/usr/bin/env bash
# Standalone native gate; intentionally blocked for production compiler authority.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
bash "$ROOT/Syntax/Agda/native/build.sh" "$TMP/cycle60-checker" >/dev/null
bash "$ROOT/Syntax/Agda/native/build_session.sh" "$TMP/cycle61-session" >/dev/null
PYTHONPATH="$ROOT/tests" python3 -B "$ROOT/tests/cycle60_native_hir_bridge.py" \
  "$ROOT/tests/fixtures/Cycle59-Good.agda" "$TMP/cycle60.json"
PYTHONPATH="$ROOT/tests" python3 -B "$ROOT/tests/cycle61_session_bridge.py" \
  "$TMP/cycle60.json" "$TMP/bootstrap.json" "$TMP/requests.jsonl"
"$TMP/cycle60-checker" "$TMP/cycle60.json"
"$TMP/cycle61-session" "$TMP/bootstrap.json" < "$TMP/requests.jsonl"
(cd "$ROOT" && python3 -B -m unittest discover -s tests -p 'test_cycle61*.py' -q)
echo 'BLOCKED (2): production monadc compiler-owned signature and HIR ABI absent' >&2
exit 2
