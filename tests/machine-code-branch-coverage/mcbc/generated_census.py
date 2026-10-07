"""Layer C2: machine-code census of compiler-emitted executables.

A compiler's product is machine code; the coverage suite should see it.
We compile a minimal no-control-flow baseline and a branchy fixture with
the selected compiler binary, disassemble both executables, and assert
that the branchy program's machine code contains strictly more
conditional-branch sites. This proves — at the machine-code level — that
control-flow constructs lower to real branches, independent of LLVM's
host-side instrumentation.
"""
from __future__ import annotations

import tempfile
from pathlib import Path

from .disasm_census import census
from .util import log, org_table, run

BASELINE = """module Main

show (+ 20 22)
"""

BRANCHY = """module Main

show (if (< 1 2) 10 20)
show (if (> 3 4) 30 40)
show (match 1 with | 1 -> 100 | _ -> 200)
"""

CASES = [("baseline-no-control-flow", BASELINE), ("branchy-control-flow", BRANCHY)]


def _compile_fixture(binary: Path, workdir: Path, name: str, source: str) -> Path:
    src = workdir / f"{name}.mon"
    src.write_text(source, encoding="utf-8")
    out = workdir / name
    proc = run([str(binary), str(src), "-o", str(out)], cwd=workdir, timeout=300)
    if proc.returncode != 0 or not out.exists():
        raise RuntimeError(
            f"compiler failed to emit {name}:\n{proc.stdout[-2000:]}\n{proc.stderr[-2000:]}"
        )
    return out


def run_generated_census(binary: Path, out_dir: Path) -> dict:
    results = {}
    with tempfile.TemporaryDirectory(prefix="mcbc-generated-") as tmp:
        workdir = Path(tmp)
        for name, source in CASES:
            exe = _compile_fixture(binary, workdir, name, source)
            results[name] = census(exe)
            log("generated", f"{name}: {results[name]['conditional_branch_sites']} "
                             f"conditional-branch sites")
    baseline = results["baseline-no-control-flow"]["conditional_branch_sites"]
    branchy = results["branchy-control-flow"]["conditional_branch_sites"]
    verdict = "PASS" if branchy > baseline else "FAIL"
    log("generated", f"branchy({branchy}) > baseline({baseline}) -> {verdict}")

    lines = [
        "#+TITLE: Generated-Code Branch Census (Layer C2)",
        "#+DATE: 2026-10-06",
        "",
        f"Compiler binary: ={binary}=",
        "",
        org_table(
            ["Fixture", "Functions", "Conditional-branch sites"],
            [[name, r["function_count"], r["conditional_branch_sites"]]
             for name, r in results.items()],
        ),
        "",
        f"Verdict: branchy fixture must strictly exceed the no-control-flow "
        f"baseline — *{verdict}* ({branchy} vs {baseline}).",
        "",
    ]
    out_dir.mkdir(parents=True, exist_ok=True)
    report = out_dir / "generated-branch-census.org"
    report.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return {
        "results": {k: {kk: vv for kk, vv in v.items() if kk != "functions"}
                    for k, v in results.items()},
        "verdict": verdict,
        "baseline_sites": baseline,
        "branchy_sites": branchy,
    }
