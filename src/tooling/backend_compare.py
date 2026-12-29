"""Checked end-to-end comparisons of the public drivers, inspired by Nytrix perf."""
import argparse
import json
import math
import os
from pathlib import Path
import platform
import shutil
import statistics
import subprocess
import tempfile
import time

MONAD = """module Fib where
fib : Int -> Int
fib n = if n < 2 then n else fib (n - 1) + fib (n - 2)
main : Int
main = fib 25
"""
C = """#include <stdint.h>
static int64_t fib(int64_t n) {
    return n < 2 ? n : fib(n - 1) + fib(n - 2);
}
int main(void) { return (int)fib(25); }
"""


def measure(command, expected, timeout):
    start = time.perf_counter_ns()
    run = subprocess.run(command, capture_output=True, timeout=timeout)
    elapsed = (time.perf_counter_ns() - start) / 1e6
    if run.returncode != expected or (expected and run.stdout):
        raise RuntimeError(f"{command}: expected exit {expected}, got {run.returncode}\n"
                           + (run.stdout + run.stderr).decode(errors="replace"))
    return elapsed


def summary(samples):
    return {"median": statistics.median(samples),
            "p95": sorted(samples)[math.ceil(.95 * len(samples)) - 1],
            "samples": samples}


def compare(work, binary, cc, repeat, warmup, monad_source, c_text):
    source = work / "Fib.mon"
    source.write_text(monad_source)
    c_source = work / "fib.c"
    c_source.write_text(c_text)
    commands = {
        "x86-64": [binary, "--backend=x86-64", source],
        "LLVM -O2": [binary, "--backend=llvm", "-O2", source],
        "C -O2": [cc, "-O2", c_source],
    }
    rows = {name: {"compile_ms": [], "process_ms": []} for name in commands}
    # Rotate first position. Fresh outputs prevent no-op builds from counting.
    names = list(commands)
    for i in range(warmup + repeat):
        for name in names:
            row = rows[name]
            output = work / f"{name}-{i}"
            elapsed = measure([*commands[name], "-o", output], 0, 600)
            runtime = measure([output], 75025 % 256, 10)
            if i >= warmup:
                row["compile_ms"].append(elapsed)
                row["process_ms"].append(runtime)
                row["bytes"] = output.stat().st_size
        names = names[1:] + names[:1]
    for row in rows.values():
        for key in ("compile_ms", "process_ms"):
            row[key] = summary(row[key])
    return rows


def compare_saved(before, after):
    """Compare like workloads and check summaries against recorded samples."""
    for key in ("platform", "mode", "cc", "monad_source", "c_source",
                "expected_exit", "warmup"):
        if before[key] != after[key]:
            raise ValueError(f"incompatible reports: {key} differs")
    names = ("x86-64", "LLVM -O2", "C -O2")
    for report in (before, after):
        if set(report["rows"]) != set(names) or report["expected_exit"] != 17:
            raise ValueError("unexpected backend set or exit check")
        for row in report["rows"].values():
            if type(row["bytes"]) is not int or row["bytes"] <= 0:
                raise ValueError("invalid image size")
            for key in ("compile_ms", "process_ms"):
                stats = row[key]
                values = stats["samples"]
                if (not values or len(values) != report["repeat"]
                        or not all(type(v) in (float, int) and math.isfinite(v) and v > 0
                                   for v in values)
                        or stats != summary(values)):
                    raise ValueError(f"invalid samples or summary for {key}")
    lines = ["backend     metric              before        after     change"]
    for name in names:
        for metric in ("compile_ms", "process_ms", "bytes"):
            left, right = (r["rows"][name][metric] for r in (before, after))
            if metric != "bytes":
                left, right = left["median"], right["median"]
            lines.append(f"{name:10}  {metric:12} {left:12.3f} {right:12.3f}"
                         f" {100 * (right / left - 1):+9.2f}%")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repeat", type=int, default=5)
    parser.add_argument("--warmup", type=int, default=1)
    parser.add_argument("--json", type=Path)
    parser.add_argument("--from-c", action="store_true",
                        help="derive both benchmark sources from the C AST using libclang")
    parser.add_argument("--compare", type=Path, nargs=2, metavar=("BEFORE", "AFTER"),
                        help="compare two JSON reports without compiling")
    parser.add_argument("--cc", default=os.environ.get("CC", "cc"))
    args = parser.parse_args()
    if args.compare:
        try:
            print(compare_saved(*(json.loads(p.read_text()) for p in args.compare)))
        except (OSError, KeyError, TypeError, ValueError, OverflowError) as exc:
            parser.error(f"cannot compare reports: {exc}")
        return
    if args.repeat < 1 or args.warmup < 0:
        parser.error("repeat must be positive and warmup nonnegative")
    cc = shutil.which(args.cc)
    if not cc:
        parser.error(f"C compiler unavailable: {args.cc}")
    monad_source, c_text = MONAD, C
    if args.from_c:
        try:
            from src.tooling.c_word_source import parse, emit
            program = parse(C)
            monad_source, c_text = emit(program, "monad"), emit(program, "c")
            if parse(c_text) != program:
                parser.error("generated C changed the word program")
        except (ImportError, ValueError, OSError) as exc:
            parser.error(f"C import failed: {exc}")
    binary = os.environ["MONAD_BINARY"]
    root = Path("build/bench")
    root.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory(dir=root) as work:
        try:
            rows = compare(Path(work).resolve(), binary, cc, args.repeat, args.warmup,
                           monad_source, c_text)
        except (OSError, RuntimeError, subprocess.TimeoutExpired) as exc:
            parser.exit(1, f"benchmark failed: {exc}\n")
    print(f"fib(25) · exit 17 verified · samples {args.repeat} · warmups {args.warmup}")
    print("backend     compile ms (med/p95)   process ms (med/p95)     bytes   compile vs C")
    for name, row in rows.items():
        comp, proc = row["compile_ms"], row["process_ms"]
        ratio = comp["median"] / rows["C -O2"]["compile_ms"]["median"]
        print(f"{name:10} {comp['median']:10.2f}/{comp['p95']:<10.2f}"
              f" {proc['median']:10.3f}/{proc['p95']:<10.3f} {row['bytes']:9} {ratio:10.2f}×")
    if args.json:
        report = dict(platform=platform.platform(), binary=binary, cc=cc,
                      mode=os.environ.get("MONAD_BENCH_BUILD_MODE"), repeat=args.repeat,
                      warmup=args.warmup, from_c=args.from_c, monad_source=monad_source, c_source=c_text, expected_exit=17,
                      rows=rows)
        args.json.parent.mkdir(exist_ok=True, parents=True)
        args.json.write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()
