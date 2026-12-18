"""Real HTTP save/read contract against a temporary, isolated source checkout."""

from __future__ import annotations

import hashlib
from http.server import ThreadingHTTPServer
import json
from pathlib import Path
import tempfile
import threading
import unittest
import urllib.error
import urllib.parse
import urllib.request
from unittest.mock import patch

from documentation import serve


class SourceSaveHTTPTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temporary = tempfile.TemporaryDirectory()
        cls.repository = Path(cls.temporary.name)
        (cls.repository / "documentation").mkdir()
        (cls.repository / "core").mkdir()
        cls.original_root = serve.REPOSITORY_ROOT
        cls.patch_root = patch.object(serve, "REPOSITORY_ROOT", cls.repository)
        cls.patch_root.start()
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), serve.DocumentationHandler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.url = f"http://127.0.0.1:{cls.server.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=3)
        cls.patch_root.stop()
        cls.temporary.cleanup()

    def setUp(self):
        self.source = self.repository / "core" / "Test.mon"
        self.source.write_bytes(b"one\r\ntwo\r\n")

    def request(self, path, body=None, origin=True):
        headers = {}
        if body is not None:
            headers["Content-Type"] = "application/json"
            if origin:
                headers["Origin"] = self.url
            body = json.dumps(body).encode("utf-8")
        request = urllib.request.Request(self.url + path, data=body, headers=headers)
        try:
            with urllib.request.urlopen(request, timeout=10) as response:
                return response.status, json.load(response)
        except urllib.error.HTTPError as error:
            with error:
                return error.code, json.load(error)

    def test_read_edit_save_and_conflict_are_end_to_end(self):
        status, opened = self.request("/__api/source?path=core%2FTest.mon")
        self.assertEqual(status, 200)
        self.assertEqual(opened["content"], "one\r\ntwo\r\n")
        self.assertEqual(opened["editable"], True)
        body = {"path": "core/Test.mon", "sha256": opened["sha256"], "content": "one\nchanged\n"}
        status, saved = self.request("/__api/save", body)
        self.assertEqual(status, 200)
        self.assertTrue(saved["saved"])
        self.assertEqual(saved["newline"], "crlf")
        self.assertEqual(self.source.read_bytes(), b"one\r\nchanged\r\n")
        self.assertEqual(saved["sha256"], hashlib.sha256(self.source.read_bytes()).hexdigest())
        status, conflict = self.request("/__api/save", body)
        self.assertEqual(status, 409)
        self.assertEqual(conflict["sha256"], saved["sha256"])
        self.assertEqual(self.source.read_bytes(), b"one\r\nchanged\r\n")

    def test_cross_origin_save_is_denied_without_mutation(self):
        body = {"path": "core/Test.mon", "sha256": hashlib.sha256(self.source.read_bytes()).hexdigest(), "content": "evil"}
        status, response = self.request("/__api/save", body, origin=False)
        self.assertEqual(status, 403)
        self.assertEqual(self.source.read_bytes(), b"one\r\ntwo\r\n")

    def test_readonly_symlink_rejected(self):
        linked = self.repository / "core" / "Alias.mon"
        try:
            linked.unlink(missing_ok=True)
            linked.symlink_to(self.source)
            status, opened = self.request("/__api/source?path=core%2FAlias.mon")
            self.assertEqual(status, 200)
            body = {"path": "core/Alias.mon", "sha256": opened["sha256"], "content": "evil"}
            status, error = self.request("/__api/save", body)
            self.assertEqual(status, 404)
            self.assertIn("Symlinked", error["error"])
            self.assertEqual(self.source.read_bytes(), b"one\r\ntwo\r\n")
        finally:
            linked.unlink(missing_ok=True)

    def test_malformed_content_and_revision_are_denied(self):
        cases = [
            ({"path": "core/Test.mon", "sha256": "bogus", "content": "edited"}, 400),
            ({"path": "core/Test.mon", "sha256": "a" * 64}, 400),
        ]
        for body, expected in cases:
            with self.subTest(body=body):
                status, _ = self.request("/__api/save", body)
                self.assertEqual(status, expected)
                self.assertEqual(self.source.read_bytes(), b"one\r\ntwo\r\n")

    def test_missing_source_is_not_created(self):
        body = {"path": "core/Missing.mon", "sha256": "0" * 64, "content": "new"}
        status, response = self.request("/__api/save", body)
        self.assertEqual(status, 404)
        self.assertFalse((self.repository / "core" / "Missing.mon").exists())


if __name__ == "__main__":
    unittest.main()
