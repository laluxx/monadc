"""Cycle 36: one reader, two independent local documentation collections.

The full editable Monad/Agda reference is the primary library. A generated
Mark build is an *additional* collection under ``generated/``; it must never
mask the canonical reference's index.html or reduce its chapter count.

The namespace exists only in reader URLs. There is no copy or symlink of
compiler-generated pages inside the tracked documentation directory.
"""
from __future__ import annotations

from html.parser import HTMLParser
import json
from pathlib import Path, PurePosixPath

GENERATED_PREFIX = 'generated/'
MAX_PAGE_SIZE = 8 * 1024 * 1024


class _Heading(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.inside = False
        self.value: list[str] = []

    def handle_starttag(self, tag, attrs):
        if tag == 'h1' and not self.value:
            self.inside = True

    def handle_endtag(self, tag):
        if tag == 'h1':
            self.inside = False

    def handle_data(self, data):
        if self.inside:
            self.value.append(data)


def _safe_path(root: Path, relative: str, *, html_only=False) -> Path | None:
    if not relative or '\\' in relative or '\x00' in relative or '%' in relative:
        return None
    path = PurePosixPath(relative)
    if (path.is_absolute() or any(part in ('', '.', '..') or part.startswith('.') for part in path.parts)
            or (html_only and path.suffix.lower() != '.html')):
        return None
    try:
        resolved_root = root.resolve()
        resolved = (root / Path(*path.parts)).resolve()
        resolved.relative_to(resolved_root)
    except (OSError, ValueError):
        return None
    return resolved


def reader_document_path(compiled_root: Path, local_root: Path, relative: str) -> Path | None:
    """Resolve an ordinary chapter or its generated/* counterpart, never escaping roots."""
    if relative.startswith(GENERATED_PREFIX):
        root = compiled_root
        relative = relative[len(GENERATED_PREFIX):]
    else:
        root = local_root
    result = _safe_path(root, relative)
    return result if result is not None and result.is_file() else None


def _local_entries(root: Path) -> tuple[list[dict], dict]:
    manifest = root / 'catalog.json'
    if not manifest.is_file():
        return [], {}
    data = json.loads(manifest.read_text(encoding='utf-8'))
    entries = []
    for item in data.get('pages', []):
        if not isinstance(item, dict) or not isinstance(item.get('path'), str):
            continue
        path = _safe_path(root, item['path'], html_only=True)
        if path and path.is_file():
            # Origin is individual to each chapter; a global import count must
            # never make unimported scaffolds look like real Agda prose.
            origin = item.get('origin')
            if origin not in ('agda-draft', 'monad-native', 'local-draft'):
                origin = 'monad-native' if item.get('group') == 'Monad Extensions' else 'local-draft'
                if int(data.get('upstream', {}).get('imported_pages', 0)) > 0 and origin == 'local-draft':
                    # Backward compatibility with imports made before Cycle 37.
                    # Inspect the actual chapter, not the catalog-wide counter.
                    body = path.read_text(encoding='utf-8', errors='replace')
                    if 'class="manual-original-credit"' in body and 'Agda 2.9.0-rc3' in body:
                        origin = 'agda-draft'
            if origin == 'agda-draft':
                # A stale manifest must not make a replaced scaffold appear imported.
                html = path.read_text(encoding='utf-8', errors='replace')
                if 'class="manual-original-credit"' not in html or 'Agda 2.9.0-rc3' not in html:
                    origin = 'local-draft'
            entries.append({**item, 'origin': origin})
    return entries, data.get('upstream', {})


def _generated_entries(root: Path) -> list[dict]:
    if not (root / 'index.html').is_file():
        return []
    catalog = root / 'catalog.json'
    if catalog.is_file():
        try:
            entries = json.loads(catalog.read_text(encoding='utf-8')).get('pages', [])
        except (ValueError, OSError):
            entries = []
        result = []
        for item in entries:
            if isinstance(item, dict) and isinstance(item.get('path'), str):
                target = _safe_path(root, item['path'], html_only=True)
                if target and target.is_file():
                    result.append({'path': GENERATED_PREFIX + item['path'],
                                   'title': item.get('title') or target.stem,
                                   'group': 'Compiler-Generated', 'origin': 'generated'})
        if result:
            return result
    result = []
    for filename in sorted(root.rglob('*.html')):
        relative = filename.relative_to(root).as_posix()
        if _safe_path(root, relative, html_only=True) != filename.resolve():
            continue
        # Sphinx-generated builds can be large; do not make request threads
        # decode giant HTML documents merely to build a navigation list.
        parser = _Heading()
        with filename.open(encoding='utf-8', errors='replace') as source:
            parser.feed(source.read(100_000))
        result.append({'path': GENERATED_PREFIX + relative,
                       'title': ' '.join(parser.value).strip() or filename.stem.replace('-', ' ').title(),
                       'group': 'Compiler-Generated', 'origin': 'generated'})
    result.sort(key=lambda p: (p['path'] != 'generated/index.html', p['path']))
    return result


def reader_catalog(compiled_root: Path, local_root: Path) -> dict:
    local, upstream = _local_entries(local_root)
    generated = _generated_entries(compiled_root)
    imported = sum(item['origin'] == 'agda-draft' for item in local)
    canonical = [item for item in local if item['group'] != 'Monad Extensions']
    return {
        'manual': 'mark',
        'source': 'combined' if generated else 'starter',
        'pages': local + generated,
        'count': len(local) + len(generated),
        'reference_pages': len(local),
        'generated_pages': len(generated),
        'editable': True,
        'imported_pages': imported,
        'content_parity': bool(upstream.get('canonical_import_completed') and len(canonical) >= 76
                               and all(item['origin'] == 'agda-draft' for item in canonical)),
        'draft_pages': sum(item['origin'] == 'local-draft' for item in local),
        'local': True,
        'upstream_version': upstream.get('version', 'v2.9.0-rc3'),
    }


def reader_search(compiled_root: Path, local_root: Path, query: str, scope: str = '') -> dict:
    """Search both collections; never show mirrored generated pages as local edits."""
    try:
        from .manual_search import search_manual
    except ImportError:
        from manual_search import search_manual
    if scope.startswith(GENERATED_PREFIX):
        result = search_manual(compiled_root, query, scope=scope[len(GENERATED_PREFIX):])
        result['results'] = [{**hit, 'path': GENERATED_PREFIX + hit['path']}
                             for hit in result['results']]
        result['scope'] = scope
        return result
    if scope:
        return search_manual(local_root, query, scope=scope)
    local = search_manual(local_root, query)
    if not (compiled_root / 'index.html').is_file():
        return local
    generated = search_manual(compiled_root, query)
    hits = local['results'][:12] + [
        {**hit, 'path': GENERATED_PREFIX + hit['path']}
        for hit in generated['results'][:6]
    ]
    return {'pages': local['pages'] + generated['pages'],
            'matched_pages': len({hit['path'] for hit in hits}),
            'scope': '', 'results': hits[:18]}
