"""Layer A step 3: aggregate gcov JSON into branch-arc and condition-term
coverage, and render the .org report.

gcov's JSON database (GCC 9+, `gcov -t --json-format <file>.gcda`)
contains, per source line: arc `branches` (count/fallthrough/throw) and
— when compiled with -fcondition-coverage — `conditions` with per-outcome
`covered` vectors. We aggregate to:

  * branch-arc coverage: arcs taken / arcs total (the machine-code branch
    ground truth for instrumented builds)
  * condition-term coverage: independent outcome terms exercised / total
    (MC/DC-flavoured; finer than branch-arc)
  * per-subsystem rollups (core, linker, glyph, qtt, tooling, emit, ...)
    so subsystem owners get their own number.
"""
from __future__ import annotations

from collections import defaultdict
from pathlib import Path

from .util import (
    COVERAGE_BUILD_DIR,
    DEFAULT_OUT,
    ROOT,
    dump_json,
    have_tool,
    log,
    org_table,
    pct,
    run,
    subsystem_for,
)


def _iter_gcda_files() -> list[Path]:
    return sorted(COVERAGE_BUILD_DIR.rglob("*.gcda"))


def _gcov_json_for(gcda: Path) -> dict:
    # GCC 14+: -b populates arc branches in JSON, -g populates conditions
    # (masking MC/DC). Without them the JSON silently has neither.
    proc = run(["gcov", "-t", "-b", "-g", "--json-format", str(gcda)],
               cwd=COVERAGE_BUILD_DIR, timeout=300)
    if proc.returncode != 0 or not proc.stdout.strip():
        raise RuntimeError(f"gcov failed for {gcda}:\n{proc.stderr[-2000:]}")
    import json

    return json.loads(proc.stdout)


def collect_gcov() -> dict:
    """Parse every .gcda under build-coverage and aggregate coverage."""
    if not have_tool("gcov"):
        raise RuntimeError("gcov not found on PATH")
    gcdas = _iter_gcda_files()
    if not gcdas:
        raise RuntimeError(
            "no .gcda counter files under build-coverage/ — run the corpus layer first"
        )

    files: dict[str, dict] = {}
    functions: dict[str, dict] = {}
    for gcda in gcdas:
        payload = _gcov_json_for(gcda)
        base_dir = payload.get("current_working_directory", "")
        for f in payload.get("files", []):
            path = f.get("file", "")
            if base_dir and not path.startswith("/"):
                path = str(Path(base_dir) / path)
            if "/usr/" in path or "/include/" in path:
                continue
            record = files.setdefault(
                path,
                {
                    "file": path,
                    "subsystem": subsystem_for(path),
                    "lines_total": 0,
                    "lines_hit": 0,
                    "branch_arcs_total": 0,
                    "branch_arcs_hit": 0,
                    "cond_terms_total": 0,
                    "cond_terms_hit": 0,
                    "uncovered_branches": [],
                },
            )
            for line in f.get("lines", []):
                record["lines_total"] += 1
                if line.get("count", 0) > 0:
                    record["lines_hit"] += 1
                for i, arc in enumerate(line.get("branches", [])):
                    record["branch_arcs_total"] += 1
                    if arc.get("count", 0) > 0:
                        record["branch_arcs_hit"] += 1
                    elif len(record["uncovered_branches"]) < 12:
                        kind = "fallthrough" if arc.get("fallthrough") else (
                            "throw" if arc.get("throw") else "jump"
                        )
                        record["uncovered_branches"].append(
                            {"line": line.get("line_number"), "arc": i, "kind": kind}
                        )
                for cond in line.get("conditions", []):
                    # gcov JSON v2: "covered" is the number of independent
                    # outcome terms exercised; the not_covered_* lists name
                    # the term positions still never true / never false.
                    covered_terms = cond.get("covered", 0)
                    total_terms = (covered_terms
                                   + len(cond.get("not_covered_true", []))
                                   + len(cond.get("not_covered_false", [])))
                    record["cond_terms_total"] += total_terms
                    record["cond_terms_hit"] += covered_terms
        # gcov JSON v1 has top-level "functions"; v2 nests them per file.
        for fn in payload.get("functions", []) + f.get("functions", []):
            name = fn.get("demangled_name") or fn.get("name") or ""
            record = functions.setdefault(
                name,
                {"name": name, "start_line": fn.get("start_line"),
                 "file": path, "execution_count": 0, "blocks": fn.get("blocks", 0)},
            )
            record["execution_count"] = max(record["execution_count"], fn.get("execution_count", 0))

    if not files:
        raise RuntimeError(
            "gcov parsed zero source files from the .gcda database — "
            "either no instrumented process ran or the gcov JSON "
            "schema changed; inspect build-coverage/**/*.gcda manually"
        )
    return {"files": files, "functions": functions}


def rollups(result: dict) -> dict:
    by_sub: dict[str, dict] = defaultdict(lambda: {
        "branch_arcs_total": 0, "branch_arcs_hit": 0,
        "cond_terms_total": 0, "cond_terms_hit": 0,
        "lines_total": 0, "lines_hit": 0, "files": 0,
    })
    for record in result["files"].values():
        agg = by_sub[record["subsystem"]]
        for key in ("branch_arcs_total", "branch_arcs_hit", "cond_terms_total",
                    "cond_terms_hit", "lines_total", "lines_hit"):
            agg[key] += record[key]
        agg["files"] += 1
    total = {
        key: sum(rec[key] for rec in result["files"].values())
        for key in ("branch_arcs_total", "branch_arcs_hit", "cond_terms_total",
                    "cond_terms_hit", "lines_total", "lines_hit")
    }
    return {"by_subsystem": dict(by_sub), "overall": total}


def render_report(result: dict, rollup: dict, out_dir: Path, *, top_n: int = 25) -> Path:
    files = sorted(
        result["files"].values(),
        key=lambda r: r["branch_arcs_total"],
        reverse=True,
    )
    overall = rollup["overall"]
    lines: list[str] = []
    lines.append("#+TITLE: Machine-Code Branch Coverage Report (Layer A — instrumented)")
    lines.append("#+DATE: 2026-10-06")
    lines.append("")
    lines.append("* Summary")
    lines.append("")
    lines.append(org_table(
        ["Metric", "Covered", "Total", "Percent"],
        [
            ["Executed lines", overall["lines_hit"], overall["lines_total"],
             f"{pct(overall['lines_hit'], overall['lines_total']):.1f}%"],
            ["Branch arcs (taken)", overall["branch_arcs_hit"], overall["branch_arcs_total"],
             f"{pct(overall['branch_arcs_hit'], overall['branch_arcs_total']):.1f}%"],
            ["Condition terms (MC/DC-style)", overall["cond_terms_hit"], overall["cond_terms_total"],
             f"{pct(overall['cond_terms_hit'], overall['cond_terms_total']):.1f}%"],
        ],
    ))
    lines.append("")
    lines.append("Branch arcs are CFG edges in the instrumented machine code of the "
                 "compiler itself; condition terms are independent outcome positions "
                 "recorded by GCC's -fcondition-coverage (GCC 14+).")
    lines.append("")
    lines.append("* Per-subsystem rollup")
    lines.append("")
    rows = []
    for name, agg in sorted(rollup["by_subsystem"].items()):
        rows.append([
            name, agg["files"],
            f"{pct(agg['branch_arcs_hit'], agg['branch_arcs_total']):.1f}%",
            f"{pct(agg['cond_terms_hit'], agg['cond_terms_total']):.1f}%",
            f"{pct(agg['lines_hit'], agg['lines_total']):.1f}%",
        ])
    lines.append(org_table(
        ["Subsystem", "Files", "Branch arcs", "Condition terms", "Lines"],
        rows,
    ))
    lines.append("")
    lines.append(f"* Largest files by branch-arc volume (top {top_n})")
    lines.append("")
    rows = []
    for rec in files[:top_n]:
        rel = rec["file"].replace(str(ROOT) + "/", "")
        rows.append([
            rel,
            rec["subsystem"],
            f"{pct(rec['branch_arcs_hit'], rec['branch_arcs_total']):.1f}%",
            rec["branch_arcs_total"],
            f"{pct(rec['cond_terms_hit'], rec['cond_terms_total']):.1f}%",
        ])
    lines.append(org_table(
        ["File", "Subsystem", "Branch arcs", "Arcs total", "Cond terms"],
        rows,
    ))
    lines.append("")
    lines.append("* Sample uncovered branches (hot files)")
    lines.append("")
    shown = 0
    for rec in files:
        if not rec["uncovered_branches"] or rec["branch_arcs_total"] < 50:
            continue
        rel = rec["file"].replace(str(ROOT) + "/", "")
        lines.append(f"** {rel}")
        lines.append("")
        for ub in rec["uncovered_branches"]:
            lines.append(f"- line {ub['line']} ({ub['kind']} arc never taken)")
        lines.append("")
        shown += 1
        if shown >= 10:
            break
    out_dir.mkdir(parents=True, exist_ok=True)
    report = out_dir / "branch-coverage.org"
    report.write_text("\n".join(lines) + "\n", encoding="utf-8")
    dump_json(out_dir / "branch-coverage.json", {
        "overall": rollup["overall"],
        "by_subsystem": rollup["by_subsystem"],
        "files": files,
    })
    log("instrument", f"report written: {report}")
    return report


def console_summary(rollup: dict) -> float:
    overall = rollup["overall"]
    branch_pct = pct(overall["branch_arcs_hit"], overall["branch_arcs_total"])
    cond_pct = pct(overall["cond_terms_hit"], overall["cond_terms_total"])
    log("instrument",
        f"branch arcs {overall['branch_arcs_hit']}/{overall['branch_arcs_total']} "
        f"= {branch_pct:.2f}% | condition terms {cond_pct:.2f}%")
    return branch_pct
