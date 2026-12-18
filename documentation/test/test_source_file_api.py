"""HTTP contracts for source-file metadata, media assets, and path safety."""

from __future__ import annotations

import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.parse
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

from documentation import serve


class SourceFileApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temporary = tempfile.TemporaryDirectory(prefix="source-file-api-")
        cls.repository = Path(cls.temporary.name)
        (cls.repository / "documentation").mkdir()
        (cls.repository / "core").mkdir()
        cls.root_patch = patch.object(serve, "REPOSITORY_ROOT", cls.repository)
        cls.root_patch.start()
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), serve.DocumentationHandler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base_url = f"http://127.0.0.1:{cls.server.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=2)
        cls.root_patch.stop()
        cls.temporary.cleanup()

    def get_json(self, path: str) -> tuple[int, dict[str, object]]:
        request = urllib.request.Request(self.base_url + path)
        try:
            response = urllib.request.urlopen(request, timeout=10)
        except urllib.error.HTTPError as error:
            response = error
        with response:
            return response.status, json.load(response)

    def source_url(self, relative_path: str) -> str:
        query = urllib.parse.urlencode({"path": relative_path})
        return f"/__api/source?{query}"

    def test_image_metadata_links_to_raw_asset_without_embedding_bytes(self):
        image = b"\x89PNG\r\n\x1a\nfixture"
        image_path = self.repository / "core" / "diagram.png"
        image_path.write_bytes(image)

        status, metadata = self.get_json(self.source_url("core/diagram.png"))
        self.assertEqual(status, 200)
        self.assertEqual(metadata["kind"], "media")
        self.assertEqual(metadata["path"], "core/diagram.png")
        self.assertEqual(metadata["mime"], "image/png")
        self.assertEqual(metadata["size"], len(image))
        self.assertFalse(metadata["editable"])
        self.assertNotIn("content", metadata)

        with urllib.request.urlopen(
            self.base_url + metadata["url"], timeout=10
        ) as response:
            self.assertEqual(response.headers.get_content_type(), "image/png")
            self.assertEqual(response.read(), image)

    def test_oversized_text_returns_metadata_not_a_partial_source_buffer(self):
        large_path = self.repository / "core" / "Large.mon"
        with large_path.open("wb") as output:
            output.truncate(serve.MAX_SOURCE_BYTES + 1)

        status, metadata = self.get_json(self.source_url("core/Large.mon"))
        self.assertEqual(status, 200)
        self.assertEqual(metadata["kind"], "large")
        self.assertEqual(metadata["size"], serve.MAX_SOURCE_BYTES + 1)
        self.assertFalse(metadata["editable"])
        self.assertNotIn("content", metadata)

    def test_source_reads_reject_traversal_and_symlink_escape(self):
        with tempfile.TemporaryDirectory(prefix="source-file-outside-") as external:
            secret = Path(external) / "secret.mon"
            secret.write_text("not part of this project", encoding="utf-8")
            escaped = self.repository / "core" / "Escaped.mon"
            escaped.symlink_to(secret)
            try:
                for path in ("../secret.mon", "core/Escaped.mon"):
                    with self.subTest(path=path):
                        status, response = self.get_json(self.source_url(path))
                        self.assertEqual(status, 404)
                        self.assertNotIn("not part of this project", str(response))
            finally:
                escaped.unlink(missing_ok=True)


if __name__ == "__main__":
    unittest.main()
