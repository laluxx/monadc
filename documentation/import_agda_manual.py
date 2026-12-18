#!/usr/bin/env python3
"""Import an *already downloaded* Agda 2.9.0-rc3 HTML manual into Monad.

Uses only Python stdlib. The importer ports upstream HTML to the site's local
chapter paths while retaining verbatim code examples and copyright attribution.
Nothing is downloaded over the network. Existing files are never replaced
unless --replace is supplied. Backups are made before every replacement.

Examples:
  python3 documentation/import_agda_manual.py /path/to/agda-html/
  python3 documentation/import_agda_manual.py /path/to/agda-html.zip --replace
"""
from __future__ import annotations

import argparse
from html import escape
from html.parser import HTMLParser
from io import BytesIO
import json
from pathlib import Path, PurePosixPath
import re
from urllib.parse import urljoin, urlsplit, unquote
from zipfile import ZipFile

DOC_ROOT = Path(__file__).resolve().parent
MANUAL = DOC_ROOT / 'manual'
REFERENCE = 'https://agda.readthedocs.io/en/v2.9.0-rc3/'
LOCAL = '/documentation/reference/mark/'


class AgdaIndexLinks(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.href: str | None = None
        self.label: list[str] = []
        self.found: dict[str,str] = {}

    def handle_starttag(self,tag,attrs):
        if tag=='a':
            self.href=dict(attrs).get('href')
            self.label=[]

    def handle_data(self,data):
        if self.href is not None:self.label.append(data)

    def handle_endtag(self,tag):
        if tag!='a' or self.href is None:return
        label=re.sub(r'\s+',' ',''.join(self.label)).strip().casefold()
        path=urlsplit(urljoin(REFERENCE,self.href)).path
        prefix='/en/v2.9.0-rc3/'
        if path.startswith(prefix) and path.endswith('.html'):
            self.found.setdefault(label,path[len(prefix):])
        self.href=None



class Fragment(HTMLParser):
    """Keep the Sphinx page's main section, not the theme's chrome."""
    def __init__(self, allow_document=False):
        super().__init__(convert_charrefs=False)
        self.allow_document=allow_document
        self.depth = 0
        self.inside = False
        self.output: list[str] = []
        self.done = False

    def handle_starttag(self, tag, attrs):
        attr = dict(attrs)
        classes = (attr.get('class') or '').split()
        is_main = tag in ('main', 'article') or attr.get('role') == 'main' or (self.allow_document and 'document' in classes and tag == 'div')
        if not self.inside and not self.done and is_main:
            self.inside = True
            self.depth = 1
            self.output.append('<main class="document-main" role="main">')
        elif self.inside:
            if tag not in ('area','base','br','col','embed','hr','img','input','link','meta','param','source','track','wbr'):
                self.depth += 1
            self.output.append(self.get_starttag_text())

    def handle_startendtag(self, tag, attrs):
        if self.inside:self.output.append(self.get_starttag_text())

    def handle_endtag(self, tag):
        if self.inside:
            self.depth -= 1
            if not self.depth:
                self.output.append('</main>')
                self.inside=False
                self.done=True
            else:self.output.append(f'</{tag}>')

    def handle_data(self, data):
        if self.inside:self.output.append(escape(data,quote=False))

    def handle_entityref(self, name):
        if self.inside:self.output.append(f'&{name};')

    def handle_charref(self, name):
        if self.inside:self.output.append(f'&#{name};')

    def handle_comment(self, data):
        pass


class Rewrite(HTMLParser):
    """Rewrite local Sphinx links and visible prose, but never source examples."""
    VOID={'area','base','br','col','embed','hr','img','input','link','meta','param','source','track','wbr'}
    def __init__(self,source_page:str,upstream_to_local:dict[str,str], preserve_brand:bool=False):
        super().__init__(convert_charrefs=False)
        self.page=source_page
        self.upstream_to_local=upstream_to_local
        self.preserve_brand=preserve_brand
        self.out=[]
        self.verbatim_depth=0
        self.stack=[]
        self.blocked_depth=0

    def _url(self,value:str,kind:str)->str:
        if not value or value.startswith(('#','mailto:','data:')):return value
        absolute=urljoin(REFERENCE+self.page,value)
        parts=urlsplit(absolute)
        if parts.scheme not in ('http','https') or parts.netloc!='agda.readthedocs.io':return value
        root='/en/v2.9.0-rc3/'
        if not parts.path.startswith(root):return value
        path=unquote(parts.path[len(root):]).lstrip('/') or 'index.html'
        if kind=='href' and path.endswith('.html'):
            path=self.upstream_to_local.get(path,path)
            return LOCAL+path+(('?'+parts.query) if parts.query else '')+(('#'+parts.fragment) if parts.fragment else '')
        if kind=='src' and (path.startswith('_images/') or path.startswith('_static/')):
            return LOCAL+path
        return value

    def handle_starttag(self,tag,attrs):
        blocked = tag in ('script', 'style', 'iframe', 'object', 'embed', 'form', 'input', 'button', 'canvas')
        if self.blocked_depth or blocked:
            if tag not in self.VOID:
                self.stack.append(('blocked', blocked))
                self.blocked_depth += int(blocked)
            return
        cls=dict(attrs).get('class') or ''
        verbatim=tag in ('pre','code','kbd','samp') or 'highlight' in cls
        self.stack.append(('safe', verbatim))
        if verbatim:self.verbatim_depth+=1
        fields=[]
        for name,value in attrs:
            if name.lower().startswith('on') or name in ('srcdoc',):continue
            if name in ('href','src') and value:value=self._url(value,name)
            if value is None:fields.append(name)
            else:fields.append(f'{name}="{escape(value,quote=True)}"')
        self.out.append('<'+tag+(' '+' '.join(fields) if fields else '')+'>')
        if tag in self.VOID and self.stack:
            kind, is_verbatim = self.stack.pop()
            if kind == 'safe' and is_verbatim:self.verbatim_depth-=1

    def handle_startendtag(self,tag,attrs):
        self.handle_starttag(tag,attrs)
        if tag not in self.VOID:self.handle_endtag(tag)

    def handle_endtag(self,tag):
        if not self.stack:return
        kind, flag = self.stack.pop()
        if kind == 'blocked':
            if flag:self.blocked_depth=max(0,self.blocked_depth-1)
            return
        if flag:self.verbatim_depth=max(0,self.verbatim_depth-1)
        self.out.append(f'</{tag}>')

    def handle_data(self,data):
        if self.blocked_depth:return
        # Changing technical source snippets would silently invalidate the manual.
        # The author must rewrite those examples against the Monad compiler.
        if not self.verbatim_depth and not self.preserve_brand:
            data=re.sub(r'\bAgda\b','Monad',data)
            data=re.sub(r'\bagda\b','monad',data)
        self.out.append(escape(data,quote=False))

    def handle_entityref(self,name):
        if not self.blocked_depth:self.out.append(f'&{name};')
    def handle_charref(self,name):
        if not self.blocked_depth:self.out.append(f'&#{name};')


class Archive:
    def __init__(self,path:Path):
        self.path=path
        self.zip=ZipFile(path) if path.is_file() else None
        if not self.zip and not path.is_dir():raise ValueError(f'No directory or ZIP archive: {path}')
        names=self.zip.namelist() if self.zip else [x.relative_to(path).as_posix() for x in path.rglob('*') if x.is_file()]
        roots=[x for x in names if x.endswith('index.html')]
        if not roots:raise ValueError('No index.html in the supplied Sphinx HTML export')
        self.prefix=min(roots,key=lambda x:(x.count('/'),len(x)))[:-len('index.html')]

    def names(self) -> list[str]:
        if self.zip:
            names = self.zip.namelist()
        else:
            names = [entry.relative_to(self.path).as_posix()
                     for entry in self.path.rglob('*') if entry.is_file()]
        result = []
        for name in names:
            if not name.startswith(self.prefix):
                continue
            relative = name[len(self.prefix):]
            if relative and not relative.startswith('/') and '..' not in PurePosixPath(relative).parts:
                result.append(relative)
        return result

    def read(self,relative:str)->bytes|None:
        if '..' in PurePosixPath(relative).parts or relative.startswith('/'):return None
        name=self.prefix+relative
        try:
            return self.zip.read(name) if self.zip else (self.path/name).read_bytes()
        except (KeyError,OSError):return None


def main() -> int:
    parser=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('source',type=Path,help='Downloaded Agda v2.9.0-rc3 HTML folder or HTML ZIP')
    parser.add_argument('--replace',action='store_true',help='Replace local scaffold files, backing up originals in manual/_before_agda_import')
    parser.add_argument('--dry-run',action='store_true',help='Show what would be imported without writing')
    parser.add_argument('--require-complete',action='store_true',
                        help='Refuse partial upstream imports: require every Agda-aligned chapter before changing files')
    args=parser.parse_args()
    src=Archive(args.source)
    catalog=json.loads((MANUAL/'catalog.json').read_text())
    pages = list(catalog['pages'])
    imported = skipped = missing = 0
    imported_paths: set[str] = set()
    index = AgdaIndexLinks()
    index_data = src.read('index.html')
    if not index_data:
        parser.error('The supplied archive has no upstream index.html')
    index.feed(index_data.decode('utf-8', errors='replace'))
    mapped: dict[str, str] = {'index.html': 'index.html'}
    reverse: dict[str, str] = {'index.html': 'index.html'}
    for entry in pages:
        label = entry['title'].replace('Monad', 'Agda').casefold()
        original = index.found.get(label)
        if original:
            mapped[original] = entry['path']
            reverse[entry['path']] = original
    fallbacks = {'getting-started/what-is-monad.html': 'getting-started/what-is-agda.html',
                 'language/safe-monad.html': 'language/safe-agda.html',
                 'team.html': 'team.html', 'genindex.html': 'genindex.html',
                 'search.html': 'search.html'}
    for entry in pages:
        local = entry['path']
        upstream = reverse.setdefault(local, fallbacks.get(local, local))
        mapped.setdefault(upstream, local)

    # The index's toctree is not necessarily exhaustive: Sphinx links to
    # auxiliary chapters in other pages. Preserve *every* HTML page in the
    # pinned export, not only the 81 initially curated manifest entries.
    extras = []
    old_paths = {entry['path'] for entry in pages}
    for upstream in sorted(src.names()):
        if (not upstream.endswith('.html') or upstream.startswith(('_static/', '_images/', '_sources/'))
                or upstream in mapped):
            continue
        if upstream in old_paths:
            local = upstream
        else:
            local = upstream
        if local.startswith('/') or '..' in PurePosixPath(local).parts:
            continue
        mapped[upstream] = local
        if local not in old_paths and src.read(upstream):
            title = PurePosixPath(local).stem.replace('-', ' ').title()
            group = 'Additional Reference'
            if '/' in local:
                folder = local.split('/', 1)[0]
                group = {'language': 'Language Reference', 'getting-started': 'Getting Started',
                         'tools': 'Tools', 'contribute': 'Contribute'}.get(folder, group)
            extras.append({'path': local, 'title': title, 'group': group})
            old_paths.add(local)
    # The catalog stays in official toctree order; auxiliary references follow.
    full_pages = pages + extras

    def transform(upstream: str, entry: dict) -> str | None:
        original = src.read(upstream)
        if original is None:return None
        body = Fragment()
        body.feed(original.decode('utf-8', errors='replace'))
        if not body.output:
            body = Fragment(allow_document=True)
            body.feed(original.decode('utf-8', errors='replace'))
        if not body.output:return None
        rewritten = Rewrite(upstream, mapped, preserve_brand=upstream in ('team.html','license.html'))
        rewritten.feed(''.join(body.output))
        content = ''.join(rewritten.out)
        provenance = (
            '<aside class="manual-original-credit" role="note">'
            'Adapted from <a href="'+REFERENCE+upstream+'">Agda 2.9.0-rc3</a>. '
            'upstream authors retain copyright. The Agda-derived rules and examples '
            'have not been independently verified against Monad. '
            '<a href="/documentation/reader.html?manual=mark%2Fteam.html">License and authors</a>.'
            '</aside>'
        )
        content = content.replace('</main>', provenance+'</main>', 1)
        title = entry['title']
        return ('<!doctype html><html lang="en"><head><meta charset="utf-8">'
                '<meta name="viewport" content="width=device-width,initial-scale=1">'
                f'<title>{escape(title)} — Monad</title></head><body>'
                '<div class="document">'+content+'</div></body></html>')

    if args.require_complete:
        # Validate *before* any file is overwritten. The two-sided parity
        # guarantee includes ALL official pages, not just the first 65 pages
        # collected by an incomplete/failed upstream crawler.
        unavailable = []
        for entry in pages:
            if entry['group'] == 'Monad Extensions':
                continue
            relative = entry['path']
            upstream = reverse.get(relative) or next((key for key, value in mapped.items() if value == relative), relative)
            if transform(upstream, entry) is None:
                unavailable.append(f'{relative} (source: {upstream})')
        if unavailable:
            for entry in unavailable:
                print('Missing upstream chapter:', entry)
            parser.error(f'Incomplete pinned Agda archive: {len(unavailable)} chapters unavailable; no files changed.')

    for entry in full_pages:
        rel = entry['path']
        upstream = reverse.get(rel) or next((key for key, value in mapped.items() if value == rel), rel)
        destination = MANUAL / rel
        if destination.exists() and not args.replace:
            skipped += 1
            continue
        page = transform(upstream, entry)
        if page is None:
            print(f'WARN: no readable upstream page in {upstream}')
            if entry['group'] != 'Monad Extensions':missing += 1
            continue
        if not args.dry_run:
            destination.parent.mkdir(parents=True, exist_ok=True)
            if destination.exists():
                backup = MANUAL/'_before_agda_import'/rel
                backup.parent.mkdir(parents=True, exist_ok=True)
                if not backup.exists():backup.write_bytes(destination.read_bytes())
            destination.write_text(page, encoding='utf-8')
        imported += 1
        imported_paths.add(rel)

    if imported and not args.dry_run:
        # Do not rewrite the manifest unnecessarily; only append available
        # auxiliary pages after their original chapters.
        # Per-page provenance lets the reader distinguish unimported scaffolds,
        # Monad-native extensions, and Agda-derived drafts without guessing.
        catalog['pages'] = [
            {**entry, 'origin': ('agda-draft' if entry['path'] in imported_paths else
                                entry.get('origin') or ('monad-native' if entry['group'] == 'Monad Extensions' else 'local-draft'))}
            for entry in [*pages, *extras]
        ]
        catalog.setdefault('upstream', {})['content'] = ('Adapted Agda HTML draft. Technical claims and code '
                                                            'examples are not yet verified for Monad.')
        catalog['upstream']['imported_pages'] = imported
        catalog['upstream']['imported_extra_pages'] = len(extras)
        catalog['upstream']['version'] = 'v2.9.0-rc3'
        catalog['upstream']['reference'] = REFERENCE
        catalog['upstream']['canonical_import_completed'] = args.require_complete
        manifest = MANUAL / 'catalog.json'
        backup = MANUAL / '_before_agda_import' / 'catalog.json'
        backup.parent.mkdir(parents=True, exist_ok=True)
        if not backup.exists():backup.write_bytes(manifest.read_bytes())
        manifest.write_text(json.dumps(catalog, indent=2, ensure_ascii=False)+'\n', encoding='utf-8')

    assets = 0
    for relative in src.names():
        if not relative.startswith(('_images/', '_static/')):continue
        if not relative.lower().endswith(('.svg', '.png', '.jpg', '.jpeg', '.gif', '.webp')):continue
        data = src.read(relative)
        if data is None or len(data) > 8*1024*1024:continue
        dest = MANUAL / relative
        if dest.exists() or args.dry_run:continue
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)
        assets += 1

    print(f'Imported {imported} pages; skipped {skipped} existing; upstream pages absent {missing}; assets {assets}; extra upstream chapters {len(extras)}.')
    print('Agda-derived claims are provisional until checked against Monad. Preserve original copyright and permission notice.')
    return 0

if __name__=='__main__':raise SystemExit(main())
