import json
import os
import subprocess
import tempfile
import threading
import unittest
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

from documentation import serve


class LocalHistoryAndFeedTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.posts = self.root / "documentation" / "blog" / "posts"
        self.posts.mkdir(parents=True)
        (self.root / "preview.html").write_text(
            "<!doctype html><title>Rendered preview</title><h1>Rendered project page</h1>",
            encoding="utf-8",
        )

        subprocess.run(
            ["git", "init", "-q", "-b", "main", str(self.root)],
            check=True,
        )
        subprocess.run(
            ["git", "-C", str(self.root), "config", "user.name", "Local Test"],
            check=True,
        )
        subprocess.run(
            ["git", "-C", str(self.root), "config", "user.email", "local@example.invalid"],
            check=True,
        )
        self._commit(
            "core/Builtin/List.mon",
            "module List\n",
            "Add Core list folds",
            "2026-01-01T12:00:00+00:00",
        )
        self._commit(
            "src/reader.c",
            "int parse_expression(void) { return 1; }\n",
            "Improve parser diagnostics",
            "2026-01-02T12:00:00+00:00",
        )

        self.root_patch = patch.object(serve, "REPOSITORY_ROOT", self.root)
        self.posts_patch = patch.object(serve, "BLOG_POST_ROOT", self.posts)
        self.root_patch.start()
        self.posts_patch.start()
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), serve.DocumentationHandler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base_url = f"http://127.0.0.1:{self.server.server_port}"

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)
        self.posts_patch.stop()
        self.root_patch.stop()
        self.temporary.cleanup()

    def _commit(self, relative_path, contents, subject, authored_at):
        path = self.root / relative_path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(contents, encoding="utf-8")
        environment = {
            **os.environ,
            "GIT_AUTHOR_DATE": authored_at,
            "GIT_COMMITTER_DATE": authored_at,
        }
        subprocess.run(
            ["git", "-C", str(self.root), "add", relative_path],
            check=True,
            env=environment,
        )
        subprocess.run(
            ["git", "-C", str(self.root), "commit", "-q", "-m", subject],
            check=True,
            env=environment,
        )

    def _get(self, path):
        return urllib.request.urlopen(f"{self.base_url}{path}", timeout=5)

    def test_commit_search_filters_messages_and_source_paths(self):
        with self._get("/__api/commits?q=PARSER") as response:
            messages = json.load(response)
        self.assertEqual(messages["total"], 1)
        self.assertEqual(messages["commits"][0]["subject"], "Improve parser diagnostics")

        query = urllib.parse.urlencode({"path": "core/Builtin/List.mon"})
        with self._get(f"/__api/commits?{query}") as response:
            paths = json.load(response)
        self.assertEqual(paths["total"], 1)
        self.assertEqual(paths["commits"][0]["subject"], "Add Core list folds")

        combined = urllib.parse.urlencode({
            "q": "parser",
            "path": "core/Builtin/List.mon",
        })
        with self._get(f"/__api/commits?{combined}") as response:
            no_matches = json.load(response)
        self.assertEqual(no_matches["total"], 0)
        self.assertEqual(no_matches["commits"], [])

    def test_project_html_is_served_as_a_page_instead_of_redirecting_to_source(self):
        with self._get("/preview.html") as response:
            self.assertEqual(response.headers.get_content_type(), "text/html")
            self.assertTrue(response.geturl().endswith("/preview.html"))
            self.assertIn(b"<h1>Rendered project page</h1>", response.read())

    def test_commit_search_rejects_unsafe_paths_and_invalid_message_queries(self):
        cases = (
            ({"path": "../README.md"}, "unsafe path"),
            ({"q": "x" * 121}, "oversized message query"),
            ({"q": "\0"}, "NUL in message query"),
        )
        for values, label in cases:
            with self.subTest(label=label):
                query = urllib.parse.urlencode(values)
                with self.assertRaises(urllib.error.HTTPError) as error:
                    self._get(f"/__api/commits?{query}")
                self.assertEqual(error.exception.code, 400)
                error.exception.close()

    def test_rss_feed_is_valid_and_excludes_unpublished_posts(self):
        (self.posts / "published-note.md").write_text(
            '---\ntitle: "Compiler <notes> & parsing"\n'
            "date: 2026-05-03\n"
            'description: "Types & effects"\npublished: true\n'
            "---\n\nA local post.\n",
            encoding="utf-8",
        )
        (self.posts / "draft-note.md").write_text(
            "---\ntitle: Draft\ndate: 2026-05-04\n"
            "description: Not public\npublished: false\n"
            "---\n\nA private draft.\n",
            encoding="utf-8",
        )

        with self._get("/__api/blog-feed") as response:
            self.assertEqual(response.headers.get_content_type(), "application/rss+xml")
            feed = ET.fromstring(response.read())

        self.assertEqual(feed.tag, "rss")
        self.assertEqual(feed.attrib["version"], "2.0")
        channel = feed.find("channel")
        self.assertIsNotNone(channel)
        self.assertEqual(channel.findtext("title"), "Monad compiler blog")
        items = channel.findall("item")
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0].findtext("title"), "Compiler <notes> & parsing")
        self.assertEqual(items[0].findtext("description"), "Types & effects")
        self.assertTrue(items[0].findtext("link").startswith(self.base_url))
        self.assertNotIn("Draft", ET.tostring(feed, encoding="unicode"))


if __name__ == "__main__":
    unittest.main()
