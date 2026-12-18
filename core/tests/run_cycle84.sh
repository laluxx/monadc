#!/usr/bin/env bash
# Cycle 84 strict acceptance: Python source/model checks and mechanically checked Agda.
# Run from any directory. Requires a locally installed Agda executable.
set -euo pipefail
core_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
python3 -m unittest discover -s "$core_dir/tests" -p 'test_cycle84_universe_admission.py' -v
python3 -m unittest discover -s "$core_dir/tests" -p 'test_cycle40_universe_constraints.py' -v
if ! command -v agda >/dev/null 2>&1; then
  printf >&2 'ERROR: Agda unavailable; proof is NOT mechanically checked.\n'
  exit 2
fi
agda -i "$core_dir/proofs" "$core_dir/proofs/Cycle84/UniverseAdmission.agda"
printf 'Cycle 84 finite-model tests and Agda proof checked.\n'
