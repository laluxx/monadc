"""HTTP contracts for the read-only tar archive explorer."""

from __future__ import annotations

import io
import json
import tempfile
import threading
import tarfile
import unittest
import urllib.error
import urllib.parse
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

from documentation import serve


class TarArchiveApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temporary = tempfile.TemporaryDirectory(
            prefix="tar-explorer-",
            dir=serve.DOCUMENTATION_ROOT / "test",
        )
        cls.archive_path = Path(cls.temporary.name) / "sample.tar.gz"
        with tarfile.open(cls.archive_path, "w:gz") as archive:
            cls._add(archive, "project/", b"", kind=tarfile.DIRTYPE)
            cls._add(archive, "project/README.md", b"# Archive\nA readable member.\n")
            cls._add(archive, "project/src/", b"", kind=tarfile.DIRTYPE)
            cls._add(archive, "project/src/main.c", b"int main(void) { return 0; }\n")
            cls._add(archive, "project/manual.el", b";;; Commentary:\nNotes.\n;;; Code:\n(message \"ok\")\n")
            cls._add(archive, "project/data.bin", b"\x00\x01\xff")
            cls._add(archive, "project/large.txt", b"x" * (serve.MAX_SOURCE_BYTES + 1))
            link = tarfile.TarInfo("project/README-link")
            link.type = tarfile.SYMTYPE
            link.linkname = "README.md"
            link.mode = 0o777
            archive.addfile(link)
            cls._add(archive, "../outside.txt", b"must not be extracted")

        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), serve.DocumentationHandler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base_url = f"http://127.0.0.1:{cls.server.server_port}"
        cls.project_path = cls.archive_path.relative_to(serve.REPOSITORY_ROOT).as_posix()
        cls.invalid_archive_path = Path(cls.temporary.name) / "invalid.tar.gz"
        cls.invalid_archive_path.write_bytes(b"not a tar archive")

    @staticmethod
    def _add(archive, name: str, content: bytes, kind: bytes = tarfile.REGTYPE):
        member = tarfile.TarInfo(name)
        member.type = kind
        member.mode = 0o644
        member.uid = 1000
        member.gid = 1000
        member.uname = "reader"
        member.gname = "docs"
        member.mtime = 1_700_000_000
        member.size = len(content)
        archive.addfile(member, io.BytesIO(content) if content else None)

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=2)
        cls.temporary.cleanup()

    def get(self, endpoint: str, **query):
        url = f"{self.base_url}{endpoint}?{urllib.parse.urlencode(query)}"
        request = urllib.request.Request(url)
        try:
            response = urllib.request.urlopen(request, timeout=20)
        except urllib.error.HTTPError as error:
            response = error
        with response:
            body = response.read()
            content_type = response.headers.get("Content-Type", "")
            payload = json.loads(body) if "application/json" in content_type else body
            return response.status, response.headers, payload

    def test_catalog_lists_nested_metadata_and_marks_unsafe_paths(self):
        status, _, payload = self.get("/__api/archive", path=self.project_path)
        self.assertEqual(status, 200)
        self.assertEqual(payload["path"], self.project_path)
        self.assertEqual(payload["files"], 6)
        self.assertEqual(payload["links"], 1)
        main = next(item for item in payload["entries"] if item["name"] == "project/src/main.c")
        self.assertEqual(main["mode"], 0o644)
        self.assertEqual(main["mtime"], 1_700_000_000)
        self.assertEqual(main["user"], "reader")
        self.assertEqual(main["group"], "docs")
        self.assertTrue(any(item["type"] == "symbolic-link" for item in payload["entries"]))
        self.assertTrue(any(item["name"] == "../outside.txt" for item in payload["entries"]))
        self.assertFalse((serve.REPOSITORY_ROOT / "outside.txt").exists())

    def test_member_preview_downloads_only_regular_member_bytes(self):
        _, _, catalog = self.get("/__api/archive", path=self.project_path)
        indices = {item["name"]: item["index"] for item in catalog["entries"]}

        status, _, preview = self.get(
            "/__api/archive-member",
            path=self.project_path,
            index=indices["project/src/main.c"],
        )
        self.assertEqual(status, 200)
        self.assertEqual(preview["kind"], "text")
        self.assertEqual(preview["content"], "int main(void) { return 0; }\n")

        status, _, binary = self.get(
            "/__api/archive-member",
            path=self.project_path,
            index=indices["project/data.bin"],
        )
        self.assertEqual(status, 200)
        self.assertEqual(binary["kind"], "binary")

        status, _, too_large = self.get(
            "/__api/archive-member",
            path=self.project_path,
            index=indices["project/large.txt"],
        )
        self.assertEqual(status, 413)
        self.assertIn("4 MiB", too_large["error"])

        status, _, link = self.get(
            "/__api/archive-member",
            path=self.project_path,
            index=indices["project/README-link"],
        )
        self.assertEqual(status, 415)
        self.assertIn("regular archive files", link["error"])

        status, headers, download = self.get(
            "/__api/archive-member",
            path=self.project_path,
            index=indices["project/src/main.c"],
            download=1,
        )
        self.assertEqual(status, 200)
        self.assertIn("attachment", headers["Content-Disposition"])
        self.assertEqual(download, b"int main(void) { return 0; }\n")

        status, _, binary_download = self.get(
            "/__api/archive-member",
            path=self.project_path,
            index=indices["project/data.bin"],
            download=1,
        )
        self.assertEqual(status, 200)
        self.assertEqual(binary_download, b"\x00\x01\xff")

    def test_rejects_path_traversal_non_tar_and_invalid_member_indices(self):
        status, _, payload = self.get("/__api/archive", path="../README.md")
        self.assertEqual(status, 404)
        self.assertIn("inside the repository", payload["error"])

        status, _, payload = self.get("/__api/archive", path="documentation/README.md")
        self.assertEqual(status, 404)
        self.assertIn("Choose a .tar", payload["error"])

        status, _, payload = self.get(
            "/__api/archive-member",
            path=self.project_path,
            index="not-an-index",
        )
        self.assertEqual(status, 400)
        self.assertIn("member index", payload["error"])

        invalid_path = self.invalid_archive_path.relative_to(serve.REPOSITORY_ROOT).as_posix()
        status, _, payload = self.get("/__api/archive", path=invalid_path)
        self.assertEqual(status, 422)
        self.assertIn("Could not read this tar archive", payload["error"])


if __name__ == "__main__":
    unittest.main()
