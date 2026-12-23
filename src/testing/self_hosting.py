"""Measure how much of the native compiler's own source it can compile.

Every module that the driver imports, directly or not, goes through the
driver by itself. The stage that rejects a module is how far it got. The
compiler is self-hosting only when all of them pass and the rebuilt driver
works, which `./make bootstrap` checks; this only counts.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CORE = ROOT / "core"
SEARCH = (CORE, CORE / "Syntax" / "Agda", CORE / "prelude")
ENTRY = "Compiler.Driver.NativeCli"
RECORD = ROOT / "src" / "testing" / "self_hosting.json"
CHART = ROOT / ".github" / "assets" / "self-hosting.svg"
# Each stage a module can clear, in order, and the message of the next one.
STAGES = ("lexed", "parsed", "resolved", "compiled")
# A fault in an imported module leaves this one unresolved.
# An operator that nothing declares is met while parsing, but is not a syntax error.
REJECTS = {"import ": 2, "lexer:": 0, "parser: in '": 2, "parser:": 1, "surface:": 2, "resolver:": 2, "lowering:": 3, "native:": 3}


# What a module needs next, by a part of the message that rejects it.
NEEDS = (("Waiting for an import", r"^import "),
         ("Types with parameters", r"a parameter that is a type|data type of this kind"),
         ("Nested patterns", r"as a pattern"), ("Strings, lists and lambdas", r"expected expression;|named '\+\+'"),
         ("Type aliases", r"type aliases"), ("Type classes", r"type classes|instances"))


def need(reason: str) -> str:
    return next((name for name, pattern in NEEDS if re.search(pattern, reason)), "Other forms")


def closure() -> list[Path]:
    """The entry module and everything it imports, sorted by path."""
    found: dict[str, Path] = {}
    pending = [ENTRY]
    while pending:
        name = pending.pop()
        if name in found:
            continue
        candidates = [root / (name.replace(".", "/") + ".mon") for root in SEARCH]
        path = next((path for path in candidates if path.is_file()), None)
        if path is None:
            raise SystemExit(f"self-hosting: no source for module {name}")
        found[name] = path
        pending += re.findall(r"^(?:open )?import ([A-Z][\w.]*)",
                              path.read_text(encoding="utf-8"), re.M)
    return sorted(found.values())


def stages_cleared(monad: str, source: Path, work: Path) -> tuple[int, str]:
    output = work / source.relative_to(CORE).with_suffix("").as_posix().replace("/", ".")
    try:
        result = subprocess.run([monad, "--backend=x86-64", str(source), "-o", str(output)],
                                capture_output=True, text=True, timeout=120)
    except subprocess.TimeoutExpired:
        return 0, "timed out"
    if result.returncode == 0:
        return len(STAGES), "compiled"
    message = (result.stdout + result.stderr).strip()
    for prefix, cleared in REJECTS.items():
        # A library has no `main`; that is not a fault in the module.
        if "native: entry contract" in message:
            return len(STAGES), "compiled"
        if "x86-64: " + prefix in message:
            return cleared, message.split("x86-64: ", 1)[1].splitlines()[0]
    raise SystemExit(f"self-hosting: unexpected failure on {source}:\n{message}")


def measure() -> tuple[dict, dict[str, tuple[int, str]]]:
    monad = os.environ.get("MONAD_BINARY", str(ROOT / "build" / "bin" / "monad"))
    modules = closure()
    with tempfile.TemporaryDirectory(prefix="monadc-self-hosting-") as td:
        work = Path(td)
        # Build the cached driver once before asking for it in parallel.
        first = work / "First.mon"
        first.write_text("module First where\nmain : Signed64\nmain = 0\n", encoding="utf-8")
        subprocess.run([monad, "--backend=x86-64", str(first), "-o", str(work / "first")],
                       check=True, timeout=900)
        with ThreadPoolExecutor(min(4, os.cpu_count() or 1)) as pool:
            results = list(pool.map(lambda path: stages_cleared(monad, path, work), modules))
    detail = {str(path.relative_to(ROOT)): result for path, result in zip(modules, results)}
    counts = {"modules": len(modules)}
    for index, stage in enumerate(STAGES):
        counts[stage] = sum(cleared > index for cleared, _ in results)
    needs = Counter(need(reason) for cleared, reason in results if cleared < len(STAGES))
    counts["needs"] = dict(sorted(needs.items(), key=lambda item: (-item[1], item[0])))
    return counts, detail


DONE, MISSING = "#28483a", "#c8402f"


def chart(counts: dict) -> str:
    total, left, width, rows = counts["modules"], 210, 850, []
    for index, stage in enumerate(STAGES):
        y, count = 92 + index * 42, counts[stage]
        color = DONE if count == total else MISSING
        rows.append(
            f'  <text x="60" y="{y + 16}" font-size="20" font-weight="600" fill="#12241c">{stage.capitalize()}</text>\n'
            f'  <rect x="{left}" y="{y}" width="{width}" height="20" rx="10" fill="{color}" fill-opacity=".18"/>\n'
            + (f'  <rect x="{left}" y="{y}" width="{max(20, width * count / total):.1f}" height="20" rx="10" fill="{color}"/>\n' if count else "")
            + f'  <text x="1220" y="{y + 16}" text-anchor="end" font-size="20" font-weight="600" fill="{color}">{count} / {total}</text>\n')
    # What stops the rest, most common first, in two columns.
    needs, height = list(counts["needs"].items()), 280
    if needs:
        rows.append('  <path d="M60 278H1220" stroke="#12241c" stroke-opacity=".14"/>\n'
                    '  <text x="60" y="318" font-size="20" font-weight="600" fill="#12241c">First thing that stops each module</text>\n')
        for index, (name, count) in enumerate(needs):
            x, y = 60 + index % 2 * 600, 344 + index // 2 * 36
            rows.append(
                f'  <rect x="{x}" y="{y}" width="{max(6, 200 * count / total):.1f}" height="16" rx="3" fill="{MISSING}" fill-opacity=".75"/>\n'
                f'  <text x="{x + 216}" y="{y + 14}" font-size="18" font-weight="600" fill="#12241c">{count}</text>\n'
                f'  <text x="{x + 260}" y="{y + 14}" font-size="18" fill="#12241c">{name}</text>\n')
        height = 344 + (len(needs) + 1) // 2 * 36 + 20
    complete = counts["compiled"] == total
    status = "Every module compiles" if complete else "Not self-hosting yet"
    title = f"{status}: {counts['parsed']} of {total} compiler modules parse and {counts['compiled']} compile natively"
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1280 {height}" role="img" aria-labelledby="t" '
            "font-family=\"system-ui, -apple-system, 'Segoe UI', Helvetica, Arial, sans-serif\">\n"
            f'  <title id="t">{title}</title>\n'
            f'  <rect width="1280" height="{height}" rx="20" fill="#faf8f2"/>\n'
            '  <text x="60" y="54" font-size="24" font-weight="600" fill="#12241c">The compiler\'s own modules, compiled by itself</text>\n'
            f'  <rect x="960" y="26" width="260" height="40" rx="20" fill="{DONE if complete else MISSING}"/>\n'
            f'  <text x="1090" y="53" text-anchor="middle" font-size="19" font-weight="600" fill="#faf8f2">{status}</text>\n'
            + "".join(rows) + "</svg>\n")


def claim() -> int:
    """Fail until the recorded counts say that every module compiles."""
    counts = json.loads(RECORD.read_text(encoding="utf-8"))
    for stage in STAGES:
        print(f"{stage:9} {counts[stage]:4} / {counts['modules']}")
    if counts["compiled"] == counts["modules"]:
        return 0
    print(f"self-hosting: not yet; {counts['modules'] - counts['compiled']} of the compiler's "
          "own modules do not compile natively", file=sys.stderr)
    return 1


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--update", action="store_true", help="record the current counts and redraw the chart")
    parser.add_argument("--detail", action="store_true", help="print what stopped each module")
    parser.add_argument("--claim", action="store_true", help="fail unless every module is recorded as compiling")
    options = parser.parse_args()
    if options.claim:
        return claim()
    counts, detail = measure()
    for stage in STAGES:
        print(f"{stage:9} {counts[stage]:4} / {counts['modules']}")
    if options.detail:
        for name, (_, reason) in detail.items():
            print(f"{name}: {reason}")
    if options.update:
        RECORD.write_text(json.dumps(counts, indent=2) + "\n", encoding="utf-8")
        CHART.write_text(chart(counts), encoding="utf-8")
        return 0
    recorded = json.loads(RECORD.read_text(encoding="utf-8"))
    if counts != recorded or CHART.read_text(encoding="utf-8") != chart(counts):
        print(f"self-hosting: measured {counts}, but {recorded} is recorded.\n"
              "A lower count is a regression. Otherwise run "
              "python3 -m src.testing.self_hosting --update", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
