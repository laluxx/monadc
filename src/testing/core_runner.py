#!/usr/bin/env python3

import os
import re
import shutil
import subprocess
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path

from .monad_binary import resolve_monad_binary
from src.tooling.console import Console, color_enabled, format_duration_ns

ROOT = Path(__file__).resolve().parents[2]
CORE_ROOT = ROOT / os.environ.get("MONAD_CORE_ROOT", "core")
MONAD = resolve_monad_binary()
UI = Console(color=color_enabled("always"), project="monad")
TRACKED_FILES: set[Path] | None = None


@dataclass
class ModuleResult:
    path: Path
    passed: bool
    elapsed_ns: int
    output: str
    assertions: int


def discover_modules() -> list[Path]:
    modules = [
        path
        for path in sorted(CORE_ROOT.rglob("*.mon"))
        if path.is_file()
        if not any(part.startswith(".") for part in path.relative_to(CORE_ROOT).parts)
        if has_active_tests_block(path)
    ]
    selected = os.environ.get("MONAD_CORE_TEST_FILTER")
    return [path for path in modules if selected in str(path)] if selected else modules


def has_active_tests_block(path: Path) -> bool:
    for line in path.read_text(encoding="utf-8").splitlines():
        stripped = line.lstrip()
        if stripped.startswith(";;"):
            continue
        if re.match(r"^\(?tests(?:\s|$)", stripped):
            return True
    return False


def count_assertions(path: Path) -> int:
    count = 0
    for line in path.read_text(encoding="utf-8").splitlines():
        stripped = line.lstrip()
        if stripped.startswith(";;"):
            continue
        if re.match(r"^\(?assert-eq(?:\s|\(|$)", stripped):
            count += 1
    return count


def run_module(path: Path) -> ModuleResult:
    before = artifact_snapshot(path)
    start = time.perf_counter_ns()
    env = os.environ.copy()
    keep_home = os.environ.get("MONAD_KEEP_CORE_TEST_HOME")
    home_context = (
        tempfile.TemporaryDirectory(prefix="monadc-core-home-")
        if not keep_home else None
    )
    home = home_context.name if home_context else tempfile.mkdtemp(prefix="monadc-core-home-")
    try:
        home_path = Path(home)
        temp_core = home_path / "core"
        rel = path.relative_to(CORE_ROOT)
        materialize_core_tree(temp_core, rel)
        test_file = temp_core / rel
        env["MONAD_CORE"] = str(temp_core)
        env["HOME"] = home
        result = subprocess.run(
            [str(MONAD), "test", str(test_file)],
            # The compiler names its default test executable relative to cwd;
            # its incremental linker writes <executable>.mldstate beside it.
            # Keep both in the per-module home instead of the checkout root.
            cwd=home_path,
            env=env,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            check=False,
        )
    finally:
        if home_context:
            home_context.cleanup()
        elif keep_home:
            print(f"preserved core test home: {home}")
    elapsed_ns = time.perf_counter_ns() - start
    cleanup_artifacts(path, before)
    passed = result.returncode == 0
    if passed:
        update_test_cookies(path)
    return ModuleResult(path, passed, elapsed_ns, result.stdout, count_assertions(path))


def materialize_core_tree(destination: Path, active_test: Path | None = None) -> None:
    for source in sorted(CORE_ROOT.rglob("*")):
        rel = source.relative_to(CORE_ROOT)
        if any(part.startswith(".") for part in rel.parts):
            continue
        target = destination / rel
        if source.is_dir():
            target.mkdir(parents=True, exist_ok=True)
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        if source.suffix == ".mon":
            include_tests = active_test is None or source.relative_to(CORE_ROOT) == active_test
            text = (source.read_text(encoding="utf-8") if include_tests
                    else materialize_test_source(source, False))
            target.write_text(text, encoding="utf-8")
        else:
            shutil.copy2(source, target)


def materialize_test_source(path: Path, include_tests: bool = True) -> str:
    lines = path.read_text(encoding="utf-8").splitlines()
    out: list[str] = []
    assertions: list[str] = []
    in_tests = False
    test_indent = 0
    open_drawer: str | None = None
    open_drawer_line = 0

    for line_number, line in enumerate(lines, start=1):
        stripped = line.lstrip()
        indent = len(line) - len(stripped)
        if not in_tests and parse_tests_heading(stripped):
            assertions = []
            in_tests = True
            test_indent = indent
            open_drawer = None
            open_drawer_line = 0
            continue
        if in_tests:
            if stripped and indent <= test_indent and not stripped.startswith(";;"):
                if open_drawer is not None:
                    raise ValueError(
                        f"{path}:{open_drawer_line}: unclosed test drawer :{open_drawer}:"
                    )
                if include_tests:
                    out.append(format_tests_block(assertions))
                in_tests = False
            else:
                drawer = parse_test_drawer(stripped)
                if drawer:
                    if open_drawer is None:
                        open_drawer = drawer
                        open_drawer_line = line_number
                    elif open_drawer == drawer:
                        open_drawer = None
                        open_drawer_line = 0
                    else:
                        raise ValueError(
                            f"{path}:{line_number}: test drawer :{drawer}: cannot open before closing :{open_drawer}:"
                        )
                    continue
                converted = convert_test_line(stripped)
                if converted:
                    assertions.append(converted)
                continue
        out.append(line)

    if in_tests:
        if open_drawer is not None:
            raise ValueError(f"{path}:{open_drawer_line}: unclosed test drawer :{open_drawer}:")
        if include_tests:
            out.append(format_tests_block(assertions))
    return "\n".join(out) + "\n"


def parse_tests_heading(stripped: str) -> re.Match[str] | None:
    return re.fullmatch(r"tests(?:\s+\[\d*/\d*\])?", stripped)


def update_test_cookies(path: Path) -> bool:
    lines = path.read_text(encoding="utf-8").splitlines(keepends=True)
    changed = False
    out: list[str] = []
    index = 0

    while index < len(lines):
        line = lines[index]
        body = line[:-1] if line.endswith("\n") else line
        newline = "\n" if line.endswith("\n") else ""
        stripped = body.lstrip()
        indent = len(body) - len(stripped)
        match = re.fullmatch(r"tests\s+\[\d*/\d*\]", stripped)

        if not match:
            out.append(line)
            index += 1
            continue

        count = 0
        scan = index + 1
        while scan < len(lines):
            scan_body = lines[scan][:-1] if lines[scan].endswith("\n") else lines[scan]
            scan_stripped = scan_body.lstrip()
            scan_indent = len(scan_body) - len(scan_stripped)
            if scan_stripped and scan_indent <= indent and not scan_stripped.startswith(";;"):
                break
            if re.match(r"assert-eq(?:\s|\(|$)", scan_stripped):
                count += 1
            scan += 1

        replacement = f"{body[:indent]}tests [{count}/{count}]{newline}"
        out.append(replacement)
        changed = changed or replacement != line
        index += 1

    if changed:
        path.write_text("".join(out), encoding="utf-8")
    return changed


def format_tests_block(assertions: list[str]) -> str:
    if not assertions:
        return "(tests)"
    return f"(tests {' '.join(assertions)})"


def convert_test_line(stripped: str) -> str:
    if not stripped or stripped.startswith(";;"):
        return ""
    if stripped.startswith(":"):
        return ""
    if not stripped.startswith("assert-eq "):
        return stripped
    value = stripped.removeprefix("assert-eq ").strip()
    if value.endswith(")"):
        value = value[:-1].rstrip()
    parts = split_top_level(value, 3)
    if len(parts) != 3:
        return f";; malformed core test: {stripped}"
    return f"(assert-eq {parts[0]} {parts[1]} {parts[2]})"


def parse_test_drawer(stripped: str) -> str:
    if not stripped or stripped.startswith(";;"):
        return ""
    match = re.fullmatch(r":([^:]+):", stripped)
    if match:
        return match.group(1)
    if stripped.startswith(":"):
        raise ValueError(f"invalid test drawer marker: {stripped}")
    return ""


def split_top_level(value: str, limit: int) -> list[str]:
    parts: list[str] = []
    start = 0
    depth = 0
    in_string = False
    escape = False
    for index, char in enumerate(value):
        if in_string:
            if escape:
                escape = False
            elif char == "\\":
                escape = True
            elif char == "\"":
                in_string = False
            continue
        if char == "\"":
            in_string = True
            continue
        if char in "([{":
            depth += 1
            continue
        if char in ")]}":
            depth -= 1
            continue
        if char.isspace() and depth == 0:
            token = value[start:index].strip()
            if token:
                parts.append(token)
                if len(parts) == limit - 1:
                    rest = value[index:].strip()
                    if rest:
                        parts.append(rest)
                    return parts
            start = index + 1
    tail = value[start:].strip()
    if tail:
        parts.append(tail)
    return parts


def artifact_snapshot(path: Path) -> set[Path]:
    return {candidate for candidate in artifact_candidates(path) if candidate.exists()}


def artifact_candidates(path: Path) -> list[Path]:
    stem = path.with_suffix("")
    return [
        stem,
        Path(f"{stem}_test"),
        stem.with_suffix(".o"),
        Path(f"{stem}_test.o"),
        stem.with_suffix(".ll"),
        stem.with_suffix(".bc"),
        stem.with_suffix(".s"),
        stem.with_suffix(".json"),
    ]


def cleanup_artifacts(path: Path, before: set[Path]) -> None:
    for candidate in artifact_candidates(path):
        resolved = candidate.resolve()
        if (candidate.exists()
                and resolved not in before
                and resolved not in tracked_files()):
            if candidate.is_dir():
                shutil.rmtree(candidate)
            else:
                candidate.unlink()


def tracked_files() -> set[Path]:
    global TRACKED_FILES
    if TRACKED_FILES is None:
        result = subprocess.run(
            ["git", "ls-files", "core"],
            cwd=ROOT,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            check=False,
        )
        TRACKED_FILES = {
            (ROOT / line).resolve()
            for line in result.stdout.splitlines()
            if line.strip()
        }
    return TRACKED_FILES


def format_duration(elapsed_ns: int) -> str:
    return format_duration_ns(elapsed_ns)


def print_result(result: ModuleResult, index: int, total: int, name_width: int) -> None:
    name = str(result.path.relative_to(ROOT))
    duration = format_duration(result.elapsed_ns)
    checks = f"{result.assertions} assertion{'s' if result.assertions != 1 else ''}"
    marker_kind = "ok" if result.passed else "fail"
    marker_color = UI.theme.success if result.passed else UI.theme.error
    marker = UI.paint(marker_color, UI.mark(marker_kind))
    counter_width = max(2, len(str(total)))
    counter = UI.dim(f"{index:0{counter_width}d}/{total:0{counter_width}d}")
    available_name = max(24, UI.width() - 48)
    column_width = min(name_width, available_name)
    display_name = name if len(name) >= column_width else name.ljust(column_width)
    timing = UI.dim(duration.rjust(9))
    print(f"{UI.timestamp_prefix()}{marker} {counter}  {display_name}  {timing}  {UI.dim(checks)}", flush=True)
    if not result.passed:
        print_failure(result.output)


def print_failure(output: str) -> None:
    diagnostics = extract_diagnostics(output)
    print("   primary diagnostics:")
    for line in diagnostics:
        if looks_like_file_diagnostic(line):
            print(line)
        else:
            print(f"   {line}")
    tail = full_output_tail(output)
    if tail:
        print("   --- full output tail ---")
        for line in tail:
            print(f"   {line}")


def full_output_tail(output: str, limit: int = 120) -> list[str]:
    clean = strip_ansi(output)
    lines = [line.rstrip() for line in clean.splitlines()]
    lines = [line for line in lines if line.strip()]
    return lines[-limit:]


def looks_like_file_diagnostic(line: str) -> bool:
    return bool(re.match(r"^(?:/|\.?[^:\s]+/)[^:\n]+:\d+:\d+:\s", line))


def extract_diagnostics(output: str) -> list[str]:
    clean = strip_ansi(output)
    lines = clean.rstrip().splitlines()
    diagnostics: list[str] = []
    seen: set[str] = set()

    for index, line in enumerate(lines):
        if is_primary_diagnostic(line):
            block = collect_diagnostic_block(lines, index)
            for item in block:
                if item not in seen:
                    diagnostics.append(item)
                    seen.add(item)
            if len(diagnostics) >= 12:
                break

    if not diagnostics:
        for line in reversed(lines):
            stripped = line.strip()
            if stripped and not is_trace_line(stripped):
                diagnostics.append(stripped)
                break

    return diagnostics[:14] or ["module failed without diagnostic output"]


def is_primary_diagnostic(line: str) -> bool:
    stripped = line.strip()
    return (
        " error:" in stripped
        or stripped.startswith("error:")
        or "Type inference failed" in stripped
        or "Dependent Type Error" in stripped
        or stripped == "test build failed"
        or stripped.startswith("[error]")
    )


def collect_diagnostic_block(lines: list[str], start: int) -> list[str]:
    block: list[str] = []
    for line in lines[start:start + 8]:
        stripped = line.strip()
        if not stripped:
            if block:
                break
            continue
        if is_trace_line(stripped) and block:
            break
        block.append(stripped)
        if stripped == "test build failed":
            break
    return block


def is_trace_line(line: str) -> bool:
    prefixes = (
        "│", "├", "└", "DEBUG ", "DEFINED ", "=== ", "[dep]",
        "wrote object:", "module:",
    )
    return line.startswith(prefixes)


def strip_ansi(value: str) -> str:
    return re.sub(r"\x1b\[[0-9;]*m", "", value)


def main() -> int:
    modules = discover_modules()
    assertion_target = sum(count_assertions(module) for module in modules)
    name_width = max((len(str(module.relative_to(ROOT))) for module in modules), default=0)

    UI.header("core-test", "core + prelude module verification")
    UI.section("Selection")
    UI.row("modules", str(len(modules)))
    UI.row("assertions", str(assertion_target))
    selected = os.environ.get("MONAD_CORE_TEST_FILTER")
    if selected:
        UI.row("filter", selected)

    results: list[ModuleResult] = []
    started = time.perf_counter_ns()
    UI.section("Modules")
    for index, module in enumerate(modules, start=1):
        result = run_module(module)
        results.append(result)
        print_result(result, index, len(modules), name_width)
    elapsed_ns = time.perf_counter_ns() - started

    failures = [result for result in results if not result.passed]
    passed = len(results) - len(failures)
    assertion_total = sum(result.assertions for result in results)
    durations = sorted(result.elapsed_ns for result in results)
    mean_ns = sum(durations) // len(durations) if durations else 0
    p95_index = min(len(durations) - 1, max(0, (95 * len(durations) + 99) // 100 - 1)) if durations else 0
    p95_ns = durations[p95_index] if durations else 0
    slowest = max(results, key=lambda result: result.elapsed_ns, default=None)

    UI.section("Summary")
    UI.row("modules", str(len(results)))
    UI.row("assertions", str(assertion_total))
    passed_mark = UI.paint(UI.theme.success, UI.mark("ok")) if passed else UI.dim(UI.glyph("·", "-"))
    UI.row("passed", str(passed), passed_mark)
    failed_mark = UI.paint(UI.theme.error, UI.mark("fail")) if failures else UI.dim(UI.glyph("·", "-"))
    UI.row("failed", str(len(failures)), failed_mark)
    UI.row("wall", format_duration(elapsed_ns))
    UI.row("mean/module", format_duration(mean_ns))
    UI.row("p95/module", format_duration(p95_ns))
    if slowest is not None:
        UI.row("slowest", f"{slowest.path.relative_to(ROOT)} · {format_duration(slowest.elapsed_ns)}")

    if failures:
        UI.fail(
            f"{len(failures)} core/prelude module{'s' if len(failures) != 1 else ''} failed "
            f"· {passed}/{len(results)} passed · {format_duration(elapsed_ns)}"
        )
        return 1
    module_word = "module" if len(results) == 1 else "modules"
    assertion_word = "assertion" if assertion_total == 1 else "assertions"
    UI.ok(
        f"core/prelude green · {len(results)} {module_word} · {assertion_total} {assertion_word} "
        f"· {format_duration(elapsed_ns)}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
