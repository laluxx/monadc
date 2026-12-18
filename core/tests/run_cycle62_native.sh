#!/usr/bin/env bash
# Real native checker and reference integration gate; no false monadc claims.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
bash "$ROOT/Syntax/Agda/native/build.sh" "$TMP/cycle60" >/dev/null
bash "$ROOT/Syntax/Agda/native/build_session.sh" "$TMP/cycle62" >/dev/null
(cd "$ROOT" && python3 -B -m unittest discover -s tests -p 'test_cycle62*.py' -q)
# Negative test: the standalone checker has no session-owned signature.
python3 - "$TMP/standalone.json" <<'PY'
import json,sys
T={'tag':'Global','origin':'Untrusted.theorem'}
N={'schema':'monad.agda.native-review.cycle60.v1','registry':[],
   'hir':{'schema':'monad.agda.typed-hir.cycle59.v1'}}
open(sys.argv[1],'w').write(json.dumps(N))
PY
if "$TMP/cycle60" "$TMP/standalone.json" >/dev/null 2>&1; then
  echo 'FAIL: standalone accepted a malformed HIR' >&2; exit 1
fi
echo 'BLOCKED (2): monadc HIR API, authenticated compiler signature, and Agda proof checker unavailable' >&2
exit 2
