"""Enumerate the local Monad manual for the typed reader.

The editable, self-contained starter lives in documentation/manual/. A generated
mark/build/html/index.html takes precedence whenever the real Mark builder runs.
"""
from __future__ import annotations

from html.parser import HTMLParser
import json
from pathlib import Path


class PageTitle(HTMLParser):
    def __init__(self):
        super().__init__()
        self.level = 0
        self.result = []
        self.heading = False

    def handle_starttag(self, tag, attrs):
        if tag == 'h1' and not self.result:
            self.level += 1
            self.heading = True

    def handle_endtag(self, tag):
        if tag == 'h1':
            self.heading = False

    def handle_data(self, data):
        if self.heading:
            self.result.append(data)


def active_manual_root(compiled_root: Path, starter_root: Path) -> tuple[Path, str]:
    if (compiled_root / 'index.html').is_file():
        return compiled_root, 'mark'
    return starter_root, 'starter'


def manual_catalog(compiled_root: Path, starter_root: Path) -> dict:
    root, kind = active_manual_root(compiled_root, starter_root)
    # Use the hand-curated chapter order for the starter, then enumerate the
    # actual generated Mark output if the project supplies it.
    manifest = root / 'catalog.json'
    imported_pages = 0
    if manifest.is_file():
        source = json.loads(manifest.read_text(encoding='utf-8'))
        imported_pages = max(0, int(source.get('upstream', {}).get('imported_pages', 0)))
        entries = source.get('pages', [])
        pages = [entry for entry in entries if isinstance(entry, dict)
                 and isinstance(entry.get('path'), str)
                 and not Path(entry['path']).is_absolute()
                 and '..' not in Path(entry['path']).parts
                 and (root / entry['path']).is_file()
                 and (root / entry['path']).resolve().is_relative_to(root.resolve())]
    else:
        pages = []
        for file in sorted(root.rglob('*.html')):
            relative = file.relative_to(root)
            if any(part.startswith(('.', '_')) for part in relative.parts):
                continue
            parser = PageTitle()
            parser.feed(file.read_text(encoding='utf-8', errors='replace')[:200_000])
            title = ''.join(parser.result).strip() or relative.stem.replace('-', ' ').title()
            group = relative.parts[0] if len(relative.parts) > 1 else 'Introduction'
            pages.append({'path': relative.as_posix(), 'title': title, 'group': group})
        pages.sort(key=lambda item: (item['path'] != 'index.html', item['path']))
    return {'manual': 'mark', 'source': kind, 'pages': pages, 'count': len(pages),
            'local': True, 'editable': kind == 'starter', 'imported_pages': imported_pages}
