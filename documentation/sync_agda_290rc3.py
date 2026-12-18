#!/usr/bin/env python3
"""Acquire the *complete* Agda 2.9.0-rc3 HTML reference for local Monad editing.

Requires a network connection only when downloading. The exact version is pinned.

    python3 documentation/sync_agda_290rc3.py --replace
    python3 documentation/sync_agda_290rc3.py --archive ~/Downloads/agda.zip --replace
    python3 documentation/sync_agda_290rc3.py --archive /path/to/agda-html --dry-run

First attempts the official Read the Docs HTML ZIP. If HTML ZIP exports are not
available for this historical version, crawls that version's same-origin HTML
pages and linked image assets into a reproducible local ZIP. No CDN or arbitrary
remote host is crawled. It never silently changes user-authored chapters; pass
--replace to import into an existing manual, which makes backups first.
"""
from __future__ import annotations

import argparse
from collections import deque
from concurrent.futures import ThreadPoolExecutor, as_completed
from html.parser import HTMLParser
from io import BytesIO
from pathlib import Path
import json
import re
import subprocess
import sys
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin, urlsplit, unquote
from urllib.request import Request, urlopen
from zipfile import ZipFile, ZIP_DEFLATED, BadZipFile

RELEASE = '2.9.0-rc3'
ROOT = f'https://agda.readthedocs.io/en/v{RELEASE}/'
DOWNLOADS = (
    f'https://agda.readthedocs.io/_/downloads/en/v{RELEASE}/htmlzip/',
    f'https://app.readthedocs.org/projects/agda/downloads/htmlzip/v{RELEASE}/',
)
DOCS = Path(__file__).resolve().parent
USER_AGENT = 'Monad-Manual-Migration/32 (+https://github.com/agda/agda; offline-cache)'
MAX_BYTES_PER_FILE = 8 * 1024 * 1024
MAX_ZIP_BYTES = 160 * 1024 * 1024
MAX_PAGES = 500
MAX_ASSETS = 400
ALLOWED_ASSETS = {'.svg', '.png', '.webp', '.jpg', '.jpeg', '.gif'}


def download(url: str, *, limit: int = MAX_BYTES_PER_FILE, attempts: int = 3) -> bytes:
    """Download a bounded resource; failed requests never create empty files."""
    failure: Exception | None = None
    for attempt in range(attempts):
        try:
            request = Request(url, headers={'User-Agent': USER_AGENT,
                                             'Accept': 'text/html,application/zip,image/*;q=0.9,*/*;q=0.3'})
            with urlopen(request, timeout=24) as response:
                # Only the pinned host may redirect content back into the manual.
                actual = urlsplit(response.geturl())
                if actual.scheme != 'https' or actual.hostname not in {
                    'agda.readthedocs.io', 'app.readthedocs.org', 'media.readthedocs.org'
                }:
                    raise ValueError(f'Unexpected download redirect: {actual.hostname}')
                data = response.read(limit + 1)
                if len(data) > limit:
                    raise ValueError(f'Large upstream response rejected ({limit} bytes): {url}')
                return data
        except (HTTPError, URLError, TimeoutError, OSError) as exc:
            failure = exc
            if isinstance(exc, HTTPError) and exc.code in {400, 403, 404, 410}:
                break
            if attempt + 1 < attempts:
                time.sleep(0.3 * (attempt + 1))
    raise RuntimeError(f'Could not download {url}: {failure}')


def local_path(url: str, *, asset: bool = False) -> str | None:
    parsed = urlsplit(url)
    base = urlsplit(ROOT)
    if parsed.scheme != 'https' or parsed.netloc != base.netloc or not parsed.path.startswith(base.path):
        return None
    relative = unquote(parsed.path[len(base.path):])
    if not relative or relative.endswith('/'):
        relative += 'index.html'
    if (not relative or '\\' in relative or '\0' in relative
            or any(part in {'.', '..', ''} for part in relative.split('/'))):
        return None
    if asset:
        if (not relative.startswith(('_images/', '_static/'))
                or Path(relative).suffix.lower() not in ALLOWED_ASSETS):
            return None
    elif (not relative.endswith('.html')
          or relative.startswith(('_static/', '_images/', '_sources/'))):
        return None
    return relative


class Links(HTMLParser):
    """Collect version-scoped Sphinx documentation links and embedded artwork."""
    def __init__(self, base: str):
        super().__init__(convert_charrefs=True)
        self.base = base
        self.pages: set[str] = set()
        self.assets: set[str] = set()

    def handle_starttag(self, tag, attributes):
        data = dict(attributes)
        if tag == 'a' and data.get('href'):
            absolute = urljoin(self.base, data['href'])
            path = local_path(absolute)
            if path:
                self.pages.add(path)
        if tag in ('img', 'source', 'object'):
            for name in ('src', 'data-src', 'data'):
                if data.get(name):
                    absolute = urljoin(self.base, data[name])
                    path = local_path(absolute, asset=True)
                    if path:
                        self.assets.add(path)
            if data.get('srcset'):
                for chunk in data['srcset'].split(','):
                    name = chunk.strip().split(' ')[0]
                    path = local_path(urljoin(self.base, name), asset=True)
                    if path:
                        self.assets.add(path)


def crawl_release(*, max_pages: int = MAX_PAGES, verbose: bool = True,
                  retrieve=download) -> tuple[dict[str, bytes], dict[str, bytes]]:
    """Bounded same-origin crawl; 81 toctree pages and linked supporting pages."""
    files: dict[str, bytes] = {}
    assets: set[str] = set()
    todo = deque(['index.html'])
    seen: set[str] = set()
    while todo:
        relative = todo.popleft()
        if relative in seen:
            continue
        if len(seen) >= max_pages:
            raise RuntimeError('Manual crawl reached the configured page limit; not silently partial.')
        seen.add(relative)
        try:
            payload = retrieve(ROOT + relative)
        except RuntimeError as exc:
            if relative == 'index.html':
                raise
            if verbose:
                print(f'  skipped missing cross-reference: {relative} ({exc})', file=sys.stderr)
            continue
        files[relative] = payload
        index = Links(ROOT + relative)
        index.feed(payload.decode('utf-8', errors='replace'))
        for path in sorted(index.pages):
            if path not in seen and path not in todo:
                todo.append(path)
        assets.update(index.assets)
        if verbose and (len(files) == 1 or len(files) % 20 == 0):
            print(f'  collected {len(files)} HTML pages, {len(assets)} linked images')
    if len(files) < 65:
        raise RuntimeError(f'Only {len(files)} upstream HTML pages found; refusing incomplete manual.')
    image_files: dict[str, bytes] = {}
    # Fetch images in parallel; preserve all HTML even if an illustration is missing.
    if len(assets) > MAX_ASSETS:
        raise RuntimeError(f'Too many linked images ({len(assets)}); review before importing.')
    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = {pool.submit(retrieve, ROOT + path): path for path in sorted(assets)}
        for future in as_completed(futures):
            path = futures[future]
            try:
                image_files[path] = future.result()
            except RuntimeError as exc:
                if verbose:
                    print(f'  illustration unavailable: {path} ({exc})', file=sys.stderr)
    return files, image_files


def valid_html_zip(contents: bytes) -> bool:
    try:
        with ZipFile(BytesIO(contents)) as source:
            names = source.namelist()
            return (any(name.endswith('/index.html') or name == 'index.html' for name in names)
                    and sum(name.endswith('.html') for name in names) >= 65)
    except (OSError, ValueError, BadZipFile):
        return False


def fetch_manual(*, verbose: bool = True, retrieve=download) -> bytes:
    for url in DOWNLOADS:
        if verbose:
            print('Trying official HTML archive:', url)
        try:
            raw = retrieve(url, limit=MAX_ZIP_BYTES)
        except (RuntimeError, TypeError, ValueError) as exc:
            if verbose:
                print('  unavailable:', exc)
            continue
        if valid_html_zip(raw):
            if verbose:
                print('Official Agda HTML archive acquired.')
            return raw
        if verbose:
            print('  response was not a usable HTML ZIP')
    if verbose:
        print('Using same-version documentation crawler instead.')
    pages, images = crawl_release(verbose=verbose, retrieve=retrieve)
    stream = BytesIO()
    with ZipFile(stream, 'w', compression=ZIP_DEFLATED, compresslevel=6) as archive:
        for relative, payload in sorted({**pages, **images}.items()):
            archive.writestr('agda-2.9.0-rc3/' + relative, payload)
    return stream.getvalue()


def main(argv: list[str] | None = None) -> int:
    cli = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    source = cli.add_mutually_exclusive_group()
    source.add_argument('--archive', type=Path, help='Existing HTML ZIP or extracted Sphinx HTML directory')
    source.add_argument('--refresh', action='store_true', help='Re-download and replace the cached official export')
    cli.add_argument('--replace', action='store_true', help='Back up and replace existing chapter scaffolds')
    cli.add_argument('--dry-run', action='store_true', help='Preview changes without importing')
    cli.add_argument('--offline', action='store_true', help='Use existing cache; never attempt a download')
    args = cli.parse_args(argv)
    if args.archive:
        path = args.archive.resolve()
        if not path.exists():
            cli.error(f'No upstream HTML archive at {path}')
    else:
        path = DOCS / 'manual' / '_upstream' / 'agda-2.9.0-rc3-html.zip'
        if args.refresh or not path.is_file():
            if args.offline:
                cli.error('Offline mode: the Agda HTML archive has not been downloaded.')
            raw = fetch_manual()
            path.parent.mkdir(parents=True, exist_ok=True)
            temporary = path.with_suffix('.download')
            temporary.write_bytes(raw)
            temporary.replace(path)
            print(f'Cached {len(raw):,} bytes at {path}')
        else:
            print(f'Using cached {path}')
    command = [sys.executable, str(DOCS / 'import_agda_manual.py'), str(path)]
    if args.replace:
        command.append('--replace')
    command.append('--require-complete')
    if args.dry_run:
        command.append('--dry-run')
    result = subprocess.run(command, check=False)
    if result.returncode == 0:
        print('Open http://127.0.0.1:8000/documentation/reader.html?manual=mark%2Findex.html')
    return result.returncode


if __name__ == '__main__':
    raise SystemExit(main())
