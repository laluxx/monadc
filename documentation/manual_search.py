"""Offline full-text search for locally served HTML manuals."""

from __future__ import annotations

from html.parser import HTMLParser
from pathlib import Path, PurePosixPath
import re
import threading
import json


MAX_QUERY_LENGTH = 180
MAX_RESULTS = 18
_TOKEN_RE = re.compile(r"[^\W_]+", re.UNICODE)
_SPACE_RE = re.compile(r"\s+")
_HEADING_LEVELS = {"h1": 1, "h2": 2, "h3": 3, "h4": 4, "h5": 5, "h6": 6}
_IGNORED_TAGS = {"script", "style", "noscript", "nav"}
_VOID_TAGS = {
    "area",
    "base",
    "br",
    "col",
    "embed",
    "hr",
    "img",
    "input",
    "link",
    "meta",
    "param",
    "source",
    "track",
    "wbr",
}
_BLOCK_TAGS = {
    "blockquote",
    "dd",
    "div",
    "dt",
    "li",
    "p",
    "pre",
    "section",
    "td",
    "th",
    "tr",
}
_CACHE_LOCK = threading.Lock()
_INDEX_CACHE: dict[Path, tuple[tuple[tuple[str, int, int], ...], list[dict]]] = {}


def _clean_text(parts: list[str]) -> str:
    return _SPACE_RE.sub(" ", "".join(parts)).strip()


class _ManualPageParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._tag_stack: list[tuple[str, bool, bool]] = []
        self._document_depth = 0
        self._ignored_depth = 0
        self._title_depth = 0
        self._title_parts: list[str] = []
        self._section_anchor = ""
        self._section_level = 0
        self._section_parts: list[str] = []
        self._section_title = ""
        self._heading_tag = ""
        self._heading_parts: list[str] = []
        self._pending_anchor = ""
        self.sections: list[dict[str, str | int]] = []

    def _start_section(self, anchor: str = "", level: int = 0) -> None:
        self._section_anchor = anchor
        self._section_level = level
        self._section_parts = []
        self._section_title = ""
        self._heading_tag = ""
        self._heading_parts = []

    def _flush_section(self) -> None:
        text = _clean_text(self._section_parts)
        if text:
            self.sections.append(
                {
                    "anchor": self._section_anchor,
                    "level": self._section_level,
                    "heading": self._section_title,
                    "text": text,
                }
            )
        self._start_section()

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = dict(attrs)
        is_document = tag == "div" and "document" in (attributes.get("class") or "").split()
        # Sphinx's decorative anchor glyph (the header permalink) is not
        # part of the heading. Index the actual title, not its icon font code.
        class_names = set((attributes.get("class") or "").split())
        is_ignored = tag in _IGNORED_TAGS or bool(
            class_names.intersection({"headerlink", "permalink"})
        ) or attributes.get("aria-hidden") == "true"
        if tag == "title":
            self._title_depth += 1
        if is_document:
            self._document_depth += 1
        if is_ignored:
            self._ignored_depth += 1
        if tag not in _VOID_TAGS:
            self._tag_stack.append((tag, is_document, is_ignored))

        if self._ignored_depth:
            return

        element_id = attributes.get("id") or ""
        if self._document_depth:
            if tag == "section" and element_id:
                self._flush_section()
                self._start_section(element_id)
            elif tag in _HEADING_LEVELS:
                if _clean_text(self._section_parts):
                    self._flush_section()
                if element_id:
                    self._section_anchor = element_id
                elif self._pending_anchor and not self._section_anchor:
                    self._section_anchor = self._pending_anchor
                self._section_level = _HEADING_LEVELS[tag]
                self._heading_tag = tag
                self._heading_parts = []
                self._pending_anchor = ""
            elif element_id:
                self._pending_anchor = element_id

            if tag in _BLOCK_TAGS:
                self._section_parts.append(" ")
                if self._heading_tag:
                    self._heading_parts.append(" ")
        elif tag == "title":
            self._title_parts.append(" ")

    def handle_endtag(self, tag: str) -> None:
        if self._ignored_depth == 0 and self._document_depth:
            if self._heading_tag == tag:
                self._section_title = _clean_text(self._heading_parts)
                self._heading_tag = ""
                self._heading_parts = []
            if tag == "section":
                self._flush_section()

        if tag == "title" and self._title_depth:
            self._title_depth -= 1

        for index in range(len(self._tag_stack) - 1, -1, -1):
            stacked_tag, _, _ = self._tag_stack[index]
            if stacked_tag != tag:
                continue
            removed = self._tag_stack[index:]
            del self._tag_stack[index:]
            for _, removed_document, removed_ignored in reversed(removed):
                if removed_document:
                    self._document_depth = max(0, self._document_depth - 1)
                if removed_ignored:
                    self._ignored_depth = max(0, self._ignored_depth - 1)
            if self._document_depth == 0 and any(item[1] for item in removed):
                self._flush_section()
            break

    def handle_data(self, data: str) -> None:
        if self._title_depth and not self._ignored_depth:
            self._title_parts.append(data)
        if self._document_depth and not self._ignored_depth:
            self._section_parts.append(data)
            if self._heading_tag:
                self._heading_parts.append(data)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag not in _VOID_TAGS:
            self.handle_starttag(tag, attrs)
            self.handle_endtag(tag)

    @property
    def title(self) -> str:
        return _clean_text(self._title_parts)

    def finish(self) -> None:
        self._flush_section()


def _file_fingerprint(root: Path) -> tuple[list[Path], tuple[tuple[str, int, int], ...]]:
    manifest = root / 'catalog.json'
    if manifest.is_file():
        try:
            entries = json.loads(manifest.read_text(encoding='utf-8'))['pages']
            files = []
            for entry in entries:
                relative = Path(str(entry.get('path', '')))
                if relative.suffix != '.html' or relative.is_absolute() or '..' in relative.parts:
                    continue
                page = (root / relative).resolve()
                if page.is_file() and page.is_relative_to(root.resolve()):
                    files.append(page)
        except (ValueError, KeyError, TypeError, OSError):
            files = sorted(root.rglob('*.html'))
    else:
        files = sorted(root.rglob('*.html'))
    fingerprint = []
    if manifest.is_file():
        stat = manifest.stat()
        fingerprint.append(('@catalog', stat.st_mtime_ns, stat.st_size))
    for path in files:
        try:
            file_stat = path.stat()
            fingerprint.append(
                (
                    path.relative_to(root).as_posix(),
                    file_stat.st_mtime_ns,
                    file_stat.st_size,
                )
            )
        except OSError:
            continue
    return files, tuple(fingerprint)


def _build_index(root: Path, files: list[Path]) -> list[dict]:
    pages = []
    for path in files:
        try:
            parser = _ManualPageParser()
            parser.feed(path.read_text(encoding="utf-8", errors="replace"))
            parser.close()
            parser.finish()
        except OSError:
            continue

        first_heading = next(
            (str(section["heading"]) for section in parser.sections if section["level"] == 1 and section["heading"]),
            "",
        )
        title = first_heading or parser.title
        title = title.strip() or path.stem.replace("-", " ").title()
        relative_path = path.relative_to(root).as_posix()
        for section in parser.sections:
            text = str(section["text"])
            if not text:
                continue
            heading = str(section["heading"]) or title
            pages.append(
                {
                    "path": relative_path,
                    "title": title,
                    "anchor": str(section["anchor"]),
                    "heading": heading,
                    "text": text,
                    "folded": text.casefold(),
                }
            )
    return pages


def _manual_index(root: Path) -> tuple[list[dict], int]:
    resolved_root = root.resolve()
    files, fingerprint = _file_fingerprint(resolved_root)
    with _CACHE_LOCK:
        cached = _INDEX_CACHE.get(resolved_root)
        if cached and cached[0] == fingerprint:
            return cached[1], len(files)
        index = _build_index(resolved_root, files)
        _INDEX_CACHE[resolved_root] = (fingerprint, index)
        return index, len(files)


def _snippet(text: str, folded: str, terms: list[str], phrase: str) -> str:
    position = folded.find(phrase) if phrase else -1
    if position < 0:
        positions = [folded.find(term) for term in terms]
        position = min((value for value in positions if value >= 0), default=0)
    start = max(0, position - 72)
    end = min(len(text), start + 220)
    if end < len(text):
        last_space = text.rfind(" ", start, end)
        if last_space > start:
            end = last_space
    snippet = text[start:end].strip()
    return f"{'…' if start else ''}{snippet}{'…' if end < len(text) else ''}"


def _normalize_scope(root: Path, scope: str | None) -> str:
    if scope is None or not scope.strip():
        return ""
    scope = scope.strip()
    relative = PurePosixPath(scope)
    if (
        len(scope) > 300
        or "\0" in scope
        or "\\" in scope
        or relative.is_absolute()
        or ".." in relative.parts
        or relative.suffix.lower() != ".html"
    ):
        raise ValueError("Search scope must be a mirrored HTML page path.")
    manual_root = Path(root).resolve()
    try:
        scoped_file = (manual_root / Path(*relative.parts)).resolve(strict=True)
        scoped_file.relative_to(manual_root)
    except (OSError, ValueError):
        raise ValueError("Search scope must be a mirrored HTML page path.") from None
    if not scoped_file.is_file():
        raise ValueError("Search scope must be a mirrored HTML page path.")
    return relative.as_posix()


def search_manual(
    root: Path,
    query: str,
    limit: int = MAX_RESULTS,
    scope: str | None = None,
) -> dict:
    """Search all locally mirrored HTML sections and return local deep links."""
    if not isinstance(query, str):
        raise ValueError("Search query must be text.")
    query = query.strip()
    if len(query) > MAX_QUERY_LENGTH:
        raise ValueError(f"Search query must be at most {MAX_QUERY_LENGTH} characters.")
    normalized_scope = _normalize_scope(Path(root), scope)
    terms = [term.casefold() for term in _TOKEN_RE.findall(query)]
    if not terms:
        return {"pages": 0, "matched_pages": 0, "scope": normalized_scope, "results": []}

    limit = max(1, min(int(limit), MAX_RESULTS))
    index, page_count = _manual_index(Path(root))
    phrase = " ".join(terms)
    matches = []
    for section in index:
        if normalized_scope and section["path"] != normalized_scope:
            continue
        folded = section["folded"]
        if not all(term in folded for term in terms):
            continue
        heading = section["heading"].casefold()
        title = section["title"].casefold()
        score = sum(min(folded.count(term), 4) * 2 for term in terms)
        score += sum(8 for term in terms if term in heading)
        score += sum(6 for term in terms if term in title)
        if phrase and phrase in folded:
            score += 10
        matches.append(
            (
                score,
                {
                    "path": section["path"],
                    "title": section["title"],
                    "section": section["heading"],
                    "anchor": section["anchor"],
                    "snippet": _snippet(section["text"], folded, terms, phrase),
                },
            )
        )
    matches.sort(
        key=lambda result: (
            -result[0],
            result[1]["path"],
            result[1]["section"].casefold(),
        )
    )
    results = [item for _, item in matches[:limit]]
    return {
        "pages": page_count,
        "matched_pages": len({item["path"] for item in results}),
        "scope": normalized_scope,
        "results": results,
    }
