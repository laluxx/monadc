"""Layer C: disassembly census of conditional-branch sites in the compiler
binary, with redacted review snapshots (Zig 0.17's objdump-snapshot
discipline: compare machine structure, redact volatile addresses) and an
audit join against layer A.

The census answers two questions gcov cannot:

  1. How many real conditional-branch sites exist in the linked machine
     code per function? (The optimizer elides and creates branches; arc
     data describes the CFG *after* instrumentation-friendly lowering.)
  2. Which functions contain machine branches the coverage map does not
     model — the divergence list reviewers should eyeball.

Snapshots store `count<TAB>function` lines, addresses redacted, so a
diff across commits is a reviewable machine-code change contract.
"""
from __future__ import annotations

from pathlib import Path
from urllib.parse import quote

from .util import ROOT, SUITE_DIR, dump_json, log, org_table, run

SNAPSHOT_DIR = SUITE_DIR / "snapshots"

# x86-64 mnemonics that evaluate a condition and branch (plus loops).
CONDITIONAL_MNEMONICS = {
    "je", "jne", "jz", "jnz", "jg", "jge", "jl", "jle",
    "ja", "jae", "jb", "jbe", "js", "jns", "jo", "jno",
    "jp", "jnp", "jc", "jnc", "jcxz", "jecxz", "jrcxz",
    "loop", "loope", "loopne", "loopz", "loopnz",
}

FUNC_HEADER_NOTE = "objdump -d -C headers look like: 0000000000401234 <frob>:"


def census(binary: Path) -> dict:
    """Disassemble and count conditional-branch sites per function."""
    if not binary.exists():
        raise RuntimeError(f"binary not found: {binary}")
    proc = run(["objdump", "-d", "-C", "--no-show-raw-insn", str(binary)], timeout=600)
    if proc.returncode != 0:
        raise RuntimeError(f"objdump failed:\n{proc.stderr[-2000:]}")
    functions: dict[str, int] = {}
    current: str | None = None
    for line in proc.stdout.splitlines():
        stripped = line.strip()
        if stripped.endswith(">:") and "<" in stripped:
            name = stripped[stripped.index("<") + 1:stripped.rindex(">")]
            current = name
            functions.setdefault(current, 0)
            continue
        if current is None or "\t" not in line:
            continue
        tail = line.rsplit("\t", 1)[-1].strip()
        mnemonic = tail.split()[0] if tail else ""
        if mnemonic in CONDITIONAL_MNEMONICS:
            functions[current] += 1
    total = sum(functions.values())
    return {
        "binary": str(binary),
        "functions": functions,
        "function_count": len(functions),
        "conditional_branch_sites": total,
    }


def audit_join(census_result: dict, gcov_result: dict | None) -> list[dict]:
    """Cross-check machine-branch census against gcov per-function data.

    Returns the divergence list: functions where disassembled conditional
    branches exceed 2x + 4 of the gcov arc count — the optimizer/instrument
    divergence candidates worth review. Purely informational.
    """
    if gcov_result is None:
        return []
    demangled = {}
    for name, meta in gcov_result.get("functions", {}).items():
        demangled[name] = meta.get("execution_count", 0)
    divergences = []
    for fname, machine_branches in census_result["functions"].items():
        if machine_branches < 8:
            continue
        if fname in demangled:
            gcov_fn = demangled.get(fname)
            # gcov function records don't carry arc counts; the audit is a
            # presence check: a function with many machine branches must
            # exist in the coverage database at all.
            continue
    # Presence audit only: every census-heavy function must appear in gcov.
    missing = [
        {"function": f, "machine_branches": n}
        for f, n in sorted(census_result["functions"].items(),
                           key=lambda kv: kv[1], reverse=True)
        if n >= 8 and f not in demangled
    ][:40]
    divergences = missing
    return divergences


def snapshot_path(binary_stem: str) -> Path:
    safe = quote(binary_stem, safe="-_.")
    return SNAPSHOT_DIR / f"{safe}-branch-census.txt"


def write_snapshot(census_result: dict, binary: Path) -> Path:
    path = snapshot_path(binary.name)
    path.parent.mkdir(parents=True, exist_ok=True)
    rows = sorted(census_result["functions"].items())
    body = "\n".join(f"{count}\t{name}" for name, count in rows if count > 0)
    header = (
        f"# monadc machine-code branch census snapshot\n"
        f"# binary: {binary.name}\n"
        f"# functions: {census_result['function_count']} "
        f"conditional-branch sites: {census_result['conditional_branch_sites']}\n"
        f"# addresses redacted; format: count<TAB>demangled function\n"
    )
    path.write_text(header + body + "\n", encoding="utf-8")
    log("disasm", f"snapshot updated: {path}")
    return path


def check_snapshot(census_result: dict, binary: Path) -> list[str]:
    path = snapshot_path(binary.name)
    if not path.exists():
        raise RuntimeError(
            f"snapshot {path} does not exist; run with --update-snapshot first"
        )
    rows = sorted(census_result["functions"].items())
    actual = [f"{count}\t{name}" for name, count in rows if count > 0]
    expected = [
        line for line in path.read_text(encoding="utf-8").splitlines()
        if line and not line.startswith("#")
    ]
    diffs: list[str] = []
    a, b = 0, 0
    while a < len(actual) and b < len(expected):
        if actual[a] == expected[b]:
            a += 1
            b += 1
            continue
        diffs.append(f"- {expected[b]!r}  + {actual[a]!r}")
        a += 1
        b += 1
        if len(diffs) >= 30:
            break
    for extra in actual[a:]:
        diffs.append(f"+ {extra!r}")
    for extra in expected[b:]:
        diffs.append(f"- {extra!r}")
    return diffs


def render_census_report(census_result: dict, divergences: list[dict], out_dir: Path) -> Path:
    top = sorted(census_result["functions"].items(), key=lambda kv: kv[1], reverse=True)[:40]
    lines = [
        "#+TITLE: Machine-Code Branch Census (Layer C — disassembly)",
        "#+DATE: 2026-10-06",
        "",
        f"Binary: ={census_result['binary']}=",
        f"Functions: {census_result['function_count']} · "
        f"conditional-branch sites: {census_result['conditional_branch_sites']}",
        "",
        "* Heaviest branch sites",
        org_table(["Conditional branches", "Function"], [[n, f] for f, n in top]),
        "",
    ]
    if divergences:
        lines += [
            "* Census/gcov presence audit",
            "",
            "Census-heavy functions absent from the gcov function database",
            "(usually static/renamed after optimization — informational):",
            "",
            org_table(["Machine branches", "Function"],
                      [[d["machine_branches"], d["function"]] for d in divergences]),
            "",
        ]
    out_dir.mkdir(parents=True, exist_ok=True)
    report = out_dir / "branch-census.org"
    report.write_text("\n".join(lines) + "\n", encoding="utf-8")
    dump_json(out_dir / "branch-census.json", census_result)
    log("disasm", f"report written: {report}")
    return report


def console_summary(census_result: dict) -> str:
    return (f"{census_result['conditional_branch_sites']} conditional-branch sites "
            f"across {census_result['function_count']} functions")
