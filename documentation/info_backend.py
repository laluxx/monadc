"""Read GNU Texinfo Info manuals as bounded, source-faithful node graphs.

The native GNU Info file remains authoritative; HTML is merely a presentation
layer.  Paths are resolved from server-configured roots, never from URLs.
No third-party parser or network service is needed.
"""
from __future__ import annotations

import bz2
import functools
import gzip
import io
import lzma
import os
import re
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

MAX_FILE_BYTES = 24 * 1024 * 1024
MAX_NODES = 16000
MAX_RESULTS = 80
MAX_QUERY = 180
COMPRESSION = (".gz", ".xz", ".bz2", ".zst")
MANUAL_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.+\-]{0,127}$")
SEPARATOR = "\x1f\n"
HEADER_FIELD = re.compile(r"(?:^|,\s*)(File|Node|Next|Prev|Previous|Up):\s*", re.I)
MENU_LINE = re.compile(r"^\s*\*\s+(?!Menu:)([^\n]+)", re.M | re.I)
NOTE = re.compile(r"\*(?:note|Note)\s+(.+?):(?::|\s+)", re.I)
MAX_LINKS = 4000


class InfoError(ValueError):
    """An unknown, unsafe, unreadable, or malformed Info resource."""


def info_roots(repository_root: Path) -> tuple[Path, ...]:
    """Honor GNU's search convention and a checkout-local manual directory.

    An explicit MONAD_INFO_PATH adds (rather than replaces) search locations.
    INFOPATH with a trailing separator keeps the default system locations.
    """
    defaults = (
        repository_root / "documentation" / "info",
        Path("/usr/local/share/info"),
        Path("/usr/share/info"),
        Path("/opt/homebrew/share/info"),
    )
    configured = os.environ.get("MONAD_INFO_PATH", "")
    infopath = os.environ.get("INFOPATH", "")
    paths = [Path(entry).expanduser() for entry in configured.split(os.pathsep) if entry]
    paths += [Path(entry).expanduser() for entry in infopath.split(os.pathsep) if entry]
    if not infopath or infopath.endswith(os.pathsep):
        paths += list(defaults)
    # Checkout-local manuals must remain reachable even if INFOPATH overrides.
    paths.insert(0, defaults[0])
    unique = {}
    for path in paths:
        try:
            resolved = path.resolve()
            if resolved.is_dir():
                unique[str(resolved)] = resolved
        except OSError:
            pass
    return tuple(unique.values())


def _manual_from_filename(filename: str) -> tuple[str, int | None] | None:
    for suffix in COMPRESSION:
        if filename.endswith(suffix):
            filename = filename[: -len(suffix)]
            break
    name = filename
    # Split files can occur as xyz.info-1 or xyz-1.info.
    part = None
    match = re.fullmatch(r"(.+\.info)-(\d+)", name)
    if match:
        name, part = match.group(1), int(match.group(2))
    elif name.endswith(".info"):
        name = name[:-5]
    elif name.endswith(".inf"):
        name = name[:-4]
    elif name.endswith("-info"):
        name = name[:-5]
    elif name != "dir":
        return None
    if name.endswith(".info"):
        name = name[:-5]
    if not MANUAL_ID.fullmatch(name):
        return None
    return name, part


def _safe_file(path: Path, root: Path) -> bool:
    try:
        actual = path.resolve(strict=True)
        actual.relative_to(root.resolve(strict=True))
        return actual.is_file() and actual.stat().st_size <= MAX_FILE_BYTES
    except (ValueError, OSError):
        return False


def catalog(roots: tuple[Path, ...]) -> dict[str, tuple[Path, ...]]:
    """Return manuals indexed by stable, non-path user-facing identifiers."""
    entries: dict[str, dict[int | None, Path]] = {}
    for root in roots:
        try:
            candidates = sorted(root.iterdir())
        except OSError:
            continue
        for candidate in candidates:
            match = _manual_from_filename(candidate.name)
            if match is None or not _safe_file(candidate, root):
                continue
            name, part = match
            # Earlier roots override later ones; complete manuals may be split.
            entries.setdefault(name, {}).setdefault(part, candidate)
    found = {}
    for name, parts in entries.items():
        if None not in parts and name != "dir":
            continue
        found[name] = tuple([parts[None]] if None in parts else []) + tuple(
            parts[index] for index in sorted(k for k in parts if k is not None)
        )
    return found


def _read_bytes(path: Path) -> bytes:
    """Decompress with a strict limit, including zip-bomb protection."""
    suffix = path.suffix
    if suffix == ".zst":
        if not shutil.which("zstd"):
            raise InfoError("Reading .zst Info manuals requires the zstd utility.")
        proc = subprocess.Popen(["zstd", "-d", "-q", "-c", str(path)], stdout=subprocess.PIPE,
                                stderr=subprocess.DEVNULL)
        try:
            assert proc.stdout is not None
            data = proc.stdout.read(MAX_FILE_BYTES + 1)
            if len(data) > MAX_FILE_BYTES:
                raise InfoError("The decompressed Info manual exceeds the size limit.")
            if proc.wait(timeout=8) != 0:
                raise InfoError("Unable to decompress Info manual.")
            return data
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait()
    opener = {".gz": gzip.open, ".xz": lzma.open, ".bz2": bz2.open}.get(suffix, open)
    try:
        with opener(path, "rb") as stream:
            data = stream.read(MAX_FILE_BYTES + 1)
    except (OSError, EOFError, lzma.LZMAError) as exc:
        raise InfoError("Unable to read Info manual.") from exc
    if len(data) > MAX_FILE_BYTES:
        raise InfoError("The decompressed Info manual exceeds the size limit.")
    return data


def _decode(data: bytes) -> str:
    # Info manuals have historically used several encodings.  Do not destroy
    # undecodable content: Unicode replacement makes it visible, not executable.
    match = re.search(rb"(?:coding|documentencoding):\s*([-\w]+)", data[-4096:], re.I)
    encoding = "utf-8"
    if match:
        candidate = match.group(1).decode("ascii", "ignore").lower()
        if candidate in {"utf-8", "iso-8859-1", "latin-1", "us-ascii"}:
            encoding = candidate
    return data.decode(encoding, "replace")


def _parse_header(line: str) -> dict[str, str]:
    matches = list(HEADER_FIELD.finditer(line))
    values = {}
    for index, item in enumerate(matches):
        value = line[item.end():matches[index + 1].start() if index + 1 < len(matches) else len(line)]
        values[item.group(1).lower()] = value.rstrip(" ,\t\r")
    return values


def _target(value: str, current_manual: str) -> dict[str, str] | None:
    value = value.strip(" \t\n\r.,")
    if not value:
        return None
    if value.startswith("("):
        close = value.find(")")
        if close < 2:
            return None
        manual, node = value[1:close], value[close + 1:].strip() or "Top"
    else:
        manual, node = current_manual, value
    # Reject malicious or ambiguous path/name representations; never interpret
    # a target as a filesystem path.
    if not MANUAL_ID.fullmatch(manual) or "\0" in node or len(node) > 512:
        return None
    return {"manual": manual, "node": node}


def _parse_menu(line: str, manual: str) -> dict | None:
    # Standard: * Entry::   or * Label: (other)Node. Description
    # Index items: * term: Destination. (one colon, then optional space)
    match = re.match(r"^\s*\*\s+(.*?)::(?:\s|$)", line)
    if match:
        label = match.group(1).strip()
        destination = _target(label, manual)
        return {"label": label, "target": destination, "span": (match.start(1), match.end(1))} if destination else None
    match = re.match(r"^\s*\*\s+(.*?):\s+(\([^)]+\)[^.\n]*|[^.\n]+)\.", line)
    if match:
        label = match.group(1).strip()
        destination = _target(match.group(2), manual)
        return {"label": label, "target": destination, "span": (match.start(1), match.end(1))} if destination else None
    return None


def _extract_links(body: str, manual: str) -> tuple[list[dict], list[dict]]:
    """Return safe text ranges. Never embed raw Info content as HTML."""
    links, menu_items = [], []
    inside_menu = False
    offset = 0
    for line in body.splitlines(keepends=True):
        if line.lstrip().lower().startswith("* menu:"):
            inside_menu = True
        elif inside_menu and line.strip() and not line.startswith((" ", "\t", "*")):
            inside_menu = False
        parsed = _parse_menu(line, manual) if line.lstrip().startswith("*") and (inside_menu or "Index" in body[:80]) else None
        if parsed:
            item = {"label": parsed["label"], "target": parsed["target"]}
            menu_items.append(item)
            start, end = parsed["span"]
            links.append({"start": offset + start, "end": offset + end,
                          "target": parsed["target"], "kind": "menu"})
        for note in NOTE.finditer(line):
            label = note.group(1).strip()
            end = note.end()
            remainder = line[end:]
            if line[note.end()-1:note.end()] == ":":
                destination = label
            else:
                # *Note Label: (manual)Node.  or *Note Label: Node, ...
                destination = re.split(r"[.,](?=\s|$)", remainder, maxsplit=1)[0].strip()
            target = _target(destination, manual)
            if target:
                links.append({"start": offset + note.start(), "end": offset + (note.end() if destination == label else end + len(destination)),
                              "target": target, "kind": "xref"})
        offset += len(line)
        if len(links) >= MAX_LINKS:
            break
    links.sort(key=lambda entry: (entry["start"], -entry["end"]))
    nonoverlap = []
    last = 0
    for link in links:
        if link["start"] >= last and link["end"] > link["start"]:
            nonoverlap.append(link)
            last = link["end"]
    return nonoverlap, menu_items


@dataclass(frozen=True)
class Node:
    name: str
    next: str | None
    prev: str | None
    up: str | None
    body: str
    links: tuple[dict, ...]
    menu: tuple[dict, ...]

    def public(self, manual: str, position: int, total: int) -> dict:
        return {
            "manual": manual, "name": self.name, "next": _target(self.next, manual) if self.next else None,
            "prev": _target(self.prev, manual) if self.prev else None,
            "up": _target(self.up, manual) if self.up else None,
            "body": self.body, "links": list(self.links), "menu": list(self.menu),
            "position": position, "total": total,
        }


@dataclass(frozen=True)
class Manual:
    name: str
    title: str
    nodes: tuple[Node, ...]

    def find(self, name: str) -> tuple[Node, int]:
        if name in {"", "Top"} and not any(n.name == "Top" for n in self.nodes):
            name = self.nodes[0].name
        for index, node in enumerate(self.nodes):
            if node.name == name:
                return node, index
        for index, node in enumerate(self.nodes):
            if node.name.casefold() == name.casefold():
                return node, index
        raise InfoError(f"Node {name!r} is not in ({self.name}).")

    def toc(self) -> list[dict]:
        return [{"name": n.name, "up": n.up, "next": n.next,
                 "items": len(n.menu)} for n in self.nodes]


def _load_uncached(name: str, paths: tuple[str, ...]) -> Manual:
    nodes = []
    for file_path in paths:
        data = _decode(_read_bytes(Path(file_path)))
        # Real Info nodes start with form-feed or unit separator then a header.
        # Ignore Tag table, Indirect, and Local Variables chunks.
        for chunk in data.split("\x1f"):
            content = chunk.lstrip("\n\r\f")
            header, sep, body = content.partition("\n")
            if not sep or not re.search(r"(?:^|,\s*)Node:\s*", header, re.I):
                continue
            attrs = _parse_header(header)
            node_name = attrs.get("node", "").strip()
            if not node_name:
                continue
            if len(nodes) >= MAX_NODES:
                raise InfoError("Too many nodes in Info manual.")
            text = body.rstrip("\x00\r\n")
            links, menu = _extract_links(text, name)
            nodes.append(Node(node_name, attrs.get("next"), attrs.get("prev") or attrs.get("previous"),
                              attrs.get("up"), text, tuple(links), tuple(menu)))
    # Some split manuals also duplicate the Top node in their top-level file.
    unique = {}
    for node in nodes:
        unique.setdefault(node.name, node)
    if not unique:
        raise InfoError(f"({name}) contains no readable Info nodes.")
    ordered = tuple(unique.values())
    top = next((node for node in ordered if node.name == "Top"), ordered[0])
    title = next((line.strip() for line in top.body.splitlines()
                  if line.strip() and not line.strip().startswith("*")), name)
    return Manual(name, title[:180], ordered)


@functools.lru_cache(maxsize=12)
def _load_cached(name: str, signature: tuple[tuple[str, int, int], ...]) -> Manual:
    return _load_uncached(name, tuple(item[0] for item in signature))


def load(name: str, manuals: dict[str, tuple[Path, ...]]) -> Manual:
    if not MANUAL_ID.fullmatch(name) or name not in manuals:
        raise InfoError(f"GNU Info manual {name!r} is not installed in the configured search path.")
    paths = manuals[name]
    signature = tuple((str(path), path.stat().st_mtime_ns, path.stat().st_size) for path in paths)
    return _load_cached(name, signature)


def directories(manuals: dict[str, tuple[Path, ...]]) -> list[dict]:
    items = []
    for name in sorted(manuals, key=str.casefold):
        if name == "dir":
            continue
        items.append({"id": name, "title": name, "nodes": None})
    return items


def search(manuals: dict[str, tuple[Path, ...]], query: str, manual: str = "",
           scope: str = "manual", limit: int = 35) -> dict:
    query = query.strip()
    if not query or len(query) > MAX_QUERY or "\0" in query:
        raise InfoError("Search must contain 1–180 characters and no NUL.")
    if scope not in {"manual", "all", "index"}:
        raise InfoError("Unknown Info search scope.")
    if manual and manual not in manuals:
        raise InfoError("Unknown Info manual.")
    if scope != "all" and not manual:
        raise InfoError("Choose a manual before searching its nodes.")
    limit = min(MAX_RESULTS, max(1, limit))
    names = list(manuals) if scope == "all" else [manual]
    needle = query.casefold()
    results = []
    for name in names:
        try:
            current = load(name, manuals)
        except (InfoError, OSError):
            continue
        for node in current.nodes:
            if scope == "index" and not ("index" in node.name.casefold()):
                continue
            found = node.body.casefold().find(needle)
            in_name = needle in node.name.casefold()
            if found == -1 and not in_name:
                continue
            snippet = (node.body[max(0, found - 60):found + len(query) + 110]
                       if found >= 0 else node.body[:165]).replace("\n", " ").strip()
            results.append({"manual": name, "node": node.name, "snippet": snippet,
                            "offset": found, "title": current.title})
            if len(results) >= limit:
                return {"query": query, "scope": scope, "results": results, "truncated": True}
    return {"query": query, "scope": scope, "results": results, "truncated": False}


def audit_manual(name: str, manuals: dict[str, tuple[Path, ...]], *, limit: int = 80) -> dict:
    """Validate navigable node pointers, menu edges, and cross-references.

    References to manuals that are not installed are reported separately:
    an unavailable external manual is not evidence of a broken source link.
    """
    manual = load(name, manuals)
    local_names = {node.name.casefold() for node in manual.nodes}
    defects = []
    unavailable = set()
    checked = 0
    cache = {name: local_names}
    for node in manual.nodes:
        references = [(field, _target(value, name)) for field, value in
                      (("next", node.next), ("prev", node.prev), ("up", node.up)) if value]
        references.extend(("link", link.get("target")) for link in node.links)
        for kind, target in references:
            if target is None:
                continue
            checked += 1
            foreign = target["manual"]
            if foreign not in manuals:
                unavailable.add(foreign)
                continue
            if foreign not in cache:
                try:
                    cache[foreign] = {n.name.casefold() for n in load(foreign, manuals).nodes}
                except (InfoError, OSError):
                    unavailable.add(foreign)
                    continue
            if target["node"].casefold() not in cache[foreign]:
                if len(defects) < limit:
                    defects.append({"source": node.name, "kind": kind, "target": target,
                                    "error": "missing-node"})
    return {"manual": name, "nodes": len(manual.nodes), "checked": checked,
            "missing_nodes": defects, "unavailable_manuals": sorted(unavailable),
            "ok": not defects, "truncated": len(defects) >= limit}
