#!/bin/sh
set -eu

root=$(CDPATH= cd -- "$(dirname -- "$0")/../.." && pwd)
build_dir="$root/build/cycle72-generated-syntax"

agda --js --no-main --compile-dir="$build_dir" \
  -i "$root/core/proofs" \
  "$root/core/proofs/Cycle72/GeneratedSyntax.agda"
NODE_PATH="$build_dir" node \
  "$root/core/tests/cycle72_generated_syntax_smoke.js" "$build_dir"
