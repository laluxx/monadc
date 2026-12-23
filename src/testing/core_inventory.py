"""Exhaustive role and source-integrity checks for Monad sources in core/."""

from __future__ import annotations

import re
from collections import Counter
from pathlib import Path

from src.testing.core_manifest import NATIVE_MODULES, classify_core_source

MODULE_DECLARATION = re.compile(
    r"^\s*\(?module\s+([A-Z][A-Za-z0-9_]*(?:\.[A-Z][A-Za-z0-9_]*)*)\b",
    re.MULTILINE,
)
IMPORT_DECLARATION = re.compile(
    r"^\s*(?:open\s+)?import\s+([A-Za-z_][\w.]*)\b", re.MULTILINE
)

NATIVE_IMPORT_DEFECTS = {
    # Deterministic inference failure on parse-request-line-from under
    # fresh-cache dependency compilation; cached-dependency compilation
    # accepts the same source.
    "Web.HTTP": "state-dependent inference on parse-request-line-from",
    "Web.Server": "state-dependent inference via Web.HTTP",
    # Intermittent compiler SIGSEGV during fresh-cache dependency compilation.
    "IO.Directory": "intermittent compiler segfault",
}


def source_modules(core_root: Path) -> list[Path]:
    return sorted(
        path for path in core_root.rglob("*.mon")
        if path.is_file()
        and not any(part.startswith(".") for part in path.relative_to(core_root).parts)
    )


def resolve_import(core_root: Path, module_name: str) -> Path | None:
    relative = Path(*module_name.split(".")).with_suffix(".mon")
    for candidate in (
        core_root / relative,
        core_root / "prelude" / relative,
        core_root / "Syntax" / "Agda" / relative,
    ):
        if candidate.is_file():
            return candidate
    return None


def native_import_modules(core_root: Path) -> list[tuple[str, Path]]:
    core_root = Path(core_root)
    modules = []
    for relative_name in sorted(NATIVE_MODULES):
        relative = Path(relative_name)
        path = core_root / relative
        source = path.read_text(encoding="utf-8")
        if "tests" in relative.parts or re.search(r"(?m)^\s*:TEST-ID\b", source):
            continue
        match = MODULE_DECLARATION.search(source)
        if match is None:
            raise ValueError(f"native Core source lacks a module declaration: {path}")
        modules.append((match.group(1), path))
    return modules


def audit_core_sources(core_root: Path) -> tuple[Counter[str], list[str]]:
    core_root = Path(core_root)
    modules = source_modules(core_root)
    roles: Counter[str] = Counter()
    errors: list[str] = []
    discovered: set[str] = set()

    for path in modules:
        relative = path.relative_to(core_root)
        normalized = relative.as_posix()
        role = classify_core_source(relative)
        if role is None:
            errors.append(f"{normalized}: no execution/source-contract role")
            continue
        roles[role] += 1
        discovered.add(normalized)
        source = path.read_text(encoding="utf-8")
        if not source.strip():
            errors.append(f"{normalized}: empty Monad source")
            continue
        if MODULE_DECLARATION.search(source) is None:
            errors.append(f"{normalized}: missing module declaration")
        if role == "native":
            for imported in IMPORT_DECLARATION.findall(source):
                if resolve_import(core_root, imported) is None:
                    errors.append(f"{normalized}: unresolved import {imported}")

    for manifest_path in sorted(NATIVE_MODULES):
        if manifest_path not in discovered:
            errors.append(f"{manifest_path}: native role references a missing source")

    return roles, errors
