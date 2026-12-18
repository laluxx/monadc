"""HTTP/DOM contracts of the entirely offline Wikipedia integration."""

from __future__ import annotations

import json
import os
import subprocess
import tempfile
import threading
import unittest
import urllib.error
import urllib.parse
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

from documentation import serve, wiki_backend
from documentation.test_wiki_backend import make_dump


class WikiHTTPTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.temp.name)
        cls.dump = cls.root / "enwiki-pages-articles.xml"
        cls.dump.write_text(make_dump(), encoding="utf-8")
        cls.db = cls.root / "wiki.sqlite3"
        wiki_backend.import_dump(cls.dump, cls.db, language="en")
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), serve.DocumentationHandler)
        cls.worker = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.worker.start()
        cls.base = f"http://127.0.0.1:{cls.server.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.worker.join(timeout=2)
        cls.temp.cleanup()

    def request(self, path):
        return urllib.request.urlopen(self.base + path, timeout=8)

    def get(self, path, database=None):
        with patch.dict(os.environ, {"MONAD_WIKI_DB": str(database or self.db)}):
            with self.request(path) as response:
                self.assertEqual(response.headers.get_content_type(), "application/json")
                self.assertEqual(response.headers.get("Cache-Control"), "no-store")
                return json.load(response)

    def assert_error(self, path, status):
        with patch.dict(os.environ, {"MONAD_WIKI_DB": str(self.db)}):
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                self.request(path)
            self.assertEqual(ctx.exception.code, status)
            return json.load(ctx.exception)

    def test_status_search_article_and_unicode_redirect(self):
        self.assertEqual(self.get("/__api/wiki/status")["articles"], 4)
        results = self.get("/__api/wiki/search?q=type%20theory")
        self.assertTrue(results["ready"])
        self.assertGreaterEqual(len(results["results"]), 1)
        name = urllib.parse.quote("λ calculus")
        article = self.get(f"/__api/wiki/article?title={name}")
        self.assertEqual(article["title"], "Lambda calculus")
        self.assertTrue(article["redirected"])
        self.assertEqual(article["license_url"], wiki_backend.LICENSE_URL)

    def test_missing_db_is_not_silently_replaced_with_online_search(self):
        missing = self.root / "nonexistent.sqlite3"
        self.assertFalse(self.get("/__api/wiki/status", missing)["ready"])
        self.assertFalse(self.get("/__api/wiki/search?q=Proof", missing)["ready"])

    def test_invalid_search_and_missing_article(self):
        self.assertIn("error", self.assert_error("/__api/wiki/search?q=", 400))
        self.assertIn("error", self.assert_error("/__api/wiki/search?q=x&limit=10000", 400))
        self.assertIn("error", self.assert_error("/__api/wiki/article?title=NotImported", 404))

    def test_get_only_api_has_no_write_import_endpoints(self):
        with patch.dict(os.environ, {"MONAD_WIKI_DB": str(self.db)}):
            request = urllib.request.Request(self.base + "/__api/wiki/import", data=b"{}", method="POST")
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                urllib.request.urlopen(request, timeout=8)
            self.assertEqual(ctx.exception.code, 404)

    def test_private_local_directory_not_static(self):
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            self.request("/local/wiki/wikipedia.sqlite3")
        self.assertEqual(ctx.exception.code, 404)

    def test_reader_and_context_are_served_without_network_bundles(self):
        for path in ["wiki.html", "wiki-reader.js", "wiki-context.js", "wiki-core.js", "wiki-reader.css", "wiki-context.css"]:
            with self.subTest(path=path), self.request("/documentation/" + path) as response:
                self.assertEqual(response.status, 200)
                self.assertTrue(response.read())

    def test_every_first_party_surface_loads_context_and_core(self):
        root = Path(serve.DOCUMENTATION_ROOT)
        for filename in ["index", "core", "history", "blog", "changelog", "downloads",
                         "reader", "editor", "settings", "shortcuts"]:
            with self.subTest(page=filename):
                source = (root / (filename + ".html")).read_text()
                self.assertIn('src="wiki-core.js"', source)
                self.assertIn('src="wiki-context.js"', source)
                self.assertIn('href="wiki-context.css"', source)
        self.assertIn('href="wiki-context.css"', (root / "wiki.html").read_text())
        self.assertIn('id="info-react-root"', (root / "info.html").read_text())
        self.assertIn("id: 'wikipedia'", (root / 'src/systems/navigation/destinations.ts').read_text())

    def test_navigation_and_source_palette_reach_wikipedia(self):
        base = Path(serve.DOCUMENTATION_ROOT)
        self.assertIn('id: "wikipedia"', (base / "palette-ui.js").read_text())
        self.assertIn('id: "wikipedia"', (base / "editor.js").read_text())
        self.assertIn("id: 'wikipedia'", (base / 'src/systems/navigation/destinations.ts').read_text())
        self.assertIn('"wikipedia", "wiki.html"', (base / "page-chrome.js").read_text())

    @unittest.skipUnless(__import__('shutil').which("node"), "Node.js not installed")
    def test_untrusted_wikipedia_html_is_never_injected_into_dom(self):
        result = subprocess.run(["node", str(serve.DOCUMENTATION_ROOT / "test" / "wiki_wikipedia_ui.test.cjs")],
                                cwd=serve.DOCUMENTATION_ROOT, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    @unittest.skipUnless(__import__('shutil').which("node"), "Node.js not installed")
    def test_javascript_syntax(self):
        for file in ("wiki-core.js", "wiki-context.js", "wiki-reader.js", "page-chrome.js", "palette-ui.js", "editor.js"):
            with self.subTest(file=file):
                subprocess.run(["node", "--check", str(serve.DOCUMENTATION_ROOT / file)],
                               check=True, capture_output=True)


if __name__ == "__main__":
    unittest.main()
