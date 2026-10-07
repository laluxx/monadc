#!/usr/bin/env python3
"""Port the whole ir/opt pass family into src/emit in one verified batch.

Each pass is mechanical: strip the upstream includes, drop the Nytrix prefixes,
re-enter through opt_util.h / opt_loop.h / emit_compat.h. The passes are
independent translation units, so they can all land before anything links --
what matters is that each one compiles against the ir.h contract.

Usage: port_opt_passes.py [pass ...]
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from port_emit_infra import REPO, rewrite  # noqa: E402

UPSTREAM = Path("/home/l/test/eric/nytrix/src/code/ir/opt")

# (pass, needs opt_loop.h)
BATCH = [
    ("dce", False), ("dead_arg_elim", False), ("devirtualize", False),
    ("memcombine", False), ("narrow", False), ("cfg_simplify", False),
    ("compact", False), ("const_fold", False), ("copy_prop", True),
    ("cse", False), ("cvp", False), ("dse", False), ("alias", False),
    ("escape_sroa", False), ("gvn_pre", False), ("if_convert", False),
    ("ivelim", False), ("jump_thread", False), ("phiopt", False),
    ("peephole", False), ("phi_elim", False), ("redundant_load_elim", False),
    ("sroa_scalar", False), ("strength_reduce", False), ("tail_call", False),
    ("vrp", False), ("adce", False), ("egraph", True),
    ("irce", True), ("licm", True), ("null_check_elim", True),
    ("overflow_check_elim", True), ("loop", True), ("loop_pipeline", True),
    ("loop_vectorize", False), ("polyhedral_nest", True),
    ("prefetch_insert", True), ("scev_lite", True), ("slp_vectorize", False),
    ("pipeline", True),
]


def compile_check(dest: Path) -> tuple[bool, str]:
    proc = subprocess.run(
        ["cc", "-std=c99", "-Wall", "-Wextra", "-Werror", "-Wno-unused-parameter",
         "-Isrc/emit", "-D_GNU_SOURCE", "-c", str(dest),
         "-o", "/tmp/opencode/pass_check.o"],
        cwd=REPO, capture_output=True, text=True)
    return proc.returncode == 0, proc.stderr


def main(argv: list[str]) -> int:
    wanted = set(argv[1:])
    ok, failed = [], []
    for name, needs_loop in BATCH:
        if wanted and name not in wanted:
            continue
        src = UPSTREAM / f"{name}.c"
        dest = REPO / "src/emit" / f"opt_{name}.c"
        includes = ["opt_util.h", "ir_internal.h"]
        if needs_loop:
            includes.insert(1, "opt_loop.h")
        includes.append("emit_compat.h")
        includes.append("emit_internal.h")
        text = rewrite(src.read_text(), includes, f"ir/opt/{name}.c")
        dest.write_text(text)
        good, err = compile_check(dest)
        (ok if good else failed).append((name, err, len(text.splitlines())))
    for name, err, lines in ok:
        print(f"  ok   opt_{name}.c ({lines} lines)")
    for name, err, lines in failed:
        first = next((ln for ln in err.splitlines() if "error:" in ln), "")
        print(f"  FAIL opt_{name}.c ({lines} lines) {first}")
    print(f"\n{len(ok)} compiled, {len(failed)} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))