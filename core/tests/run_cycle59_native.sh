#!/usr/bin/env bash
set -eu
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
if ! command -v monadc >/dev/null 2>&1; then
  echo 'BLOCKED: monadc missing; Python reference replay is not native compilation' >&2
  exit 2
fi
if ! command -v agda >/dev/null 2>&1; then
  echo 'BLOCKED: Agda missing; mechanization cannot be certified' >&2
  exit 2
fi
# No stable native monadc compiler flags / HIR-kernel ABI have been provided.
# Do not pretend a command -v check can prove native acceptance.
echo 'BLOCKED: native typed-HIR checker + atomic publication ABI not yet wired' >&2
exit 2
