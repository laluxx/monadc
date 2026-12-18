#!/usr/bin/env python3
"""Offline Wikipedia ingestion, indexed search and article retrieval for Monad.

No runtime Wikipedia requests.  Feed genuine Wikimedia pages-articles XML dumps
(.xml, .bz2, .gz, .xz) to ``import``.  The resulting SQLite database lives
outside the public documentation directory.  FTS5 supplies local full-text
search, with title-first ranking and redirects.  See wiki-integration.org.
"""

from __future__ import annotations

import argparse
import bz2
import gzip
import json
import lzma
import os
import re
import sqlite3
import tempfile
import unicodedata
import urllib.parse
import xml.etree.ElementTree as ET
from contextlib import contextmanager
from pathlib import Path

try:
    from .wiki_wikitext import project
except ImportError:
    from wiki_wikitext import project

SCHEMA_VERSION = 1
MAX_QUERY_LENGTH = 180
MAX_TITLE_LENGTH = 512
MAX_XML_ARTICLE_CHARS = 2_000_000
MAX_RESULT_COUNT = 50
LICENSE_URL = "https://creativecommons.org/licenses/by-sa/4.0/"
WIKIMEDIA_DUMP_URL = "https://dumps.wikimedia.org/"


class WikiError(ValueError):
    """Safe API-level error for an invalid query or missing article."""


def key(title: str) -> str:
    return unicodedata.normalize("NFKC", title.replace("_", " ")).strip().casefold()


def validate_title(title: str) -> str:
    title = " ".join(str(title).replace("_", " ").split())
    if not title or len(title) > MAX_TITLE_LENGTH or any(ord(c) < 32 for c in title):
        raise WikiError("Wikipedia article title is invalid or too long.")
    return title


def default_database(root: Path) -> Path:
    configured = os.environ.get("MONAD_WIKI_DB")
    if configured:
        return Path(configured).expanduser().resolve()
    data_home = Path(os.environ.get("XDG_DATA_HOME", str(Path.home() / ".local" / "share")))
    return data_home.expanduser().resolve() / "monad" / "wiki" / "wikipedia.sqlite3"


def _wiki_url(language: str, title: str) -> str:
    return f"https://{language}.wikipedia.org/wiki/{urllib.parse.quote(title.replace(' ', '_'), safe='')}"


@contextmanager
def _open_database(database: Path):
    if not database.is_file():
        yield None
        return
    conn = None
    try:
        # Read-only connections avoid opening a writer on each HTTP request.
        conn = sqlite3.connect(database.as_uri() + "?mode=ro", uri=True, timeout=3)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA query_only = ON")
        yield conn
    except sqlite3.DatabaseError as error:
        raise WikiError(f"The local Wikipedia index is unavailable: {error}") from error
    finally:
        if conn is not None:
            conn.close()


def _metadata(conn: sqlite3.Connection) -> dict[str, str]:
    return dict(conn.execute("SELECT name, value FROM metadata"))


def status(database: Path) -> dict:
    with _open_database(database) as conn:
        if conn is None:
            return {"ready": False, "articles": 0, "redirects": 0,
                    "language": None, "snapshot": None, "license": LICENSE_URL,
                    "message": "Import a Wikimedia pages-articles XML dump to enable offline Wikipedia."}
        metadata = _metadata(conn)
        if int(metadata.get("schema", "0")) != SCHEMA_VERSION:
            raise WikiError("Wikipedia database schema is incompatible; re-import the dump.")
        return {"ready": True, "articles": int(metadata.get("articles", "0")),
                "redirects": int(metadata.get("redirects", "0")),
                "language": metadata.get("language"), "snapshot": metadata.get("snapshot"),
                "license": LICENSE_URL, "source": metadata.get("source"),
                "truncated": int(metadata.get("truncated", "0")),
                "projection": "Plain-text extract; templates, images and transclusions are not rendered."}


def _query_tokens(query: str) -> list[str]:
    return re.findall(r"\w+", unicodedata.normalize("NFKC", query), re.UNICODE)[:12]


def search(database: Path, query: str, *, limit: int = 15) -> dict:
    query = " ".join(str(query).split())
    if not query or len(query) > MAX_QUERY_LENGTH or "\0" in query:
        raise WikiError("Search term must contain 1–180 characters.")
    if not isinstance(limit, int) or not 1 <= limit <= MAX_RESULT_COUNT:
        raise WikiError("Search limit must be between 1 and 50.")
    with _open_database(database) as conn:
        if conn is None:
            return {"ready": False, "query": query, "results": []}
        results: list[dict] = []
        seen: set[int] = set()
        # Exact article or redirect first.  Allow "code" and mathematical
        # notation that the Unicode61 tokenizer may not index as words.
        exact = key(query)
        rows = conn.execute(
            "SELECT a.id, a.title, a.summary FROM articles a WHERE a.title_key = ? "
            "UNION SELECT a.id, a.title, a.summary FROM redirects r "
            "JOIN articles a ON a.title_key = r.target_key WHERE r.title_key = ? LIMIT 5",
            (exact, exact),
        )
        for row in rows:
            seen.add(row["id"])
            results.append(dict(row))
        # FTS5 MATCH is composed solely of quoted normalized tokens; user
        # input is never interpreted as a raw FTS expression.
        tokens = _query_tokens(query)
        if tokens:
            expression = " AND ".join('"' + token.replace('"', '""') + '"*' for token in tokens)
            try:
                matches = conn.execute(
                    "SELECT a.id, a.title, a.summary FROM articles_fts "
                    "JOIN articles a ON a.id = articles_fts.rowid "
                    "WHERE articles_fts MATCH ? "
                    "ORDER BY bm25(articles_fts, 14.0, 1.0) LIMIT ?",
                    (expression, min(limit * 4, 160)),
                )
                for row in matches:
                    if row["id"] not in seen:
                        seen.add(row["id"])
                        results.append(dict(row))
                        if len(results) >= limit:
                            break
            except sqlite3.OperationalError as error:
                raise WikiError("This SQLite build does not provide a compatible FTS5 index.") from error
        if len(results) < limit:
            # Redirect-prefix completion and title search also work for
            # punctuation-heavy mathematical terms, outside FTS tokenization.
            term = key(query).replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
            rows = conn.execute(
                "SELECT id, title, summary FROM articles WHERE title_key LIKE ? ESCAPE '\\' LIMIT ?",
                (term, limit),
            )
            for row in rows:
                if row["id"] not in seen:
                    seen.add(row["id"])
                    results.append(dict(row))
                    if len(results) >= limit:
                        break
        return {"ready": True, "query": query, "results": [
            {"title": item["title"], "summary": item["summary"]} for item in results[:limit]
        ]}


def article(database: Path, title: str) -> dict:
    title = validate_title(title)
    with _open_database(database) as conn:
        if conn is None:
            raise WikiError("Wikipedia has not been imported yet.")
        metadata = _metadata(conn)
        original_key = key(title)
        canonical = original_key
        visited: set[str] = set()
        for _ in range(16):
            if canonical in visited:
                raise WikiError("Wikipedia redirect loop detected.")
            visited.add(canonical)
            redirect = conn.execute("SELECT target_key FROM redirects WHERE title_key=?", (canonical,)).fetchone()
            if redirect is None:
                break
            canonical = redirect["target_key"]
        else:
            raise WikiError("Wikipedia redirect chain is too long.")
        row = conn.execute(
            "SELECT title, body, summary, sections, related, revision, timestamp, truncated "
            "FROM articles WHERE title_key = ?", (canonical,),
        ).fetchone()
        if row is None:
            raise WikiError(f"Article not present in the local dump: {title}")
        base = _wiki_url(metadata["language"], row["title"])
        return {"title": row["title"], "requested_title": title, "redirected": canonical != original_key,
                "body": row["body"], "summary": row["summary"],
                "sections": json.loads(row["sections"]), "related": json.loads(row["related"]),
                "revision": row["revision"], "timestamp": row["timestamp"],
                "truncated": bool(row["truncated"]), "language": metadata["language"],
                "snapshot": metadata.get("snapshot"), "source_url": base,
                "history_url": base + "?action=history", "license_url": LICENSE_URL,
                "attribution": "Wikipedia contributors · CC BY-SA 4.0 · local plain-text projection"}


def _open_dump(path: Path):
    if not path.is_file():
        raise FileNotFoundError(path)
    if path.suffix == ".bz2":
        return bz2.open(path, "rb")
    if path.suffix == ".gz":
        return gzip.open(path, "rb")
    if path.suffix == ".xz":
        return lzma.open(path, "rb")
    if path.suffix == ".xml":
        return path.open("rb")
    raise WikiError("Expected a local Wikimedia .xml, .xml.bz2, .xml.gz, or .xml.xz dump.")


def _elem_text(parent: ET.Element, child: str) -> str:
    node = parent.find(f"{{*}}{child}")
    return "" if node is None or node.text is None else node.text


def _page(page: ET.Element) -> dict | None:
    if _elem_text(page, "ns") != "0":
        return None
    title = _elem_text(page, "title")
    if not title or len(title) > MAX_TITLE_LENGTH:
        return None
    revision = page.find("{*}revision")
    if revision is None:
        return None
    revision_text = revision.find(".//{*}text")
    wikitext = revision_text.text if revision_text is not None and revision_text.text else ""
    if not wikitext:
        return None
    redirect = page.find("{*}redirect")
    redirected = redirect.attrib.get("title", "") if redirect is not None else ""
    if not redirected:
        match = re.match(r"\s*#redirect\s*\[\[([^\]\n]+)\]\]", wikitext, re.I)
        if match:
            redirected = match.group(1).split("|", 1)[0]
    if redirected:
        return {"title": title, "redirect": redirected.split("#", 1)[0]}
    if len(wikitext) > MAX_XML_ARTICLE_CHARS:
        # Do not allow a single anomalously large revision to exhaust RAM.
        wikitext = wikitext[:MAX_XML_ARTICLE_CHARS]
    body, sections, related, truncated = project(wikitext)
    if not body:
        return None
    summary = re.sub(r"\s+", " ", body)[:260]
    return {"title": title, "body": body, "sections": json.dumps(sections, ensure_ascii=False),
            "related": json.dumps(related, ensure_ascii=False), "summary": summary,
            "revision": _elem_text(revision, "id"), "timestamp": _elem_text(revision, "timestamp"),
            "truncated": int(truncated)}


def _create_schema(conn: sqlite3.Connection) -> None:
    conn.executescript("""
        PRAGMA journal_mode=OFF;
        PRAGMA synchronous=OFF;
        PRAGMA temp_store=FILE;
        PRAGMA cache_size=-32768;
        CREATE TABLE metadata(name TEXT PRIMARY KEY, value TEXT NOT NULL);
        CREATE TABLE articles(
            id INTEGER PRIMARY KEY, title TEXT NOT NULL, title_key TEXT NOT NULL UNIQUE,
            body TEXT NOT NULL, summary TEXT NOT NULL, sections TEXT NOT NULL,
            related TEXT NOT NULL, revision TEXT, timestamp TEXT, truncated INTEGER NOT NULL
        );
        CREATE TABLE redirects(title_key TEXT PRIMARY KEY, target_key TEXT NOT NULL);
        CREATE UNIQUE INDEX articles_title_key ON articles(title_key);
        CREATE INDEX redirects_target ON redirects(target_key);
    """)


def import_dump(source: Path, database: Path, *, language: str = "en", limit: int = 0,
                snapshot: str = "") -> dict:
    """Stream a Wikimedia XML dump into an atomic replacement database.

    Zero ``limit`` means import every article.  Old DB remains intact if
    import fails.  Caller must ensure sufficient disk for the selected wiki.
    """
    source = Path(source).expanduser().resolve()
    database = Path(database).expanduser().resolve()
    if not re.fullmatch(r"[a-z]{2,12}(?:-[a-z]{2,12})?", language):
        raise WikiError("Language must be a Wikipedia language code (such as en or it).")
    if limit < 0:
        raise WikiError("Article limit cannot be negative.")
    if source == database:
        raise WikiError("The source dump and the database path must be different.")
    database.parent.mkdir(parents=True, exist_ok=True)
    fd, staged = tempfile.mkstemp(prefix=".wiki-import-", suffix=".sqlite3", dir=database.parent)
    os.close(fd)
    staging = Path(staged)
    conn = None
    count, redirects, truncated = 0, 0, 0
    try:
        conn = sqlite3.connect(staging)
        _create_schema(conn)
        with _open_dump(source) as stream:
            # ElementTree does not resolve external entities or load remote DTDs.
            iterator = ET.iterparse(stream, events=("start", "end"))
            _, root = next(iterator)
            for event, element in iterator:
                if event != "end" or element.tag.rsplit("}", 1)[-1] != "page":
                    continue
                item = _page(element)
                if item:
                    if "redirect" in item:
                        conn.execute("INSERT OR REPLACE INTO redirects VALUES (?, ?)",
                                     (key(item["title"]), key(item["redirect"])))
                        redirects += 1
                    else:
                        conn.execute(
                            "INSERT OR REPLACE INTO articles(title, title_key, body, summary, sections, related, revision, timestamp, truncated) "
                            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                            (item["title"], key(item["title"]), item["body"], item["summary"],
                             item["sections"], item["related"], item["revision"],
                             item["timestamp"], item["truncated"]),
                        )
                        count += 1
                        truncated += item["truncated"]
                root.clear()
                if limit and count >= limit:
                    break
                if count and count % 10000 == 0 and item:
                    conn.commit()
        conn.commit()
        # External-content FTS avoids duplicating article bodies in SQLite.
        conn.execute("CREATE VIRTUAL TABLE articles_fts USING fts5(title, body, content='articles', content_rowid='id', tokenize='unicode61 remove_diacritics 2')")
        conn.execute("INSERT INTO articles_fts(articles_fts) VALUES('rebuild')")
        metadata = {"schema": str(SCHEMA_VERSION), "language": language,
                    "snapshot": snapshot or source.name, "source": WIKIMEDIA_DUMP_URL,
                    "articles": str(count), "redirects": str(redirects), "truncated": str(truncated)}
        conn.executemany("INSERT INTO metadata VALUES(?,?)", metadata.items())
        conn.commit()
        conn.close()
        conn = None
        os.chmod(staging, 0o600)
        os.replace(staging, database)
        return status(database)
    finally:
        if conn is not None:
            conn.close()
        staging.unlink(missing_ok=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["import", "status"])
    parser.add_argument("dump", nargs="?", type=Path, help="Local pages-articles XML dump")
    parser.add_argument("--db", type=Path, default=default_database(Path(__file__).resolve().parent.parent))
    parser.add_argument("--language", default="en", help="Wikipedia language code, e.g. en, it")
    parser.add_argument("--limit", type=int, default=0, help="Import at most N articles (0 = all)")
    parser.add_argument("--snapshot", default="", help="Snapshot label to show readers")
    args = parser.parse_args(argv)
    if args.command == "import":
        if args.dump is None:
            parser.error("import needs the path to a local Wikimedia dump")
        result = import_dump(args.dump, args.db, language=args.language,
                             limit=args.limit, snapshot=args.snapshot)
    else:
        result = status(args.db)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
