"""Offline Wikipedia: importer correctness, search, metadata and failure isolation."""

from __future__ import annotations

import bz2
import gzip
import lzma
import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from documentation import wiki_backend as wiki
from documentation import wiki_wikitext


def make_dump():
    return '''<?xml version="1.0" encoding="utf-8"?>
<mediawiki xmlns="http://www.mediawiki.org/xml/export-0.11/" version="0.11" xml:lang="en">
<siteinfo><sitename>Wikipedia</sitename></siteinfo>
<page><title>Lambda calculus</title><ns>0</ns><id>7</id><revision><id>2022</id><timestamp>2026-10-01T12:00:00Z</timestamp>
<text xml:space="preserve">The ''' + "'''" + '''λ-calculus''' + "'''" + ''' is a mathematical theory with [[Function (mathematics)|functions]].
== Type theory ==
A λ-term can encode dependent types, with [[Typed lambda calculus|type systems]].
* [[Proof assistant]]
&lt;ref&gt;Citation should not appear.&lt;/ref&gt;
{{Infobox|name=discard me|nested={{deep|value}}}}
</text></revision></page>
<page><title>λ calculus</title><ns>0</ns><redirect title="Lambda calculus"/><revision><id>2001</id><text>#REDIRECT [[Lambda calculus]]</text></revision></page>
<page><title>Computational type theory</title><ns>0</ns><revision><id>111</id><timestamp>2026-09-30T00:00:00Z</timestamp><slots><slot role="main"><text>Foundational semantics of a typed programming language.</text></slot></slots></revision></page>
<page><title>Proof assistant</title><ns>0</ns><revision><id>105</id><timestamp>2026-09-28T00:00:00Z</timestamp><text>A proof assistant checks formal proofs and mathematics.</text></revision></page>
<page><title>Renamed theorem</title><ns>0</ns><revision><id>105</id><text>#REDIRECT [[Computational type theory]]</text></revision></page>
<page><title>Talk:Hidden</title><ns>1</ns><revision><id>13</id><text>Not indexed.</text></revision></page>
<page><title>HTML &lt;script&gt;alert(1)&lt;/script&gt;</title><ns>0</ns><revision><id>14</id><text>Wikitext &lt;script&gt;bad&lt;/script&gt; &lt;b&gt;bold&lt;/b&gt; [[Lambda calculus]].</text></revision></page>
</mediawiki>'''


class WikiImportTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.dump = self.root / "enwiki-pages-articles.xml"
        self.dump.write_text(make_dump(), encoding="utf-8")
        self.db = self.root / "local.sqlite3"
        self.report = wiki.import_dump(self.dump, self.db, language="en", snapshot="20261001")

    def test_index_state_is_local_and_has_no_filesystem_paths(self):
        self.assertEqual(self.report["articles"], 4)
        self.assertEqual(self.report["redirects"], 2)
        self.assertEqual(self.report["snapshot"], "20261001")
        self.assertEqual(self.report["license"], wiki.LICENSE_URL)
        self.assertNotIn(str(self.root), str(self.report))
        self.assertEqual(len(list(self.root.glob(".wiki-import-*"))), 0)
        self.assertEqual(self.db.stat().st_mode & 0o777, 0o600)

    def test_exact_title_ranked_first(self):
        results = wiki.search(self.db, "Proof assistant")
        self.assertEqual(results["results"][0]["title"], "Proof assistant")
        self.assertIn("assistant", results["results"][0]["summary"])

    def test_full_text_and_unicode_query(self):
        self.assertEqual(wiki.search(self.db, "mathematical")["results"][0]["title"], "Lambda calculus")
        self.assertEqual(wiki.search(self.db, "λ")["results"][0]["title"], "Lambda calculus")
        # FTS intentionally performs prefix lookup for word-at-point queries.
        self.assertTrue(wiki.search(self.db, "semantic")["results"])
        self.assertTrue(wiki.search(self.db, "semantics")["results"])

    def test_redirect_resolution_and_related_links(self):
        result = wiki.article(self.db, "λ_calculus")
        self.assertEqual(result["title"], "Lambda calculus")
        self.assertTrue(result["redirected"])
        self.assertEqual(result["revision"], "2022")
        self.assertEqual(result["timestamp"], "2026-10-01T12:00:00Z")
        self.assertEqual(result["sections"][0]["title"], "Type theory")
        self.assertEqual(result["sections"][0]["level"], 2)
        self.assertIn("Proof assistant", [item["title"] for item in result["related"]])
        self.assertNotIn("discard me", result["body"])
        self.assertNotIn("Citation should", result["body"])

    def test_licensed_source_and_contributor_history(self):
        result = wiki.article(self.db, "Lambda calculus")
        self.assertEqual(result["source_url"], "https://en.wikipedia.org/wiki/Lambda_calculus")
        self.assertEqual(result["history_url"], "https://en.wikipedia.org/wiki/Lambda_calculus?action=history")
        self.assertEqual(result["license_url"], wiki.LICENSE_URL)
        self.assertEqual(result["snapshot"], "20261001")
        self.assertIn("projection", result["attribution"])

    def test_wiki_text_is_never_served_as_trusted_html(self):
        record = wiki.article(self.db, "HTML <script>alert(1)</script>")
        self.assertIn("<script>bad</script>", record["body"])
        self.assertNotIn("<b>", record["body"])
        # Text is intentionally returned as JSON and must be rendered with DOM
        # textContent; this test ensures markup is not silently reinterpreted.
        self.assertTrue(record["body"].startswith("Wikitext"))

    def test_non_article_namespaces_are_omitted(self):
        with self.assertRaises(wiki.WikiError):
            wiki.article(self.db, "Talk:Hidden")
        self.assertFalse(any(x["title"].startswith("Talk:") for x in wiki.search(self.db, "Hidden")["results"]))

    def test_query_limits_and_injection_attempts(self):
        for invalid in ["", "  ", "x" * 181, "hello\x00there"]:
            with self.subTest(invalid=invalid), self.assertRaises(wiki.WikiError):
                wiki.search(self.db, invalid)
        for invalid in (0, -1, 51):
            with self.assertRaises(wiki.WikiError):
                wiki.search(self.db, "Lambda", limit=invalid)
        self.assertEqual(wiki.search(self.db, '" OR 1=1 --')["results"], [])
        self.assertEqual(wiki.search(self.db, "*) OR articles_fts MATCH *")["results"], [])
        for invalid in ("", "../etc/passwd\x00", "\n" + "stuff", "x" * 513):
            with self.assertRaises(wiki.WikiError):
                wiki.article(self.db, invalid)

    def test_absent_dump_database_reports_missing_without_network(self):
        missing = self.root / "missing.sqlite3"
        self.assertFalse(wiki.status(missing)["ready"])
        self.assertFalse(wiki.search(missing, "proof")["ready"])
        with self.assertRaises(wiki.WikiError):
            wiki.article(missing, "Proof assistant")

    def test_failed_import_preserves_existing_database(self):
        bad = self.root / "bad.xml"
        bad.write_text("<mediawiki><page><title>Broken", encoding="utf-8")
        with self.assertRaises(Exception):
            wiki.import_dump(bad, self.db)
        self.assertEqual(wiki.article(self.db, "Lambda calculus")["revision"], "2022")
        self.assertEqual(len(list(self.root.glob(".wiki-import-*"))), 0)

    def test_redirect_loop_never_hangs(self):
        with sqlite3.connect(self.db) as conn:
            conn.execute("INSERT INTO redirects VALUES('loop a','loop b')")
            conn.execute("INSERT INTO redirects VALUES('loop b','loop a')")
        with self.assertRaisesRegex(wiki.WikiError, "loop"):
            wiki.article(self.db, "loop a")

    def test_compressed_dumps_and_import_limit(self):
        content = self.dump.read_bytes()
        for extension, compressor in (("bz2", bz2.compress), ("gz", gzip.compress), ("xz", lzma.compress)):
            with self.subTest(extension=extension):
                target = self.root / ("test.xml." + extension)
                target.write_bytes(compressor(content))
                result = wiki.import_dump(target, self.root / ("test-" + extension + ".sqlite3"),
                                          language="it", limit=1)
                self.assertEqual(result["articles"], 1)
                self.assertEqual(result["language"], "it")

    def test_multistream_bzip2_concatenated_members(self):
        content = self.dump.read_bytes()
        # Wikimedia multistream files concatenate multiple bz2 streams.
        broken_first = content.replace(b"</mediawiki>", b"")
        # The raw stream remains a single coherent XML document even though
        # the compression stream changes in the middle.
        split = len(content) // 2
        compressed = bz2.compress(content[:split]) + bz2.compress(content[split:])
        path = self.root / "concatenated.xml.bz2"
        path.write_bytes(compressed)
        result = wiki.import_dump(path, self.root / "multi.sqlite3")
        self.assertEqual(result["articles"], 4)

    def test_missing_fts5_or_corrupted_db_is_reported(self):
        corrupted = self.root / "broken.sqlite3"
        corrupted.write_text("not sqlite")
        with self.assertRaises(wiki.WikiError):
            wiki.status(corrupted)

    def test_projection_preserves_offsets_for_unicode_headings(self):
        text, sections, links, truncated = wiki_wikitext.project("abc\n== Σ Types ==\nA [[Universe (mathematics)|universe]].")
        self.assertEqual(text[sections[0]["offset"]:][:7], "Σ Types")
        self.assertEqual(links[0]["title"], "Universe (mathematics)")
        self.assertFalse(truncated)

    def test_configuration_outside_web_root_by_default(self):
        with patch.dict(os.environ, {"XDG_DATA_HOME": str(self.root)}, clear=False):
            path = wiki.default_database(self.root / "repo")
        self.assertEqual(path, self.root / "monad" / "wiki" / "wikipedia.sqlite3")


if __name__ == "__main__":
    unittest.main()
