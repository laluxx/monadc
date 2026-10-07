"""Shared helpers: paths, subprocess execution, FNV-1a, report formatting."""
from __future__ import annotations

import fnmatch
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SUITE_DIR = Path(__file__).resolve().parents[1]
DEFAULT_OUT = ROOT / "build" / "coverage"
COVERAGE_BUILD_DIR = ROOT / "build-coverage"

# Subsystem rollup: source path substring -> label. Order matters (first hit).
SUBSYSTEMS: list[tuple[str, str]] = [
    ("src/emit/", "emit"),
    ("src/tooling/linker/", "linker"),
    ("src/glyph/", "glyph"),
    ("src/qtt/", "qtt"),
    ("src/concurrency/", "concurrency"),
    ("src/effects/", "effects"),
    ("src/tooling/", "tooling"),
    ("src/", "core"),
]


def subsystem_for(source_path: str) -> str:
    normalized = source_path.replace("\\", "/")
    for needle, label in SUBSYSTEMS:
        if needle in normalized:
            return label
    return "other"


def have_tool(name: str) -> bool:
    return shutil.which(name) is not None


def run(
    cmd: list[str],
    *,
    cwd: Path | None = None,
    env: dict[str, str] | None = None,
    timeout: int | None = None,
    capture: bool = True,
) -> subprocess.CompletedProcess[str]:
    """Run a command; return the completed process. Never raises on rc != 0."""
    merged_env = {**os.environ, **(env or {})}
    return subprocess.run(
        [str(part) for part in cmd],
        cwd=str(cwd or ROOT),
        env=merged_env,
        text=True,
        capture_output=capture,
        timeout=timeout,
        check=False,
    )


def log(step: str, message: str) -> None:
    print(f"[mcbc:{step}] {message}", flush=True)


def fnv1a64(data: bytes) -> int:
    """FNV-1a 64-bit — the same non-cryptographic hash family Zig's fuzzer
    runtime uses to key coverage files by PC-list content."""
    h = 0xCBF29CE484222325
    for byte in data:
        h ^= byte
        h = (h * 0x100000001B3) & 0xFFFFFFFFFFFFFFFF
    return h


def content_key(keys: list[str]) -> str:
    """Content-addressed id for a set of coverage sites (Zig SeenPcsHeader
    spirit: builds with different site lists never collide or cross-merge)."""
    joined = "\n".join(sorted(keys)).encode("utf-8")
    return f"{fnv1a64(joined):016x}"


def load_json(path: Path):
    import json

    return json.loads(path.read_text(encoding="utf-8"))


def dump_json(path: Path, payload) -> None:
    import json

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, sort_keys=False) + "\n", encoding="utf-8")


def matches_any(name: str, patterns: list[str]) -> bool:
    return any(fnmatch.fnmatch(name, pat) for pat in patterns)


def pct(hits: int, total: int) -> float:
    return (100.0 * hits / total) if total else 100.0


def org_table(headers: list[str], rows: list[list]) -> str:
    """Render an org-mode table with aligned pipes."""
    widths = [len(h) for h in headers]
    for row in rows:
        for i, cell in enumerate(row):
            widths[i] = max(widths[i], len(str(cell)))
    def fmt(cells: list) -> str:
        return "| " + " | ".join(str(c).ljust(widths[i]) for i, c in enumerate(cells)) + " |"
    sep = "|" + "|".join("-" * (w + 2) for w in widths) + "|"
    lines = [fmt(headers), sep]
    lines.extend(fmt(row) for row in rows)
    return "\n".join(lines)


def eprint(*args) -> None:
    print(*args, file=sys.stderr, flush=True)
