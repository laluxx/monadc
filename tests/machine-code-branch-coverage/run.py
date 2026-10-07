#!/usr/bin/env python3
"""Machine-code branch coverage suite orchestrator for MonadC.

Layers:
  instrument  — rebuild the compiler with GCC --coverage (-fcondition-coverage),
                run a corpus through it, aggregate branch-arc + condition-term
                coverage into build/coverage/branch-coverage.{org,json}
  disasm      — objdump census of every conditional-branch site in the linked
                compiler binary; redacted snapshot review (--update-snapshot /
                --check-snapshot) and an audit join with the instrument layer
  generated   — census of executables the compiler emits; asserts control flow
                lowers to real machine branches
  hw          — zero-instrumentation hardware branch tracing (Intel PT / LBR /
                AMD IBS) when the platform and perf_event permissions allow

Usage (or `./make test-mcode-branch-coverage`):
  python3 tests/machine-code-branch-coverage/run.py [--profile smoke|regression|all]
      [--layers instrument,disasm,generated,hw] [--min-branch-coverage P]
      [--update-snapshot] [--check-snapshot] [--skip-build] [-j N]
      [--strict-corpus] [--out DIR]

Exit codes: 0 ok · 1 layer error · 2 snapshot drift · 3 coverage gate.
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

SUITE = Path(__file__).resolve().parent
sys.path.insert(0, str(SUITE.parent))

from mcbc import corpus as corpus_mod  # noqa: E402
from mcbc import coverage_build, disasm_census, gcov_report, generated_census, hwtrace  # noqa: E402
from mcbc.util import DEFAULT_OUT, ROOT, log  # noqa: E402


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--profile", default="smoke", choices=list(corpus_mod.PROFILES),
                        help="corpus profile (default: smoke)")
    parser.add_argument("--layers", default="instrument,disasm,generated",
                        help="comma-separated: instrument,disasm,generated,hw")
    parser.add_argument("--min-branch-coverage", type=float, default=None,
                        help="fail when overall branch-arc coverage is below this percent")
    parser.add_argument("--update-snapshot", action="store_true",
                        help="refresh the redacted branch-census snapshot")
    parser.add_argument("--check-snapshot", action="store_true",
                        help="fail when the census snapshot drifted")
    parser.add_argument("--skip-build", action="store_true",
                        help="reuse build-coverage/monad without reconfiguring")
    parser.add_argument("--jobs", "-j", type=int, default=8)
    parser.add_argument("--strict-corpus", action="store_true",
                        help="fail when the corpus run itself has failing tests")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT,
                        help="report output directory (default: build/coverage)")
    return parser.parse_args(argv)


def default_census_binary() -> Path:
    debug = ROOT / "build" / "bin" / "monad"
    coverage = ROOT / "build-coverage" / "monad"
    for candidate in (debug, coverage):
        if candidate.exists():
            return candidate
    raise RuntimeError(
        "no compiler binary found for the census layers "
        "(looked for build/bin/monad and build-coverage/monad)"
    )


def main(argv: list[str]) -> int:
    args = parse_args(argv)
    layers = [layer.strip() for layer in args.layers.split(",") if layer.strip()]
    unknown = set(layers) - {"instrument", "disasm", "generated", "hw"}
    if unknown:
        print(f"unknown layers: {sorted(unknown)}", file=sys.stderr)
        return 1

    out_dir = args.out
    gcov_result = None
    verdicts: dict[str, str] = {}

    if "instrument" in layers:
        started = time.time()
        try:
            binary = coverage_build.build_coverage_compiler(
                skip=args.skip_build, jobs=args.jobs)
            coverage_build.reset_counters()
            corpus_verdict = corpus_mod.run_corpus(
                binary, profile=args.profile, jobs=args.jobs, strict=args.strict_corpus)
            gcov_result = gcov_report.collect_gcov()
            rollup = gcov_report.rollups(gcov_result)
            gcov_report.render_report(gcov_result, rollup, out_dir)
            branch_pct = gcov_report.console_summary(rollup)
            if args.min_branch_coverage is not None and branch_pct < args.min_branch_coverage:
                log("gate", f"branch coverage {branch_pct:.2f}% < required "
                            f"{args.min_branch_coverage:.2f}%")
                return 3
            verdicts["instrument"] = (
                f"branch arcs {branch_pct:.2f}% · corpus exit "
                f"{corpus_verdict['exit_code']} · {time.time() - started:.0f}s")
        except Exception as exc:  # noqa: BLE001 — the orchestrator reports and fails
            log("instrument", f"LAYER ERROR: {exc}")
            return 1

    if "disasm" in layers:
        try:
            binary = default_census_binary()
            census_result = disasm_census.census(binary)
            if args.update_snapshot:
                disasm_census.write_snapshot(census_result, binary)
            if args.check_snapshot:
                diffs = disasm_census.check_snapshot(census_result, binary)
                if diffs:
                    log("disasm", "SNAPSHOT DRIFT:")
                    for diff in diffs:
                        print(f"  {diff}")
                    return 2
                log("disasm", "snapshot check: no drift")
            divergences = disasm_census.audit_join(census_result, gcov_result)
            disasm_census.render_census_report(census_result, divergences, out_dir)
            verdicts["disasm"] = disasm_census.console_summary(census_result)
        except Exception as exc:  # noqa: BLE001
            log("disasm", f"LAYER ERROR: {exc}")
            return 1

    if "generated" in layers:
        try:
            binary = default_census_binary()
            result = generated_census.run_generated_census(binary, out_dir)
            verdicts["generated"] = (
                f"{result['verdict']}: branchy {result['branchy_sites']} > "
                f"baseline {result['baseline_sites']} sites")
            if result["verdict"] != "PASS":
                return 1
        except Exception as exc:  # noqa: BLE001
            log("generated", f"LAYER ERROR: {exc}")
            return 1

    if "hw" in layers:
        try:
            command = [sys.executable, "-B", "-m", "src.testing.runner",
                       *corpus_mod.PROFILES.get(args.profile, []), "--no-color"]
            payload = hwtrace.run_hwtrace(command, out_dir, cwd=ROOT)
            verdicts["hw"] = (
                f"{payload['n_sites']} sites via {payload['mode']}"
                if payload else "unavailable (no PT/LBR/IBS or insufficient perf_event access)")
        except Exception as exc:  # noqa: BLE001
            log("hw", f"LAYER ERROR: {exc}")
            return 1

    print()
    log("summary", "machine-code branch coverage suite")
    for layer, verdict in verdicts.items():
        print(f"  {layer:<11} {verdict}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
