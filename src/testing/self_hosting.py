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
REJECTS = {"lexer:": 0, "parser:": 1, "resolver:": 2, "lowering:": 3, "native:": 3}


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


def measure() -> tuple[dict[str, int], dict[str, tuple[int, str]]]:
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
    return counts, detail


def chart(counts: dict[str, int]) -> str:
    total, width, rows = counts["modules"], 520, []
    for index, stage in enumerate(STAGES):
        y, count = 62 + index * 34, counts[stage]
        rows.append(
            f'  <text x="24" y="{y + 13}">{stage}</text>\n'
            f'  <rect x="120" y="{y}" width="{width}" height="16" rx="8" fill="#8884"/>\n'
            f'  <rect x="120" y="{y}" width="{width * count / total:.1f}" height="16" rx="8" fill="#2f9e6e"/>\n'
            f'  <text x="{140 + width}" y="{y + 13}">{count} / {total}</text>\n')
    title = f"Self-hosting progress: {counts['compiled']} of {total} compiler modules compile natively"
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 760 206" role="img" aria-label="{title}">\n'
            f'  <title>{title}</title>\n'
            '  <style>text{font:14px ui-monospace,SFMono-Regular,Menlo,monospace;fill:#57606a}'
            '.t{font-weight:600}@media(prefers-color-scheme:dark){text{fill:#9da7b1}}</style>\n'
            f'  <text class="t" x="24" y="34">Compiler modules the native backend accepts</text>\n'
            + "".join(rows) + "</svg>\n")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--update", action="store_true", help="record the current counts and redraw the chart")
    parser.add_argument("--detail", action="store_true", help="print what stopped each module")
    options = parser.parse_args()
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
