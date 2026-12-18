#!/usr/bin/env python3
"""Serve the repository's local Monad documentation site with live reload."""

from __future__ import annotations

import argparse
import datetime
import email.utils
import hashlib
import io
import json
import mimetypes
import os
import re
import subprocess
import tarfile
import tempfile
import threading
import uuid
import xml.etree.ElementTree as ET
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, urlencode, unquote, urlsplit

if __package__:
    from .source_transactions import SourceConflict, SourceNotText, SourceTransactionError, save_source
    from .org_contract import document_from_path
    from .info_backend import InfoError, catalog as info_catalog, directories as info_directories, info_roots, load as load_info, search as search_info, audit_manual as audit_info
    from .wiki_backend import WikiError, status as wiki_status, search as wiki_search, article as wiki_article, default_database as wiki_default_database
    from .link_integrity import audit as audit_documentation_links
    from .org_link_integrity import audit as audit_org_links
    from .manual_search import MAX_QUERY_LENGTH as MAX_MANUAL_SEARCH_QUERY_LENGTH
    from .manual_search import search_manual
    from .manual_catalog import active_manual_root, manual_catalog
    from .manual_reader_catalog import reader_catalog, reader_document_path, reader_search
    from .type_search import TypeSyntaxError, core_symbols, search_core
    from .unicode_search import search_core_symbols, search_unicode
else:
    from source_transactions import SourceConflict, SourceNotText, SourceTransactionError, save_source
    from org_contract import document_from_path
    from info_backend import InfoError, catalog as info_catalog, directories as info_directories, info_roots, load as load_info, search as search_info, audit_manual as audit_info
    from wiki_backend import WikiError, status as wiki_status, search as wiki_search, article as wiki_article, default_database as wiki_default_database
    from link_integrity import audit as audit_documentation_links
    from org_link_integrity import audit as audit_org_links
    from manual_search import MAX_QUERY_LENGTH as MAX_MANUAL_SEARCH_QUERY_LENGTH
    from manual_search import search_manual
    from manual_catalog import active_manual_root, manual_catalog
    from manual_reader_catalog import reader_catalog, reader_document_path, reader_search
    from type_search import TypeSyntaxError, core_symbols, search_core
    from unicode_search import search_core_symbols, search_unicode


REPOSITORY_ROOT = Path(__file__).resolve().parent.parent
DOCUMENTATION_ROOT = REPOSITORY_ROOT / "documentation"
CORE_ROOT = REPOSITORY_ROOT / "core"
BLOG_POST_ROOT = DOCUMENTATION_ROOT / "blog" / "posts"
COMMUNITY_DATA_PATH = REPOSITORY_ROOT / "build" / "documentation-community.json"
MARK_MANUAL_URL_PREFIX = "/documentation/reference/mark/"
MARK_DOC_ROOT = REPOSITORY_ROOT / "mark" / "docs"
# The mark manual was exported to a sibling checkout (../mark). Serve its
# generated HTML from there when present; fall back to the historical in-repo
# path, otherwise the reader shows only the starter manual.
def _mark_manual_root() -> Path:
    sibling = REPOSITORY_ROOT.parent / "mark" / "build" / "html"
    if sibling.is_dir():
        return sibling
    return REPOSITORY_ROOT / "mark" / "build" / "html"


MARK_MANUAL_ROOT = _mark_manual_root()
MANUAL_STARTER_ROOT = DOCUMENTATION_ROOT / "manual"
COMMIT_PAGE_SIZE = 24
MAX_COMMIT_PAGE_SIZE = 50
MAX_COMMUNITY_REQUEST_BYTES = 32 * 1024
MAX_COMMUNITY_COMMENT_LENGTH = 2000
MAX_COMMUNITY_COMMENTS_PER_POST = 500
MAX_BLOG_POST_BYTES = 512 * 1024
MAX_BLOG_REQUEST_BYTES = MAX_BLOG_POST_BYTES + 32 * 1024
MAX_BLOG_TITLE_LENGTH = 160
MAX_COMMIT_DIFF_LINES = 5000
MAX_COMMIT_DIFF_CHARS = 1_000_000
COMMUNITY_STORE_LOCK = threading.Lock()
EXCLUDED_DIRECTORIES = {
    ".cache",
    ".dryc",
    ".git",
    ".mypy_cache",
    ".monad",
    ".omp",
    ".pytest_cache",
    ".ruff_cache",
    ".tox",
    ".venv",
    "__pycache__",
    "build",
    "dist",
    "local",
    "node_modules",
    "venv",
}
VISIBLE_HIDDEN_FILES = {
    ".clang-format",
    ".clang-tidy",
    ".dockerignore",
    ".editorconfig",
    ".gitattributes",
    ".gitignore",
    ".gitmodules",
    ".npmrc",
    ".python-version",
}
KNOWN_BINARY_SUFFIXES = {
    ".7z",
    ".a",
    ".apk",
    ".bin",
    ".bz2",
    ".db",
    ".dylib",
    ".exe",
    ".flac",
    ".gif",
    ".gz",
    ".ico",
    ".jar",
    ".jpeg",
    ".jpg",
    ".m4a",
    ".mov",
    ".mp3",
    ".mp4",
    ".o",
    ".otf",
    ".pdf",
    ".png",
    ".rar",
    ".so",
    ".sqlite",
    ".tar",
    ".tif",
    ".tiff",
    ".ttf",
    ".wasm",
    ".wav",
    ".webm",
    ".webp",
    ".woff",
    ".woff2",
    ".xz",
    ".zip",
}
MEDIA_SUFFIXES = {
    ".gif",
    ".ico",
    ".jpeg",
    ".jpg",
    ".mov",
    ".mp3",
    ".mp4",
    ".pdf",
    ".png",
    ".svg",
    ".wav",
    ".webm",
    ".webp",
}
READER_SUFFIXES = {
    ".c",
    ".cfg",
    ".cmake",
    ".conf",
    ".css",
    ".h",
    ".html",
    ".ini",
    ".js",
    ".json",
    ".jsonl",
    ".md",
    ".mark",
    ".mon",
    ".org",
    ".py",
    ".rst",
    ".sh",
    ".sql",
    ".svg",
    ".toml",
    ".txt",
    ".xml",
    ".yaml",
    ".yml",
}
DOCUMENT_SUFFIXES = {".mark", ".md", ".org", ".rst"}
MAX_SOURCE_BYTES = 4 * 1024 * 1024
ARCHIVE_SUFFIXES = (
    ".tar",
    ".tar.gz",
    ".tgz",
    ".tar.bz2",
    ".tbz",
    ".tbz2",
    ".tar.xz",
    ".txz",
)
MAX_ARCHIVE_BYTES = 512 * 1024 * 1024
MAX_ARCHIVE_MEMBERS = 20_000
MAX_ARCHIVE_MEMBER_BYTES = MAX_ARCHIVE_BYTES
MAX_ARCHIVE_PREVIEW_BYTES = 4 * 1024 * 1024
MONAD_BINARY = REPOSITORY_ROOT / "build" / "bin" / "monad"

API_ENDPOINTS = (
    {"method": "GET", "path": "/__api", "summary": "Discover this local API."},
    {"method": "GET", "path": "/__api/files", "summary": "List browsable project files and metadata."},
    {"method": "GET", "path": "/__api/changes", "summary": "List working-tree changes relative to HEAD."},
    {"method": "GET", "path": "/__api/symbols", "summary": "List indexed Core declarations."},
    {"method": "GET", "path": "/__api/type-search", "summary": "Search Core declarations by type.", "query": ["q"]},
    {"method": "GET", "path": "/__api/core-symbol-search", "summary": "Search Core declarations by name.", "query": ["q"]},
    {"method": "GET", "path": "/__api/unicode-search", "summary": "Search Unicode names and code points.", "query": ["q"]},
    {"method": "GET", "path": "/__api/source", "summary": "Read a project file or inspect a media file.", "query": ["path"]},
    {"method": "GET", "path": "/__api/archive", "summary": "List a bounded, read-only tar archive.", "query": ["path"]},
    {"method": "GET", "path": "/__api/archive-member", "summary": "Preview or download one regular archive member.", "query": ["path", "index", "download"]},
    {"method": "GET", "path": "/__api/manual/catalog", "summary": "List the complete editable reference and separately namespaced generated Mark chapters."},
    {"method": "GET", "path": "/__api/manual-search", "summary": "Search the editable reference and generated Mark chapters together.", "query": ["q", "scope", "manual"]},
    {"method": "GET", "path": "/__api/documentation-links", "summary": "Audit local documentation links."},
    {"method": "GET", "path": "/__api/org/audit", "summary": "Audit links in authored Org pages."},
    {"method": "GET", "path": "/__api/org/render", "summary": "Parse an authored Org page into structured JSON.", "query": ["path"]},
    {"method": "GET", "path": "/__api/info/manuals", "summary": "List locally installed GNU Info manuals."},
    {"method": "GET", "path": "/__api/info/node", "summary": "Read one GNU Info node.", "query": ["manual", "node"]},
    {"method": "GET", "path": "/__api/info/search", "summary": "Search GNU Info manuals.", "query": ["q", "manual", "scope", "limit"]},
    {"method": "GET", "path": "/__api/info/audit", "summary": "Audit a GNU Info manual graph.", "query": ["manual"]},
    {"method": "GET", "path": "/__api/wiki/status", "summary": "Report local Wiki index availability."},
    {"method": "GET", "path": "/__api/wiki/search", "summary": "Search the local Wiki index.", "query": ["q", "limit"]},
    {"method": "GET", "path": "/__api/wiki/article", "summary": "Read a local Wiki article by title.", "query": ["title"]},
    {"method": "GET", "path": "/__api/commits", "summary": "Search local Git history.", "query": ["q", "path", "offset", "limit"]},
    {"method": "GET", "path": "/__api/commit-diff", "summary": "Read a bounded commit patch.", "query": ["id"]},
    {"method": "GET", "path": "/__api/blog", "summary": "List published local blog posts.", "query": ["user"]},
    {"method": "GET", "path": "/__api/blog-feed", "summary": "Read the local RSS 2.0 feed."},
    {"method": "GET", "path": "/__api/community", "summary": "Read local discussion and vote data.", "query": ["slug", "user"]},
    {"method": "GET", "path": "/__api/stats", "summary": "Read repository and Core counts."},
    {"method": "GET", "path": "/__api/compiler-status", "summary": "Inspect configured Monad executable locations."},
    {"method": "GET", "path": "/__api/repl/capabilities", "summary": "Inspect REPL availability; no evaluator is connected."},
    {"method": "POST", "path": "/__api/repl/evaluate", "summary": "Submit the versioned REPL contract; currently returns unavailable.", "json": ["contract", "mode", "code", "id"]},
    {"method": "POST", "path": "/__api/community", "summary": "Submit local discussion or vote data.", "json": ["slug", "user", "action", "vote|author|body"], "requires_origin": True},
    {"method": "POST", "path": "/__api/blog", "summary": "Publish a local Org post.", "json": ["title", "description", "body"], "requires_origin": True},
    {"method": "POST", "path": "/__api/diff", "summary": "Compare two source strings.", "json": ["path", "original", "current"], "requires_origin": True},
    {"method": "POST", "path": "/__api/format", "summary": "Format Monad source without saving it.", "json": ["path", "content"], "requires_origin": True},
    {"method": "POST", "path": "/__api/save", "summary": "Save text with SHA-256 conflict protection.", "json": ["path", "sha256", "content"], "requires_origin": True},
)


def discover_monad_locations():
    executable_names = ["monad"]
    if os.name == "nt":
        executable_names.append("monad.exe")

    candidates = []
    for entry in os.environ.get("PATH", "").split(os.pathsep):
        directory = Path(entry or os.curdir).expanduser()
        candidates.extend((directory / name, "PATH") for name in executable_names)

    candidates.extend(
        (
            (REPOSITORY_ROOT / "build" / "bin" / name, "Checkout build")
            for name in executable_names
        )
    )
    candidates.extend(
        (
            (REPOSITORY_ROOT / "local" / "bin" / name, "Checkout-local install")
            for name in executable_names
        )
    )
    configured_bin = os.environ.get("BINDIR")
    if configured_bin:
        configured_directory = Path(configured_bin).expanduser()
        candidates.extend(
            (configured_directory / name, "Configured BINDIR")
            for name in executable_names
        )
    prefix = os.environ.get("PREFIX")
    if prefix:
        prefix_bin = Path(prefix).expanduser() / "bin"
        candidates.extend((prefix_bin / name, "PREFIX/bin") for name in executable_names)
    try:
        user_bin = Path.home() / ".local" / "bin"
        candidates.extend((user_bin / name, "User-local install") for name in executable_names)
    except (OSError, RuntimeError):
        pass

    locations = []
    by_resolved_path = {}
    for candidate, source in candidates:
        try:
            if not candidate.is_file() or not os.access(candidate, os.X_OK):
                continue
            resolved = str(candidate.resolve(strict=True))
        except (OSError, RuntimeError):
            continue
        location = by_resolved_path.get(resolved)
        if location is not None:
            if source not in location["sources"]:
                location["sources"].append(source)
            continue
        location = {
            "path": resolved,
            "sources": [source],
        }
        by_resolved_path[resolved] = location
        locations.append(location)

    return locations


class DocumentationHandler(SimpleHTTPRequestHandler):
    extensions_map = {
        **SimpleHTTPRequestHandler.extensions_map,
        ".mon": "text/plain; charset=utf-8",
        ".org": "text/plain; charset=utf-8",
    }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(REPOSITORY_ROOT), **kwargs)

    def do_GET(self):
        request_path = unquote(urlsplit(self.path).path)
        if request_path == "/":
            self.send_response(302)
            self.send_header("Location", "/documentation/")
            self.end_headers()
            return

        if request_path == "/__live":
            self._send_live_version()
            return

        if request_path == "/__api":
            self._send_api_index()
            return

        if request_path == "/__api/files":
            self._send_source_files()
            return

        if request_path == "/__api/changes":
            self._send_working_tree_changes()
            return

        if request_path == "/__api/symbols":
            self._send_core_symbols()
            return

        if request_path == "/__api/type-search":
            self._send_core_type_search(urlsplit(self.path).query)
            return

        if request_path == "/__api/core-symbol-search":
            self._send_core_symbol_search(urlsplit(self.path).query)
            return

        if request_path == "/__api/unicode-search":
            self._send_unicode_search(urlsplit(self.path).query)
            return

        if request_path == "/__api/org/audit":
            self._send_json(200, audit_org_links(DOCUMENTATION_ROOT))
            return

        if request_path == "/__api/org/render":
            self._send_org_document(urlsplit(self.path).query)
            return
        if request_path == "/__api/wiki/status":
            self._send_wiki_status()
            return

        if request_path == "/__api/wiki/search":
            self._send_wiki_search(urlsplit(self.path).query)
            return

        if request_path == "/__api/wiki/article":
            self._send_wiki_article(urlsplit(self.path).query)
            return

        # The source browser intentionally excludes private storage. Never
        # allow a static URL to serve a manually configured local Wiki DB.
        if request_path.startswith(("/local/", "/.git/", "/.cache/")):
            self.send_error(404)
            return

        if request_path == "/__api/info/manuals":
            self._send_info_manuals()
            return

        if request_path == "/__api/info/node":
            self._send_info_node(urlsplit(self.path).query)
            return

        if request_path == "/__api/info/audit":
            self._send_info_audit(urlsplit(self.path).query)
            return

        if request_path == "/__api/documentation-links":
            self._send_json(200, audit_documentation_links(DOCUMENTATION_ROOT))
            return

        if request_path == "/__api/info/search":
            self._send_info_search(urlsplit(self.path).query)
            return

        if request_path == "/__api/manual/catalog":
            self._send_json(200, reader_catalog(MARK_MANUAL_ROOT, MANUAL_STARTER_ROOT))
            return

        if request_path == "/__api/manual-search":
            self._send_manual_search(urlsplit(self.path).query)
            return

        if request_path == "/__api/source":
            self._send_source_file()
            return

        if request_path == "/__api/archive":
            self._send_archive_catalog(urlsplit(self.path).query)
            return

        if request_path == "/__api/archive-member":
            self._send_archive_member(urlsplit(self.path).query)
            return

        if request_path == "/__api/commits":
            self._send_commits(urlsplit(self.path).query)
            return

        if request_path == "/__api/commit-diff":
            self._send_commit_diff(urlsplit(self.path).query)
            return

        if request_path == "/__api/blog":
            self._send_blog_posts(urlsplit(self.path).query)
            return

        if request_path == "/__api/blog-feed":
            self._send_blog_feed()
            return

        if request_path == "/__api/community":
            self._send_community(urlsplit(self.path).query)
            return

        if request_path == "/__api/stats":
            self._send_project_stats()
            return

        if request_path == "/__api/compiler-status":
            self._send_compiler_status()
            return

        if request_path == "/__api/repl/capabilities":
            self._send_json(200, {
                "contract": "monad.repl.v1",
                "available": False,
                "modes": ["host", "core", "wisp"],
                "endpoint": "/__api/repl/evaluate",
                "max_input_bytes": 32768,
                "reason": "No sandboxed Monad evaluator is connected to the documentation server.",
            })
            return

        if self._serve_manual_document(request_path, urlsplit(self.path).query):
            return

        if self._redirect_manual_page(request_path, urlsplit(self.path).query):
            return

        if self._redirect_project_text(request_path):
            return

        # Even if MONAD_WIKI_DB was mistakenly configured inside the served
        # checkout, never expose the SQLite file through static file serving.
        try:
            disk_path = Path(self.translate_path(self.path)).resolve()
            if disk_path == wiki_default_database(REPOSITORY_ROOT):
                self.send_error(404)
                return
        except (OSError, ValueError):
            self.send_error(404)
            return
        super().do_GET()

    def do_POST(self):
        request_path = urlsplit(self.path).path
        if request_path == "/__api/repl/evaluate":
            # Deliberately an inert contract endpoint, not an eval/subprocess
            # escape hatch. A future engine must be sandboxed separately.
            length_text = self.headers.get("Content-Length", "")
            try:
                length = int(length_text)
            except (ValueError, TypeError):
                length = -1
            if length < 1 or length > 65536:
                self._send_json(413, {"contract": "monad.repl.v1", "ok": False,
                    "error": {"code": "INVALID_LENGTH", "message": "Invalid REPL request size."}})
                return
            try:
                payload = json.loads(self.rfile.read(length))
            except (UnicodeError, ValueError):
                self._send_json(400, {"contract": "monad.repl.v1", "ok": False,
                    "error": {"code": "INVALID_JSON", "message": "Malformed REPL request."}})
                return
            if not isinstance(payload, dict) or payload.get("contract") != "monad.repl.v1" \
                    or payload.get("mode") not in ("host", "core", "wisp") \
                    or not isinstance(payload.get("code"), str) or not payload["code"].strip() \
                    or len(payload["code"].encode("utf-8")) > 32768 \
                    or not isinstance(payload.get("id"), str) \
                    or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", payload["id"]):
                self._send_json(400, {"contract": "monad.repl.v1", "ok": False,
                    "error": {"code": "INVALID_REQUEST", "message": "Request violates REPL contract."}})
                return
            self._send_json(501, {"contract": "monad.repl.v1", "id": payload["id"], "ok": False,
                "error": {"code": "REPL_NOT_CONNECTED", "message":
                    "The documentation workspace has no executable Monad REPL backend yet."}})
            return
        if request_path == "/__api/community":
            self._save_community()
            return
        if request_path == "/__api/blog":
            self._publish_blog_post()
            return
        if request_path == "/__api/diff":
            self._send_text_diff()
            return
        if request_path == "/__api/format":
            self._format_source()
            return
        if request_path != "/__api/save":
            self.send_error(404)
            return

        self._save_source_file()

    def _send_live_version(self):
        digest = hashlib.sha256()
        watched_roots = (DOCUMENTATION_ROOT, CORE_ROOT, MARK_DOC_ROOT)
        for root in watched_roots:
            for path in sorted(root.rglob("*")):
                if not path.is_file() or "__pycache__" in path.parts:
                    continue
                try:
                    file_stat = path.stat()
                    relative_path = path.relative_to(REPOSITORY_ROOT).as_posix()
                except (OSError, ValueError):
                    continue
                digest.update(relative_path.encode())
                digest.update(str(file_stat.st_mtime_ns).encode())
                digest.update(str(file_stat.st_size).encode())

        body = digest.hexdigest().encode("ascii")
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _send_json(self, status, payload):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _send_api_index(self):
        self._send_json(
            200,
            {
                "contract": "monad.docs-api.v1",
                "base_path": "/__api",
                "description": (
                    "Loopback-only, scriptable documentation and repository APIs. "
                    "Records include query or JSON body fields; POST write operations "
                    "require an Origin matching the request Host."
                ),
                "endpoints": API_ENDPOINTS,
                "examples": [
                    {
                        "name": "Find map by type",
                        "curl": (
                            "curl -fsSG http://127.0.0.1:8000/__api/type-search "
                            "--data-urlencode 'q=(a -> b) -> List a -> List b'"
                        ),
                    },
                    {
                        "name": "Search Unicode by code point",
                        "curl": (
                            "curl -fsSG http://127.0.0.1:8000/__api/unicode-search "
                            "--data-urlencode 'q=U+03BB'"
                        ),
                    },
                    {
                        "name": "Read a project source file",
                        "curl": (
                            "curl -fsSG http://127.0.0.1:8000/__api/source "
                            "--data-urlencode 'path=core/Control/Arrow.mon'"
                        ),
                    },
                ],
            },
        )

    def _send_wiki_status(self):
        try:
            self._send_json(200, wiki_status(wiki_default_database(REPOSITORY_ROOT)))
        except (WikiError, OSError) as error:
            self._send_json(503, {"error": str(error)})

    def _send_wiki_search(self, raw_query):
        params = parse_qs(raw_query)
        term = params.get("q", [""])[0]
        try:
            limit = int(params.get("limit", ["15"])[0])
            self._send_json(200, wiki_search(wiki_default_database(REPOSITORY_ROOT), term, limit=limit))
        except (WikiError, ValueError, OSError) as error:
            self._send_json(400, {"error": str(error)})

    def _send_wiki_article(self, raw_query):
        title = parse_qs(raw_query).get("title", [""])[0]
        try:
            self._send_json(200, wiki_article(wiki_default_database(REPOSITORY_ROOT), title))
        except (WikiError, OSError) as error:
            self._send_json(404, {"error": str(error)})

    def _send_org_document(self, raw_query):
        """Render only locally authored Org files to inert, structured JSON."""
        params = parse_qs(raw_query)
        specified = params.get('path', [''])[0]
        if (len(specified) > 1024 or not specified.startswith('documentation/')
                or not specified.endswith('.org') or '\x00' in specified):
            self._send_json(400, {'error': 'Use a documentation/*.org path.'})
            return
        try:
            path = (REPOSITORY_ROOT / specified).resolve(strict=True)
            path.relative_to(DOCUMENTATION_ROOT.resolve(strict=True))
            content = document_from_path(path, specified)
        except (ValueError, FileNotFoundError, PermissionError, UnicodeDecodeError):
            self._send_json(404, {'error': 'Org document is unavailable or invalid.'})
            return
        except OSError:
            self._send_json(500, {'error': 'Could not load the Org document.'})
            return
        self._send_json(200, content)

    def _send_info_manuals(self):
        """List GNU Info manuals reachable through configured local directories."""
        manuals = info_catalog(info_roots(REPOSITORY_ROOT))
        self._send_json(200, {"manuals": info_directories(manuals),
                              "count": max(0, len(manuals) - int("dir" in manuals)),
                              "has_dir": "dir" in manuals})

    def _send_info_node(self, raw_query):
        params = parse_qs(raw_query)
        manual = params.get("manual", ["dir"])[0]
        node = params.get("node", ["Top"])[0]
        if len(node) > 512 or "\0" in node:
            self._send_json(400, {"error": "Info node name is invalid."})
            return
        manuals = info_catalog(info_roots(REPOSITORY_ROOT))
        try:
            current = load_info(manual, manuals)
            selected, position = current.find(node)
        except (InfoError, OSError) as exc:
            self._send_json(404, {"error": str(exc)})
            return
        self._send_json(200, {"node": selected.public(manual, position, len(current.nodes)),
                              "title": current.title, "toc": current.toc(),
                              "order_prev": current.nodes[position-1].name if position > 0 else None,
                              "order_next": current.nodes[position+1].name
                              if position + 1 < len(current.nodes) else None})

    def _send_info_audit(self, raw_query):
        name = parse_qs(raw_query).get("manual", [""])[0]
        try:
            result = audit_info(name, info_catalog(info_roots(REPOSITORY_ROOT)))
        except (InfoError, OSError) as exc:
            self._send_json(404, {"error": str(exc)})
            return
        self._send_json(200, result)

    def _send_info_search(self, raw_query):
        params = parse_qs(raw_query)
        manual = params.get("manual", [""])[0]
        query = params.get("q", [""])[0]
        scope = params.get("scope", ["manual"])[0]
        try:
            limit = int(params.get("limit", ["35"])[0])
            if limit < 1 or limit > 80:
                raise ValueError()
        except ValueError:
            self._send_json(400, {"error": "Search limit must be between 1 and 80."})
            return
        try:
            result = search_info(info_catalog(info_roots(REPOSITORY_ROOT)),
                                 query, manual, scope, limit)
        except InfoError as exc:
            self._send_json(400, {"error": str(exc)})
            return
        self._send_json(200, result)

    def _send_core_symbols(self):
        symbols = core_symbols(CORE_ROOT)
        self._send_json(
            200,
            {
                "count": len(symbols),
                "symbols": [symbol.public() for symbol in symbols],
            },
        )

    def _send_core_type_search(self, raw_query):
        query = parse_qs(raw_query).get("q", [""])[0]
        try:
            result = search_core(CORE_ROOT, query)
        except TypeSyntaxError as error:
            self._send_json(400, {"error": str(error)})
            return
        self._send_json(200, result)

    def _send_core_symbol_search(self, raw_query):
        query = parse_qs(raw_query).get("q", [""])[0]
        try:
            result = search_core_symbols(CORE_ROOT, query)
        except ValueError as error:
            self._send_json(400, {"error": str(error)})
            return
        self._send_json(200, result)

    def _send_unicode_search(self, raw_query):
        query = parse_qs(raw_query).get("q", [""])[0]
        try:
            result = search_unicode(query)
        except ValueError as error:
            self._send_json(400, {"error": str(error)})
            return
        self._send_json(200, result)

    def _send_manual_search(self, raw_query):
        parameters = parse_qs(raw_query)
        query = parameters.get("q", [""])[0]
        scope = parameters.get("scope", [""])[0]
        manual = parameters.get("manual", ["mark"])[0]
        if len(query) > MAX_MANUAL_SEARCH_QUERY_LENGTH:
            self._send_json(
                400,
                {"error": f"Search query must be at most {MAX_MANUAL_SEARCH_QUERY_LENGTH} characters."},
            )
            return
        if manual != "mark":
            self._send_json(400, {"error": "Only the Mark-authored Monad manual is available."})
            return
        try:
            result = reader_search(MARK_MANUAL_ROOT, MANUAL_STARTER_ROOT, query, scope=scope)
        except (OSError, ValueError) as error:
            self._send_json(400, {"error": str(error)})
            return
        result["manual"] = manual
        self._send_json(200, result)

    @staticmethod
    def _run_git(arguments, timeout=20):
        try:
            result = subprocess.run(
                ["git", "--no-pager", *arguments],
                cwd=REPOSITORY_ROOT,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired) as error:
            return None, str(error)
        return result, ""

    def _send_commits(self, raw_query):
        query = parse_qs(raw_query)
        message_query = query.get("q", [""])[0].strip()
        path_query = query.get("path", [""])[0].strip()
        if len(message_query) > 120 or "\0" in message_query:
            self._send_json(400, {"error": "Commit message search must be at most 120 characters and contain no NUL."})
            return
        if (
            len(path_query) > 300
            or "\\" in path_query
            or Path(path_query).is_absolute()
            or ".." in Path(path_query).parts
            or "\0" in path_query
        ):
            self._send_json(400, {"error": "Use a repository-relative source path without parent segments."})
            return
        try:
            offset = int(query.get("offset", ["0"])[0])
            limit = int(query.get("limit", [str(COMMIT_PAGE_SIZE)])[0])
        except ValueError:
            self._send_json(400, {"error": "Commit offset and limit must be integers."})
            return
        if offset < 0 or offset > 1_000_000 or limit < 1 or limit > MAX_COMMIT_PAGE_SIZE:
            self._send_json(400, {"error": "Commit pagination is outside the supported range."})
            return

        filter_args = []
        if message_query:
            filter_args.extend([
                "--fixed-strings",
                "--regexp-ignore-case",
                f"--grep={message_query}",
            ])
        path_args = ["--", f":(literal){path_query}"] if path_query else []
        count_args = (
            ["log", "--all", "--format=%H", *filter_args, *path_args]
            if message_query or path_query
            else ["rev-list", "--all", "--count"]
        )
        count_result, error = self._run_git(count_args)
        if count_result is None or count_result.returncode != 0:
            self._send_json(503, {"error": "Git history is unavailable in this checkout."})
            return
        try:
            total = (
                len(count_result.stdout.splitlines())
                if message_query or path_query
                else int(count_result.stdout.strip())
            )
        except ValueError:
            self._send_json(503, {"error": "Git returned an invalid history count."})
            return

        log_result, error = self._run_git(
            [
                "log",
                "--all",
                "--date=short",
                "--format=%H%x00%h%x00%cs%x00%an%x00%s%x1e",
                *filter_args,
                f"--skip={offset}",
                f"--max-count={limit}",
                *path_args,
            ]
        )
        if log_result is None or log_result.returncode != 0:
            self._send_json(503, {"error": "Git could not read this checkout’s history."})
            return

        commits = []
        for record in log_result.stdout.split("\x1e"):
            fields = record.strip("\r\n").split("\0", 4)
            if len(fields) != 5 or not fields[0]:
                continue
            commit_hash, short_hash, commit_date, author, subject = fields
            commits.append(
                {
                    "hash": commit_hash,
                    "short": short_hash,
                    "date": commit_date,
                    "author": author,
                    "subject": subject,
                }
            )

        self._send_json(
            200,
            {
                "commits": commits,
                "offset": offset,
                "limit": limit,
                "total": total,
                "hasMore": offset + len(commits) < total,
            },
        )

    def _send_commit_diff(self, raw_query):
        commit_hash = parse_qs(raw_query).get("id", [""])[0].lower()
        if not re.fullmatch(r"(?:[0-9a-f]{40}|[0-9a-f]{64})", commit_hash):
            self._send_json(400, {"error": "A full Git commit hash is required."})
            return

        result, error = self._run_git(
            [
                "show",
                "--format=fuller",
                "--stat",
                "--patch",
                "--no-ext-diff",
                "--no-textconv",
                "--no-renames",
                "--no-color",
                "--unified=3",
                commit_hash,
                "--",
            ],
            timeout=30,
        )
        if result is None:
            self._send_json(503, {"error": "Git could not prepare this commit diff."})
            return
        if result.returncode != 0:
            self._send_json(404, {"error": "That commit is not available in this checkout."})
            return

        lines = []
        character_count = 0
        truncated = False
        for line_number, line in enumerate(io.StringIO(result.stdout)):
            if line_number >= MAX_COMMIT_DIFF_LINES or character_count + len(line) > MAX_COMMIT_DIFF_CHARS:
                truncated = True
                break
            lines.append(line)
            character_count += len(line)
        if truncated:
            lines.append(
                f"\n[Diff truncated after {MAX_COMMIT_DIFF_LINES} lines or "
                f"{MAX_COMMIT_DIFF_CHARS:,} characters. Run `git show {commit_hash}` "
                "for the complete patch.]\n"
            )
        body = "".join(lines).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    @staticmethod
    def _blog_front_matter(path):
        if path.is_symlink() or not path.is_file():
            return None
        try:
            if path.stat().st_size > MAX_BLOG_POST_BYTES:
                return None
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            return None
        lines = text.splitlines()
        if not lines:
            return None
        if path.suffix == '.org':
            metadata = {}
            for line in lines[:30]:
                match = re.fullmatch(r'#\+(TITLE|DATE|DESCRIPTION|PUBLISHED):\s*(.*)', line, re.I)
                if match:
                    metadata[match.group(1).lower()] = match.group(2).strip()
        elif lines[0].strip() != "---":
            return None

        if path.suffix != ".org":
            closing_index = next(
                (index for index in range(1, len(lines)) if lines[index].strip() == "---"),
                None,
            )
            if closing_index is None:
                return None

            metadata = {}
            for line in lines[1:closing_index]:
                match = re.fullmatch(r"(title|date|description|published):\s*(.*?)\s*", line)
                if not match:
                    continue
                value = match.group(2)
                if len(value) >= 2 and value[0] == value[-1] == "'":
                    value = value[1:-1].replace("''", "'")
                elif len(value) >= 2 and value[0] == value[-1] == '"':
                    try:
                        decoded_value = json.loads(value)
                    except json.JSONDecodeError:
                        continue
                    if not isinstance(decoded_value, str):
                        continue
                    value = decoded_value
                metadata[match.group(1)] = value

        slug = path.stem
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,79}", slug):
            return None
        if metadata.get("published", "true").lower() in {"false", "no", "0"}:
            return None
        title = metadata.get("title", "").strip()
        post_date = metadata.get("date", "").strip()
        if not title or not post_date:
            return None
        try:
            datetime.date.fromisoformat(post_date)
        except ValueError:
            return None

        description = metadata.get("description", "").strip()
        if len(description) > 240:
            description = description[:237].rstrip() + "…"
        try:
            project_path = path.resolve(strict=True).relative_to(REPOSITORY_ROOT)
        except (OSError, ValueError):
            return None
        return {
            "slug": slug,
            "path": project_path.as_posix(),
            "title": title,
            "date": post_date,
            "description": description,
        }

    def _send_blog_posts(self, raw_query):
        user_id = parse_qs(raw_query).get("user", [""])[0]
        if user_id and not re.fullmatch(r"[a-zA-Z0-9_-]{16,80}", user_id):
            self._send_json(400, {"error": "The local reader ID is invalid."})
            return

        posts = []
        if BLOG_POST_ROOT.is_dir():
            found = {}
            for path in (*BLOG_POST_ROOT.glob("*.md"), *BLOG_POST_ROOT.glob("*.org")):
                post = self._blog_front_matter(path)
                if post:
                    found[post['slug']] = post
            posts = list(found.values())
        posts.sort(key=lambda post: (post["date"], post["slug"]), reverse=True)

        try:
            with COMMUNITY_STORE_LOCK:
                community = self._read_community_data()
        except (OSError, ValueError, json.JSONDecodeError):
            self._send_json(500, {"error": "Local discussion data could not be read."})
            return

        for post in posts:
            post["community"] = self._community_summary(
                community, post["slug"], user_id
            )
        self._send_json(200, {"count": len(posts), "posts": posts})

    def _send_blog_feed(self):
        posts = []
        if BLOG_POST_ROOT.is_dir():
            found = {}
            for path in (*BLOG_POST_ROOT.glob("*.md"), *BLOG_POST_ROOT.glob("*.org")):
                post = self._blog_front_matter(path)
                if post:
                    found[post['slug']] = post
            posts = list(found.values())
        posts.sort(key=lambda post: (post["date"], post["slug"]), reverse=True)

        base_url = f"http://127.0.0.1:{self.server.server_port}"
        feed_url = f"{base_url}/__api/blog-feed"
        root = ET.Element("rss", {"version": "2.0"})
        channel = ET.SubElement(root, "channel")
        ET.SubElement(channel, "title").text = "Monad compiler blog"
        ET.SubElement(channel, "link").text = f"{base_url}/documentation/blog.html"
        ET.SubElement(channel, "description").text = (
            "Local notes about the Monad compiler, language, and project."
        )
        ET.SubElement(channel, "lastBuildDate").text = email.utils.format_datetime(
            datetime.datetime.now(datetime.timezone.utc)
        )
        ET.register_namespace("atom", "http://www.w3.org/2005/Atom")
        ET.SubElement(
            channel,
            "{http://www.w3.org/2005/Atom}link",
            {"href": feed_url, "rel": "self", "type": "application/rss+xml"},
        )
        for post in posts:
            item = ET.SubElement(channel, "item")
            ET.SubElement(item, "title").text = post["title"]
            item_url = (
                f"{base_url}/documentation/editor.html?"
                f"{urlencode({'path': post['path'], 'mode': 'read'})}#workspace"
            )
            ET.SubElement(item, "link").text = item_url
            ET.SubElement(item, "guid", {"isPermaLink": "true"}).text = item_url
            post_date = datetime.date.fromisoformat(post["date"])
            published = datetime.datetime.combine(
                post_date,
                datetime.time.min,
                tzinfo=datetime.timezone.utc,
            )
            ET.SubElement(item, "pubDate").text = email.utils.format_datetime(published)
            ET.SubElement(item, "description").text = post["description"]

        body = ET.tostring(root, encoding="utf-8", xml_declaration=True)
        self.send_response(200)
        self.send_header("Content-Type", "application/rss+xml; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _publish_blog_post(self):
        if not self._is_same_origin_editor_request():
            self._send_json(403, {"error": "Blog posts must be published from the local documentation site."})
            return
        content_type = self.headers.get("Content-Type", "").split(";", 1)[0].strip().lower()
        if content_type != "application/json":
            self._send_json(415, {"error": "Expected an application/json request."})
            return
        try:
            content_length = int(self.headers.get("Content-Length", ""))
        except ValueError:
            self._send_json(411, {"error": "Content-Length is required."})
            return
        if content_length < 0 or content_length > MAX_BLOG_REQUEST_BYTES:
            self._send_json(413, {"error": "Blog post is larger than the local publishing limit."})
            return
        try:
            payload = json.loads(self.rfile.read(content_length))
        except (json.JSONDecodeError, UnicodeDecodeError):
            self._send_json(400, {"error": "Blog request must contain valid UTF-8 JSON."})
            return
        if not isinstance(payload, dict):
            self._send_json(400, {"error": "Blog request must be a JSON object."})
            return

        title = payload.get("title")
        description = payload.get("description", "")
        body = payload.get("body")
        if (
            not isinstance(title, str)
            or not isinstance(description, str)
            or not isinstance(body, str)
        ):
            self._send_json(400, {"error": "A post needs a title, summary, and Org body."})
            return
        title = title.strip()
        description = description.strip()
        body = body.strip()
        if not title or len(title) > MAX_BLOG_TITLE_LENGTH:
            self._send_json(
                400,
                {"error": f"Post titles must contain 1–{MAX_BLOG_TITLE_LENGTH} characters."},
            )
            return
        if "\n" in title or "\r" in title or "\n" in description or "\r" in description:
            self._send_json(400, {"error": "Post titles and summaries must each stay on one line."})
            return
        if len(description) > 240:
            self._send_json(400, {"error": "Post summaries must be at most 240 characters."})
            return
        if not body:
            self._send_json(400, {"error": "A post needs an Org body."})
            return

        slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:80].rstrip("-")
        if not slug:
            self._send_json(400, {"error": "The title needs at least one ASCII letter or number for its filename."})
            return
        post_date = datetime.date.today().isoformat()

        def clean_metadata(value):
            return value.replace('\r', ' ').replace('\n', ' ').strip()

        content = (
            f"#+TITLE: {clean_metadata(title)}\n"
            f"#+DATE: {post_date}\n"
            f"#+DESCRIPTION: {clean_metadata(description)}\n"
            "#+PUBLISHED: true\n\n"
            f"{body}\n"
        )
        try:
            encoded_content = content.encode("utf-8")
        except UnicodeEncodeError:
            self._send_json(400, {"error": "Post text must contain valid Unicode characters."})
            return
        if len(encoded_content) > MAX_BLOG_POST_BYTES:
            self._send_json(413, {"error": "Blog post exceeds the 512 KiB file limit."})
            return

        try:
            BLOG_POST_ROOT.mkdir(parents=True, exist_ok=True)
            blog_root = BLOG_POST_ROOT.resolve(strict=True)
            blog_root.relative_to(DOCUMENTATION_ROOT.resolve(strict=True))
            post_path = blog_root / f"{slug}.org"
            if (blog_root / f"{slug}.md").exists():
                raise FileExistsError('Legacy post already exists')
            descriptor = os.open(
                post_path,
                os.O_WRONLY | os.O_CREAT | os.O_EXCL,
                0o644,
            )
            try:
                with os.fdopen(descriptor, "w", encoding="utf-8") as output:
                    output.write(content)
                    output.flush()
                    os.fsync(output.fileno())
            except OSError:
                post_path.unlink(missing_ok=True)
                raise
        except FileExistsError:
            self._send_json(409, {"error": "A post with this title already exists; choose a more specific title."})
            return
        except (OSError, ValueError):
            self._send_json(500, {"error": "The post could not be written inside documentation/blog/posts/."})
            return

        post = self._blog_front_matter(post_path)
        if post is None:
            post_path.unlink(missing_ok=True)
            self._send_json(500, {"error": "The new post did not pass the published-post metadata check."})
            return
        self._send_json(201, {"post": post})

    @staticmethod
    def _read_community_data():
        try:
            data = json.loads(COMMUNITY_DATA_PATH.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return {"version": 1, "posts": {}}
        if (
            not isinstance(data, dict)
            or data.get("version") != 1
            or not isinstance(data.get("posts"), dict)
        ):
            raise ValueError("Unsupported local discussion data.")
        return data

    @staticmethod
    def _community_summary(data, slug, user_id):
        post_data = data.get("posts", {}).get(slug, {})
        if not isinstance(post_data, dict):
            post_data = {}
        votes = post_data.get("votes", {})
        if not isinstance(votes, dict):
            votes = {}
        comments = post_data.get("comments", [])
        if not isinstance(comments, list):
            comments = []
        upvotes = sum(value == 1 for value in votes.values())
        downvotes = sum(value == -1 for value in votes.values())
        my_vote = votes.get(user_id, 0)
        if my_vote not in (-1, 1):
            my_vote = 0
        return {
            "upvotes": upvotes,
            "downvotes": downvotes,
            "score": upvotes - downvotes,
            "myVote": my_vote,
            "commentCount": len(comments),
        }

    def _send_community(self, raw_query):
        query = parse_qs(raw_query)
        slug = query.get("slug", [""])[0]
        user_id = query.get("user", [""])[0]
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,79}", slug):
            self._send_json(400, {"error": "A valid post slug is required."})
            return
        if not re.fullmatch(r"[a-zA-Z0-9_-]{16,80}", user_id):
            self._send_json(400, {"error": "The local reader ID is invalid."})
            return
        try:
            with COMMUNITY_STORE_LOCK:
                data = self._read_community_data()
        except (OSError, ValueError, json.JSONDecodeError):
            self._send_json(500, {"error": "Local discussion data could not be read."})
            return
        post_data = data.get("posts", {}).get(slug, {})
        if not isinstance(post_data, dict):
            post_data = {}
        comments = post_data.get("comments", [])
        if not isinstance(comments, list):
            comments = []
        self._send_json(
            200,
            {
                "community": self._community_summary(data, slug, user_id),
                "comments": comments,
            },
        )

    def _save_community(self):
        if not self._is_same_origin_editor_request():
            self._send_json(403, {"error": "Discussion actions must come from the local site."})
            return
        content_type = self.headers.get("Content-Type", "").split(";", 1)[0].strip().lower()
        if content_type != "application/json":
            self._send_json(415, {"error": "Expected an application/json request."})
            return
        try:
            content_length = int(self.headers.get("Content-Length", ""))
        except ValueError:
            self._send_json(411, {"error": "Content-Length is required."})
            return
        if content_length < 0 or content_length > MAX_COMMUNITY_REQUEST_BYTES:
            self._send_json(413, {"error": "Discussion request is too large."})
            return
        try:
            payload = json.loads(self.rfile.read(content_length))
        except (json.JSONDecodeError, UnicodeDecodeError):
            self._send_json(400, {"error": "Discussion request must contain valid UTF-8 JSON."})
            return
        if not isinstance(payload, dict):
            self._send_json(400, {"error": "Discussion request must be a JSON object."})
            return

        slug = payload.get("slug")
        user_id = payload.get("user")
        action = payload.get("action")
        if not isinstance(slug, str) or not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,79}", slug):
            self._send_json(400, {"error": "A valid post slug is required."})
            return
        if not isinstance(user_id, str) or not re.fullmatch(
            r"[a-zA-Z0-9_-]{16,80}", user_id
        ):
            self._send_json(400, {"error": "The local reader ID is invalid."})
            return

        comment = None
        if action == "vote":
            vote = payload.get("vote")
            if type(vote) is not int or vote not in (-1, 0, 1):
                self._send_json(400, {"error": "Vote must be -1, 0, or 1."})
                return
        elif action == "comment":
            author = payload.get("author", "Local reader")
            body = payload.get("body")
            if not isinstance(author, str) or not isinstance(body, str):
                self._send_json(400, {"error": "A comment needs a name and text."})
                return
            author = author.strip() or "Local reader"
            body = body.strip()
            if len(author) > 64 or not body or len(body) > MAX_COMMUNITY_COMMENT_LENGTH:
                self._send_json(400, {"error": "Comment text must be 1–2000 characters and names at most 64."})
                return
            comment = {
                "id": uuid.uuid4().hex,
                "author": author,
                "body": body,
                "createdAt": datetime.datetime.now(datetime.timezone.utc).isoformat(
                    timespec="seconds"
                ),
            }
        else:
            self._send_json(400, {"error": "Action must be vote or comment."})
            return

        try:
            with COMMUNITY_STORE_LOCK:
                data = self._read_community_data()
                post_data = data["posts"].setdefault(
                    slug, {"votes": {}, "comments": []}
                )
                if not isinstance(post_data, dict):
                    post_data = {"votes": {}, "comments": []}
                    data["posts"][slug] = post_data
                votes = post_data.setdefault("votes", {})
                comments = post_data.setdefault("comments", [])
                if not isinstance(votes, dict) or not isinstance(comments, list):
                    raise ValueError("Invalid local discussion record.")
                if action == "vote":
                    if vote == 0:
                        votes.pop(user_id, None)
                    else:
                        votes[user_id] = vote
                else:
                    if len(comments) >= MAX_COMMUNITY_COMMENTS_PER_POST:
                        self._send_json(409, {"error": "This post has reached its local comment limit."})
                        return
                    comments.insert(0, comment)
                self._write_community_data(data)
                summary = self._community_summary(data, slug, user_id)
        except (OSError, ValueError, json.JSONDecodeError):
            self._send_json(500, {"error": "Local discussion data could not be saved."})
            return

        response = {"community": summary}
        if comment:
            response["comment"] = comment
        self._send_json(200, response)

    @staticmethod
    def _write_community_data(data):
        COMMUNITY_DATA_PATH.parent.mkdir(parents=True, exist_ok=True)
        temporary_path = None
        try:
            descriptor, temporary_path = tempfile.mkstemp(
                prefix="documentation-community.",
                dir=str(COMMUNITY_DATA_PATH.parent),
            )
            with os.fdopen(descriptor, "w", encoding="utf-8") as output:
                json.dump(data, output, ensure_ascii=False, separators=(",", ":"))
                output.write("\n")
                output.flush()
                os.fsync(output.fileno())
            os.replace(temporary_path, COMMUNITY_DATA_PATH)
            temporary_path = None
        finally:
            if temporary_path is not None:
                try:
                    os.unlink(temporary_path)
                except OSError:
                    pass

    def _send_project_stats(self):
        core_files = [
            path
            for path in CORE_ROOT.rglob("*.mon")
            if path.is_file() and not path.is_symlink()
        ]
        core_lines = 0
        for path in core_files:
            try:
                core_lines += len(path.read_bytes().splitlines())
            except OSError:
                continue
        self._send_json(
            200,
            {
                "coreFiles": len(core_files),
                "coreLines": core_lines,
                "coreDefinitions": len(core_symbols(CORE_ROOT)),
            },
        )

    def _send_compiler_status(self):
        locations = discover_monad_locations()
        self._send_json(
            200,
            {
                "available": bool(locations),
                "locations": locations,
                "checked": [
                    "PATH",
                    "BINDIR",
                    "PREFIX/bin",
                    "checkout build/bin",
                    "checkout local/bin",
                    "~/.local/bin",
                ],
            },
        )

    @classmethod
    def _is_excluded_project_path(cls, project_path, is_directory=False):
        parts = project_path.parts
        if not parts:
            return True

        directory_parts = parts if is_directory else parts[:-1]
        if any(
            part in EXCLUDED_DIRECTORIES
            or part.startswith("build-")
            or (part.startswith(".") and part != ".github")
            for part in directory_parts
        ):
            return True

        filename = parts[-1]
        if filename.startswith(".") and filename not in VISIBLE_HIDDEN_FILES:
            return True
        if parts[0] == "core" and Path(filename).suffix.lower() == ".json":
            return True
        return False

    @staticmethod
    def _is_text_bytes(content):
        if b"\0" in content:
            return False
        try:
            content.decode("utf-8")
        except UnicodeDecodeError:
            return False
        return True

    @staticmethod
    def _public_file_url(project_path):
        return "/" + "/".join(quote(part) for part in project_path.parts)

    def _project_path(self, raw_path, allow_directory=False):
        if not isinstance(raw_path, str) or not raw_path or "\\" in raw_path:
            raise ValueError("A relative project path is required.")

        relative_path = Path(raw_path)
        if relative_path.is_absolute() or ".." in relative_path.parts:
            raise ValueError("Project paths must stay inside the repository.")

        try:
            resolved = (REPOSITORY_ROOT / relative_path).resolve(strict=True)
            project_path = resolved.relative_to(REPOSITORY_ROOT)
        except (OSError, ValueError):
            raise ValueError("Project file not found inside the repository.") from None

        if (
            self._is_excluded_project_path(project_path, resolved.is_dir())
            or not (resolved.is_file() or (allow_directory and resolved.is_dir()))
        ):
            raise ValueError("That file is outside the browsable project files.")

        return resolved, project_path

    def _source_path(self, raw_path, for_save=False):
        resolved, project_path = self._project_path(raw_path)
        if for_save:
            # Read-only links may be browsed, but edits must never replace the
            # destination of a symlink (including symlinked parent folders).
            requested = Path(raw_path)
            current = REPOSITORY_ROOT
            for part in requested.parts:
                current = current / part
                if current.is_symlink():
                    raise ValueError("Symlinked project paths are read-only.")
            suffix = project_path.suffix.lower()
            if suffix in KNOWN_BINARY_SUFFIXES or suffix in MEDIA_SUFFIXES:
                raise ValueError("Binary and media files are read-only.")
            if resolved.stat().st_size > MAX_SOURCE_BYTES:
                raise OverflowError("Text file exceeds the 4 MiB editor limit.")
        return resolved, project_path.as_posix()

    def _redirect_project_text(self, request_path):
        if not request_path.startswith("/") or request_path.startswith(
            "/documentation/reference/mark/"
        ):
            return False

        if Path(request_path).suffix.lower() == ".html":
            return False

        project_name = request_path.lstrip("/")
        suffix = Path(project_name).suffix.lower()
        if suffix in MEDIA_SUFFIXES:
            return False
        if suffix not in READER_SUFFIXES:
            return False
        try:
            source_path, project_path = self._project_path(project_name)
        except ValueError:
            return False
        if (
            project_path.parts[0] == "documentation"
            and len(project_path.parts) > 1
            and project_path.suffix.lower() in {".css", ".js", ".svg"}
        ):
            return False
        if not source_path.is_file() or source_path.stat().st_size > MAX_SOURCE_BYTES:
            return False

        mode = "read" if suffix in DOCUMENT_SUFFIXES else "edit"
        query = urlencode({"path": project_path.as_posix(), "mode": mode})
        self.send_response(302)
        self.send_header("Location", f"/documentation/editor.html?{query}")
        self.end_headers()
        return True

    def _redirect_manual_page(self, request_path, query_string):
        if parse_qs(query_string).get("__manual_raw") == ["1"]:
            return False
        if not request_path.startswith(MARK_MANUAL_URL_PREFIX):
            return False
        prefix = MARK_MANUAL_URL_PREFIX
        manual_path = request_path[len(prefix):].strip("/")
        if not manual_path:
            manual_path = "index.html"
        elif not Path(manual_path).suffix:
            manual_path = f"{manual_path}/index.html"
        if Path(manual_path).suffix.lower() != ".html":
            return False

        relative_path = Path(manual_path)
        if relative_path.is_absolute() or ".." in relative_path.parts or "\\" in manual_path:
            return False
        try:
            source_path = reader_document_path(MARK_MANUAL_ROOT, MANUAL_STARTER_ROOT, relative_path.as_posix())
            if source_path is None:
                raise OSError("Missing manual chapter")
        except (OSError, ValueError):
            return False
        if not source_path.is_file():
            return False

        query = urlencode({"manual": f"mark/{manual_path}"})
        self.send_response(302)
        self.send_header("Location", f"/documentation/reader.html?{query}")
        self.end_headers()
        return True

    def _serve_manual_document(self, request_path, query_string):
        if parse_qs(query_string).get("__manual_raw") != ["1"]:
            return False
        if not request_path.startswith(MARK_MANUAL_URL_PREFIX):
            return False
        prefix = MARK_MANUAL_URL_PREFIX
        manual_path = request_path[len(prefix):].strip("/")
        relative_path = Path(manual_path)
        suffix = relative_path.suffix.lower()
        if (
            not manual_path
            or suffix not in {".html", ".svg", ".png", ".jpg", ".jpeg", ".gif", ".webp", ".woff", ".woff2"}
            or relative_path.is_absolute()
            or ".." in relative_path.parts
            or "\\" in manual_path
        ):
            self.send_error(404)
            return True

        try:
            source_path = reader_document_path(MARK_MANUAL_ROOT, MANUAL_STARTER_ROOT, relative_path.as_posix())
            if source_path is None:
                raise OSError("Missing manual chapter")
            if not source_path.is_file() or source_path.stat().st_size > 8 * 1024 * 1024:
                raise OSError("Invalid manual resource")
            body = source_path.read_bytes()
        except (OSError, ValueError):
            self.send_error(404)
            return True

        self.send_response(200)
        content_type = {".html": "text/html; charset=utf-8", ".svg": "image/svg+xml",
                        ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
                        ".gif": "image/gif", ".webp": "image/webp", ".woff": "font/woff",
                        ".woff2": "font/woff2"}[suffix]
        self.send_header("Content-Type", content_type)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)
        return True

    def _send_source_files(self):
        files = []
        metadata = {}
        for current_root, directory_names, filenames in os.walk(REPOSITORY_ROOT, topdown=True):
            current_path = Path(current_root)
            try:
                relative_directory = current_path.relative_to(REPOSITORY_ROOT)
            except ValueError:
                directory_names[:] = []
                continue

            directory_names[:] = sorted(
                name
                for name in directory_names
                if not self._is_excluded_project_path(relative_directory / name, is_directory=True)
            )

            for filename in filenames:
                candidate = relative_directory / filename
                if self._is_excluded_project_path(candidate):
                    continue
                try:
                    resolved = (REPOSITORY_ROOT / candidate).resolve(strict=True)
                    project_path = resolved.relative_to(REPOSITORY_ROOT)
                except (OSError, ValueError):
                    continue
                if not resolved.is_file() or self._is_excluded_project_path(project_path):
                    continue
                project_name = project_path.as_posix()
                file_stat = resolved.stat()
                suffix = project_path.suffix.lower()
                if suffix in MEDIA_SUFFIXES:
                    kind = "media"
                elif suffix in KNOWN_BINARY_SUFFIXES:
                    kind = "binary"
                elif file_stat.st_size > MAX_SOURCE_BYTES:
                    kind = "large"
                else:
                    kind = "text"
                files.append(project_name)
                metadata[project_name] = {
                    "path": project_name,
                    "kind": kind,
                    "suffix": suffix,
                    "size": file_stat.st_size,
                    "modified": file_stat.st_mtime,
                }

        self._send_json(
            200,
            {
                "files": sorted(set(files)),
                "entries": sorted(metadata.values(), key=lambda entry: entry["path"]),
            },
        )

    def _send_working_tree_changes(self):
        tracked, error = self._run_git(
            [
                "diff",
                "--no-ext-diff",
                "--no-textconv",
                "--no-renames",
                "--numstat",
                "-z",
                "HEAD",
                "--",
            ]
        )
        if tracked is None or tracked.returncode != 0:
            detail = error or (tracked.stderr.strip() if tracked else "Git did not return a result.")
            self._send_json(503, {"error": f"Git change summary is unavailable: {detail}"})
            return

        changes = {}
        for record in tracked.stdout.split("\0"):
            if not record:
                continue
            fields = record.split("\t", 2)
            if len(fields) != 3:
                continue
            added_text, removed_text, raw_path = fields
            relative_path = Path(raw_path)
            if (
                relative_path.is_absolute()
                or ".." in relative_path.parts
                or self._is_excluded_project_path(relative_path)
            ):
                continue
            candidate = REPOSITORY_ROOT / relative_path
            exists = candidate.is_file()
            if exists:
                try:
                    candidate.resolve(strict=True).relative_to(REPOSITORY_ROOT)
                except (OSError, ValueError):
                    continue
            binary = added_text == "-" or removed_text == "-"
            project_name = relative_path.as_posix()
            changes[project_name] = {
                "path": project_name,
                "status": "modified" if exists else "deleted",
                "added": None if binary else int(added_text),
                "removed": None if binary else int(removed_text),
                "binary": binary,
            }

        untracked, error = self._run_git(
            ["ls-files", "--others", "--exclude-standard", "-z"]
        )
        if untracked is None or untracked.returncode != 0:
            detail = error or (untracked.stderr.strip() if untracked else "Git did not return a result.")
            self._send_json(503, {"error": f"Git untracked-file list is unavailable: {detail}"})
            return

        for raw_path in untracked.stdout.split("\0"):
            if not raw_path:
                continue
            try:
                resolved, project_path = self._project_path(raw_path)
                project_name = project_path.as_posix()
                if project_name in changes:
                    continue
                if resolved.stat().st_size > MAX_SOURCE_BYTES:
                    changes[project_name] = {
                        "path": project_name,
                        "status": "untracked",
                        "added": None,
                        "removed": None,
                        "binary": False,
                        "large": True,
                    }
                    continue
                content = resolved.read_bytes()
            except (OSError, ValueError):
                continue

            binary = (
                project_path.suffix.lower() in KNOWN_BINARY_SUFFIXES
                or not self._is_text_bytes(content)
            )
            changes[project_name] = {
                "path": project_name,
                "status": "untracked",
                "added": None if binary else len(content.decode("utf-8").splitlines()),
                "removed": None if binary else 0,
                "binary": binary,
            }

        self._send_json(
            200,
            {
                "baseline": "HEAD",
                "changes": sorted(changes.values(), key=lambda entry: entry["path"]),
            },
        )

    def _send_source_file(self):
        query = parse_qs(urlsplit(self.path).query)
        raw_path = query.get("path", [""])[0]
        try:
            source_path, relative_path = self._project_path(raw_path)
            project_path = relative_path.as_posix()
            source_stat = source_path.stat()
            file_size = source_stat.st_size
            mime_type = mimetypes.guess_type(project_path)[0] or "application/octet-stream"
            file_url = self._public_file_url(relative_path)
            suffix = relative_path.suffix.lower()
            if suffix in MEDIA_SUFFIXES:
                self._send_json(
                    200,
                    {
                        "kind": "media",
                        "path": project_path,
                        "mime": mime_type,
                        "size": file_size,
                        "modified": source_stat.st_mtime,
                        "url": file_url,
                        "editable": False,
                    },
                )
                return
            if suffix in KNOWN_BINARY_SUFFIXES:
                self._send_json(
                    200,
                    {
                        "kind": "media" if suffix in MEDIA_SUFFIXES else "binary",
                        "path": project_path,
                        "mime": mime_type,
                        "size": file_size,
                        "modified": source_stat.st_mtime,
                        "url": file_url,
                        "editable": False,
                    },
                )
                return
            if file_size > MAX_SOURCE_BYTES:
                self._send_json(
                    200,
                    {
                        "kind": "large",
                        "path": project_path,
                        "mime": mime_type,
                        "size": file_size,
                        "modified": source_stat.st_mtime,
                        "url": file_url,
                        "editable": False,
                    },
                )
                return
            content = source_path.read_bytes()
            if not self._is_text_bytes(content):
                self._send_json(
                    200,
                    {
                        "kind": "media" if relative_path.suffix.lower() in MEDIA_SUFFIXES else "binary",
                        "path": project_path,
                        "mime": mime_type,
                        "size": file_size,
                        "modified": source_stat.st_mtime,
                        "url": file_url,
                        "editable": False,
                    },
                )
                return
            text = content.decode("utf-8")
        except OverflowError as error:
            self._send_json(413, {"error": str(error)})
            return
        except (OSError, UnicodeDecodeError, ValueError) as error:
            self._send_json(404, {"error": str(error)})
            return

        self._send_json(
            200,
            {
                "kind": "text",
                "path": project_path,
                "content": text,
                "size": file_size,
                "modified": source_stat.st_mtime,
                "lines": len(text.splitlines()),
                "sha256": hashlib.sha256(content).hexdigest(),
                "editable": True,
            },
        )

    def _archive_file(self, raw_path):
        archive_path, project_path = self._project_path(raw_path)
        normalized_path = project_path.as_posix()
        if not normalized_path.lower().endswith(ARCHIVE_SUFFIXES):
            raise ValueError(
                "Choose a .tar, .tar.gz, .tgz, .tar.bz2, .tbz, .tbz2, .tar.xz, or .txz archive."
            )
        if archive_path.stat().st_size > MAX_ARCHIVE_BYTES:
            raise OverflowError("Tar archives are limited to 512 MiB.")
        return archive_path, normalized_path

    @staticmethod
    def _archive_entry_type(member):
        if member.isdir():
            return "directory"
        if member.isreg():
            return "file"
        if member.issym():
            return "symbolic-link"
        if member.islnk():
            return "hard-link"
        if member.isfifo():
            return "fifo"
        if member.ischr():
            return "character-device"
        if member.isblk():
            return "block-device"
        return "special"

    @classmethod
    def _archive_entry(cls, index, member):
        return {
            "index": index,
            "name": member.name,
            "type": cls._archive_entry_type(member),
            "size": member.size if member.isreg() else 0,
            "mtime": member.mtime,
            "mode": member.mode,
            "uid": member.uid,
            "gid": member.gid,
            "user": member.uname,
            "group": member.gname,
            "link": member.linkname if member.issym() or member.islnk() else "",
        }

    def _send_archive_catalog(self, raw_query):
        raw_path = parse_qs(raw_query).get("path", [""])[0]
        try:
            archive_path, project_path = self._archive_file(raw_path)
            entries = []
            files = directories = links = total_size = 0
            truncated = False
            with tarfile.open(archive_path, mode="r:*") as archive:
                for index, member in enumerate(archive):
                    if index == MAX_ARCHIVE_MEMBERS:
                        truncated = True
                        break
                    entry = self._archive_entry(index, member)
                    entries.append(entry)
                    if entry["type"] == "file":
                        files += 1
                        total_size += entry["size"]
                    elif entry["type"] == "directory":
                        directories += 1
                    elif entry["type"] in {"symbolic-link", "hard-link"}:
                        links += 1
        except OverflowError as error:
            self._send_json(413, {"error": str(error)})
            return
        except ValueError as error:
            self._send_json(404, {"error": str(error)})
            return
        except (tarfile.TarError, OSError, EOFError) as error:
            self._send_json(422, {"error": f"Could not read this tar archive: {error}"})
            return

        self._send_json(
            200,
            {
                "path": project_path,
                "archiveSize": archive_path.stat().st_size,
                "files": files,
                "directories": directories,
                "links": links,
                "totalUncompressedSize": total_size,
                "entries": entries,
                "memberLimit": MAX_ARCHIVE_MEMBERS,
                "truncated": truncated,
            },
        )

    def _send_archive_member(self, raw_query):
        parameters = parse_qs(raw_query)
        raw_path = parameters.get("path", [""])[0]
        raw_index = parameters.get("index", [""])[0]
        if not re.fullmatch(r"[0-9]{1,8}", raw_index):
            self._send_json(400, {"error": "A non-negative archive member index is required."})
            return
        index = int(raw_index)
        if index >= MAX_ARCHIVE_MEMBERS:
            self._send_json(400, {"error": f"Member index must be below {MAX_ARCHIVE_MEMBERS}."})
            return

        try:
            archive_path, project_path = self._archive_file(raw_path)
            with tarfile.open(archive_path, mode="r:*") as archive:
                member = None
                for position, candidate in enumerate(archive):
                    if position == index:
                        member = candidate
                        break
                if member is None:
                    self._send_json(404, {"error": "Archive member index was not found."})
                    return
                if not member.isreg():
                    self._send_json(
                        415,
                        {"error": "Only regular archive files can be previewed or downloaded."},
                    )
                    return
                if member.size < 0 or member.size > MAX_ARCHIVE_MEMBER_BYTES:
                    self._send_json(413, {"error": "Archive members are limited to 512 MiB."})
                    return
                member_file = archive.extractfile(member)
                if member_file is None:
                    self._send_json(415, {"error": "This archive entry has no regular file data."})
                    return
                with member_file:
                    if parameters.get("download") == ["1"]:
                        filename = member.name.replace("\\", "/").rsplit("/", 1)[-1]
                        filename = filename or "archive-member"
                        self.send_response(200)
                        self.send_header("Content-Type", "application/octet-stream")
                        self.send_header(
                            "Content-Disposition",
                            f"attachment; filename=\"archive-member\"; filename*=UTF-8''{quote(filename, safe='')}",
                        )
                        self.send_header("Content-Length", str(member.size))
                        self.send_header("Cache-Control", "no-store")
                        self.send_header("X-Content-Type-Options", "nosniff")
                        self.end_headers()
                        remaining = member.size
                        while remaining:
                            chunk = member_file.read(min(128 * 1024, remaining))
                            if not chunk:
                                break
                            self.wfile.write(chunk)
                            remaining -= len(chunk)
                        return

                    if member.size > MAX_ARCHIVE_PREVIEW_BYTES:
                        self._send_json(
                            413,
                            {"error": "Archive members over 4 MiB cannot be previewed; download the member instead."},
                        )
                        return
                    content_bytes = member_file.read(MAX_ARCHIVE_PREVIEW_BYTES + 1)
                    if len(content_bytes) != member.size:
                        self._send_json(422, {"error": "Could not read the complete archive member."})
                        return
        except OverflowError as error:
            self._send_json(413, {"error": str(error)})
            return
        except ValueError as error:
            self._send_json(404, {"error": str(error)})
            return
        except (tarfile.TarError, OSError, EOFError) as error:
            self._send_json(422, {"error": f"Could not read this tar archive: {error}"})
            return

        try:
            content = content_bytes.decode("utf-8")
            kind = "binary" if "\0" in content else "text"
        except UnicodeDecodeError:
            content = None
            kind = "binary"
        self._send_json(
            200,
            {
                "kind": kind,
                "path": project_path,
                "name": member.name,
                "size": member.size,
                "mtime": member.mtime,
                "mode": member.mode,
                "user": member.uname,
                "group": member.gname,
                "content": content,
            },
        )

    def _is_same_origin_editor_request(self):
        host = f"127.0.0.1:{self.server.server_port}"
        return self.headers.get("Host") == host and self.headers.get("Origin") == f"http://{host}"

    def _read_editor_payload(self, maximum_bytes):
        content_type = self.headers.get("Content-Type", "").split(";", 1)[0].strip().lower()
        if content_type != "application/json":
            self._send_json(415, {"error": "Expected an application/json editor request."})
            return None
        try:
            content_length = int(self.headers.get("Content-Length", ""))
        except ValueError:
            self._send_json(411, {"error": "Content-Length is required."})
            return None
        if content_length < 0 or content_length > maximum_bytes:
            self._send_json(413, {"error": "Editor request exceeds the source size limit."})
            return None
        try:
            payload = json.loads(self.rfile.read(content_length))
        except (json.JSONDecodeError, UnicodeDecodeError):
            self._send_json(400, {"error": "Editor request must contain valid UTF-8 JSON."})
            return None
        if not isinstance(payload, dict):
            self._send_json(400, {"error": "Editor request must be a JSON object."})
            return None
        return payload

    def _send_text_diff(self):
        if not self._is_same_origin_editor_request():
            self._send_json(403, {"error": "Diff requests must come from the local documentation site."})
            return
        payload = self._read_editor_payload(MAX_SOURCE_BYTES * 4 + 64 * 1024)
        if payload is None:
            return
        original = payload.get("original")
        current = payload.get("current")
        if not isinstance(original, str) or not isinstance(current, str):
            self._send_json(400, {"error": "Diff requests require original and current source strings."})
            return
        try:
            original_bytes = original.encode("utf-8")
            current_bytes = current.encode("utf-8")
        except UnicodeEncodeError:
            self._send_json(400, {"error": "Source text must contain valid Unicode."})
            return
        if len(original_bytes) > MAX_SOURCE_BYTES or len(current_bytes) > MAX_SOURCE_BYTES:
            self._send_json(413, {"error": "Source text exceeds the 4 MiB editor limit."})
            return
        try:
            _, project_path = self._source_path(payload.get("path"))
        except (OSError, ValueError) as error:
            self._send_json(404, {"error": str(error)})
            return

        suffix = Path(project_path).suffix or ".txt"
        try:
            with tempfile.TemporaryDirectory(prefix="monad-editor-diff-") as temporary:
                before_path = Path(temporary) / f"before{suffix}"
                after_path = Path(temporary) / f"after{suffix}"
                before_path.write_bytes(original_bytes)
                after_path.write_bytes(current_bytes)
                result, error = self._run_git(
                    [
                        "diff",
                        "--no-ext-diff",
                        "--no-textconv",
                        "--no-index",
                        "--numstat",
                        "--",
                        str(before_path),
                        str(after_path),
                    ],
                    timeout=20,
                )
        except OSError as error:
            self._send_json(500, {"error": f"Could not prepare source diff: {error}"})
            return
        if result is None or result.returncode not in {0, 1}:
            self._send_json(503, {"error": f"Source diff is unavailable: {error or result.stderr.strip()}"})
            return

        output = result.stdout.strip()
        if not output:
            added = removed = 0
            binary = False
        else:
            fields = output.split("\t", 2)
            if len(fields) != 3:
                self._send_json(503, {"error": "Git returned an unreadable source diff."})
                return
            binary = fields[0] == "-" or fields[1] == "-"
            added = None if binary else int(fields[0])
            removed = None if binary else int(fields[1])
        self._send_json(
            200,
            {
                "path": project_path,
                "baseline": "opened source",
                "added": added,
                "removed": removed,
                "binary": binary,
            },
        )

    def _format_source(self):
        if not self._is_same_origin_editor_request():
            self._send_json(403, {"error": "Format requests must come from the local documentation site."})
            return
        payload = self._read_editor_payload(MAX_SOURCE_BYTES * 2 + 64 * 1024)
        if payload is None:
            return
        content = payload.get("content")
        if not isinstance(content, str):
            self._send_json(400, {"error": "Format requests require a source content string."})
            return
        try:
            content_bytes = content.encode("utf-8")
        except UnicodeEncodeError:
            self._send_json(400, {"error": "Source text must contain valid Unicode."})
            return
        if len(content_bytes) > MAX_SOURCE_BYTES:
            self._send_json(413, {"error": "Source file exceeds the 4 MiB editor limit."})
            return
        try:
            _, project_path = self._source_path(payload.get("path"))
        except (OSError, ValueError) as error:
            self._send_json(404, {"error": str(error)})
            return
        if Path(project_path).suffix.lower() != ".mon":
            self._send_json(415, {"error": "The Monad formatter accepts .mon source files only."})
            return
        if not MONAD_BINARY.is_file():
            self._send_json(503, {"error": "Build build/bin/monad to use source formatting."})
            return

        try:
            with tempfile.TemporaryDirectory(prefix="monad-editor-format-") as temporary:
                source_path = Path(temporary) / "source.mon"
                source_path.write_bytes(content_bytes)
                result = subprocess.run(
                    [
                        str(MONAD_BINARY),
                        "format",
                        "--control-flow=glyph",
                        "--docstrings=inline",
                        str(source_path),
                    ],
                    cwd=REPOSITORY_ROOT,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=30,
                    check=False,
                )
        except subprocess.TimeoutExpired:
            self._send_json(504, {"error": "Monad source formatting timed out."})
            return
        except OSError as error:
            self._send_json(503, {"error": f"Could not run the Monad formatter: {error}"})
            return
        if result.returncode != 0:
            self._send_json(
                422,
                {"error": result.stderr.strip() or "The Monad formatter rejected this source file."},
            )
            return
        self._send_json(
            200,
            {"path": project_path, "content": result.stdout, "changed": result.stdout != content},
        )

    def _save_source_file(self):
        if not self._is_same_origin_editor_request():
            self._send_json(403, {"error": "Save requests must come from the local documentation site."})
            return

        payload = self._read_editor_payload(MAX_SOURCE_BYTES * 2 + 64 * 1024)
        if payload is None:
            return
        if not isinstance(payload.get("content"), str):
            self._send_json(400, {"error": "Save request requires a string content field."})
            return

        try:
            source_path, project_path = self._source_path(payload.get("path"), for_save=True)
            receipt = save_source(
                source_path,
                payload.get("sha256"),
                payload["content"],
                MAX_SOURCE_BYTES,
            )
        except SourceConflict as error:
            self._send_json(409, {"error": str(error), "sha256": error.latest_hash})
            return
        except SourceNotText as error:
            self._send_json(415, {"error": str(error)})
            return
        except SourceTransactionError as error:
            self._send_json(413 if "size limit" in str(error) else 400, {"error": str(error)})
            return
        except OverflowError as error:
            self._send_json(413, {"error": str(error)})
            return
        except ValueError as error:
            self._send_json(404, {"error": str(error)})
            return
        except OSError as error:
            self._send_json(500, {"error": f"Could not save the source file: {error}"})
            return

        self._send_json(200, receipt.public(project_path))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8000, help="HTTP port (default: 8000)")
    args = parser.parse_args()

    if (REPOSITORY_ROOT / "mark" / "Makefile").is_file():
        build = subprocess.run(
            ["make", "-C", str(REPOSITORY_ROOT / "mark"), "docs"],
            cwd=str(REPOSITORY_ROOT),
            check=False,
        )
        if build.returncode != 0:
            raise SystemExit(build.returncode)
    else:
        # A documentation-only archive still serves its standalone pages and
        # GNU Info manuals.  Never pretend the Mark manual was generated.
        print("Mark source/build absent: authored Monad manual unavailable; "
              "GNU Info and other documentation pages remain available.", flush=True)

    server = ThreadingHTTPServer(("127.0.0.1", args.port), DocumentationHandler)
    print(f"Monad documentation: http://127.0.0.1:{args.port}/", flush=True)
    print("Press Ctrl+C to stop the local server.", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping documentation server.", flush=True)
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
