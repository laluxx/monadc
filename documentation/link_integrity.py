"""Deterministic offline link audit for the shipped documentation shell.

Tests links and same-file fragments directly in static HTML. Generated Mark
targets are reported as deferred rather than fabricated missing files when
their build output is not present.
"""
from __future__ import annotations

import json
import posixpath
import sys
from dataclasses import dataclass
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit

MAX_ISSUES = 250


@dataclass(frozen=True)
class Link:
    name: str
    uri: str
    line: int


class Inventory(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.ids: set[str] = set()
        self.duplicates: set[str] = set()
        self.links: list[Link] = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        for field in ("id", "name"):
            value = attrs.get(field)
            if value:
                if value in self.ids and field == "id":
                    self.duplicates.add(value)
                self.ids.add(value)
        link = attrs.get("href") if tag in {"a", "link"} else attrs.get("src") if tag in {"script", "img", "iframe"} else None
        if tag == "link" and attrs.get("rel") not in {"stylesheet", "icon", "preload", "modulepreload"}:
            return
        if link:
            self.links.append(Link(tag, link, self.getpos()[0]))


def _parse(path: Path) -> Inventory:
    scanner = Inventory()
    scanner.feed(path.read_text("utf-8", errors="replace"))
    scanner.close()
    return scanner


def audit(root: Path, *, limit: int = MAX_ISSUES) -> dict:
    """Report actionable broken static links and deferred generated links."""
    root = root.resolve()
    pages = sorted(path for path in root.glob("*.html") if path.is_file())
    inventories = {page.name: _parse(page) for page in pages}
    issues = []
    checked = 0
    deferred = 0

    def issue(page: str, line: int, kind: str, link: str, message: str):
        if len(issues) < limit:
            issues.append({"page": page, "line": line, "kind": kind,
                           "link": link[:400], "message": message})

    for page in pages:
        for duplicate in sorted(inventories[page.name].duplicates):
            issue(page.name, 0, "duplicate-anchor", f"#{duplicate}", "Duplicate HTML id")
        for link in inventories[page.name].links:
            uri = link.uri.strip()
            if not uri or uri.startswith(("//", "mailto:", "tel:", "data:", "blob:", "javascript:")):
                continue
            split = urlsplit(uri)
            if split.scheme or split.netloc or uri.startswith("/__api/"):
                continue
            checked += 1
            if split.path.startswith("/documentation/"):
                relative = split.path[len("/documentation/"):]
            elif split.path.startswith("/"):
                # Other absolute project routes may be dynamic server handlers.
                deferred += 1
                continue
            else:
                relative = posixpath.join(posixpath.dirname(page.name), split.path) if split.path else page.name
            relative = posixpath.normpath(unquote(relative))
            if relative.startswith("../") or relative == "..":
                # Source links outside the standalone docs root cannot be
                # resolved without the rest of the monorepo.
                deferred += 1
                continue
            if relative.startswith("reference/mark/"):
                if not (root / relative).is_file():
                    deferred += 1
                    continue
            target = root / relative
            # Directory links such as ./ are served as index.html by the
            # same SimpleHTTPRequestHandler used by the local site.
            if target.is_dir():
                target = target / "index.html"
            if not target.is_file():
                issue(page.name, link.line, "missing-file", uri, f"Missing local target: {relative}")
                continue
            if split.fragment and target.suffix.lower() in {".html", ".htm"}:
                fragment = unquote(split.fragment)
                # Mark manual fragment IDs live inside the document iframe;
                # those links cannot be checked against the shell's own IDs.
                if target.name == "reader.html" and split.query.startswith("manual="):
                    deferred += 1
                    continue
                if target.name in inventories:
                    destination = inventories[target.name]
                else:
                    destination = _parse(target)
                if fragment not in destination.ids:
                    issue(page.name, link.line, "missing-anchor", uri, f"Unknown fragment: #{fragment}")
    return {"pages": len(pages), "checked": checked, "deferred": deferred,
            "issues": issues, "ok": not issues, "truncated": len(issues) >= limit}


def main() -> int:
    output = audit(Path(__file__).resolve().parent)
    print(json.dumps(output, ensure_ascii=False, indent=2))
    return 0 if output["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
