#!/usr/bin/env bash
# Apply the module removal half of Compiler Cycle 7 after extracting its archive.
# Hashes protect local modifications. Never edits or deletes non-compiler sources.
set -euo pipefail
here="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
core="${1:-$(cd -- "$here/../.." && pwd)}"
if [[ -d "$core/core/Compiler" && ! -d "$core/Compiler" ]]; then core="$core/core"; fi
if [[ ! -f "$core/Compiler/IR/Names.mon" || ! -f "$core/Compiler/Driver/Pipeline.mon" ]]; then
  printf 'Cycle 7 canonical modules are missing from %s; extract the archive first.\n' "$core" >&2
  exit 2
fi
manifest="$here/legacy-sha256.tsv"
if [[ ! -f "$manifest" ]]; then
  printf 'Missing hash manifest: %s\n' "$manifest" >&2
  exit 2
fi
# First verify EVERY existing obsolete source, without deleting any file.
changes=0
while IFS=$'\t' read -r digest rel; do
  [[ -n "$rel" ]] || continue
  old="$core/$rel"
  if [[ -f "$old" ]]; then
    actual="$(sha256sum -- "$old")"
    actual="${actual%% *}"
    if [[ "$actual" != "$digest" ]]; then
      printf 'REFUSING: legacy source has local edits: %s\n' "$rel" >&2
      changes=1
    fi
  fi
done < "$manifest"
if (( changes != 0 )); then
  printf 'No files deleted. Back up or merge the changed sources manually.\n' >&2
  exit 3
fi
removed=0
while IFS=$'\t' read -r digest rel; do
  [[ -n "$rel" ]] || continue
  if [[ -f "$core/$rel" ]]; then
    rm -- "$core/$rel"
    ((removed += 1))
  fi
done < "$manifest"
for d in \
  "$core/Compiler/SSA/Calls" "$core/Compiler/SSA" \
  "$core/Compiler/Lower" "$core/Compiler/Alloc" \
  "$core/Compiler/X64/Object" "$core/Compiler/X64/Calls" \
  "$core/Compiler/X64"; do
  if [[ -d "$d" ]]; then rmdir -- "$d" 2>/dev/null || true; fi
done
printf 'Cycle 7 migration complete: %d obsolete, checksum-verified modules removed.\n' "$removed"
