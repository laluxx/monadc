"""Cycle 1: transactional editor behavior and browser source-state invariants."""

from __future__ import annotations

import concurrent.futures
import hashlib
import os
from pathlib import Path
import shutil
import stat
import subprocess
import tempfile
import threading
import unittest
from unittest.mock import patch

from documentation import source_transactions as source


def revision(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


class TransactionalSourceTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.path = Path(self.temporary.name) / "Data.mon"

    def save(self, content: str, old: bytes | None = None):
        data = self.path.read_bytes() if old is None else old
        return source.save_source(self.path, revision(data), content, 4 * 1024 * 1024)

    def test_successful_save_is_atomic_utf8_and_reports_physical_size(self):
        original = b"module Data where\n"
        self.path.write_bytes(original)
        before = self.path.stat()
        receipt = self.save("module Data where\nα : Set → Set\n")
        actual = self.path.read_bytes()
        after = self.path.stat()
        self.assertEqual(actual, "module Data where\nα : Set → Set\n".encode())
        self.assertTrue(receipt.changed)
        self.assertEqual(receipt.size, len(actual))
        self.assertEqual(receipt.sha256, revision(actual))
        self.assertNotEqual(before.st_ino, after.st_ino)
        self.assertEqual(receipt.public("core/Data.mon")["path"], "core/Data.mon")
        self.assertEqual(list(self.path.parent.glob(".*.source-desk-*")), [])

    def test_noop_does_not_touch_inode(self):
        self.path.write_bytes(b"unchanged\r\n")
        inode = self.path.stat().st_ino
        receipt = self.save("unchanged\n")
        self.assertFalse(receipt.changed)
        self.assertEqual(receipt.newline, "crlf")
        self.assertEqual(self.path.stat().st_ino, inode)
        self.assertEqual(self.path.read_bytes(), b"unchanged\r\n")

    def test_crlf_is_preserved_for_changed_lines(self):
        self.path.write_bytes(b"one\r\ntwo\r\nthree\r\n")
        receipt = self.save("one\nmodified\nthree\n")
        self.assertEqual(receipt.newline, "crlf")
        self.assertEqual(self.path.read_bytes(), b"one\r\nmodified\r\nthree\r\n")

    def test_cr_is_preserved_for_modified_lines(self):
        self.path.write_bytes(b"one\rtwo\r")
        receipt = self.save("one\nmodified\n")
        self.assertEqual(receipt.newline, "cr")
        self.assertEqual(self.path.read_bytes(), b"one\rmodified\r")

    def test_mixed_line_endings_survive_insertions(self):
        original = b"one\r\ntwo\nthree\rfour\r\n"
        self.path.write_bytes(original)
        self.save("new\none\ntwo\nthree\nfour\n")
        self.assertEqual(self.path.read_bytes(), b"new\r\none\r\ntwo\nthree\rfour\r\n")

    def test_repeated_lines_do_not_trigger_pathological_matching(self):
        old = ("identical\r\n" * 4000).encode()
        self.path.write_bytes(old)
        self.save("inserted\n" + "identical\n" * 4000)
        self.assertEqual(self.path.read_bytes(), b"inserted\r\n" + old)

    def test_large_rewrite_has_bounded_fallback(self):
        # Deliberately disjoint middle sections exceed the matcher budget.
        self.path.write_bytes(("old\r\n" * 1500).encode())
        self.save("new\n" * 1500)
        self.assertEqual(self.path.read_bytes(), b"new\r\n" * 1500)

    def test_preserves_unterminated_last_line(self):
        self.path.write_bytes(b"one\r\ntwo")
        self.save("one\ntwo modified")
        self.assertEqual(self.path.read_bytes(), b"one\r\ntwo modified")

    def test_unicode_line_separators_are_not_real_line_endings(self):
        self.path.write_bytes("a\u2028b\n".encode())
        self.save("a\u2028β\n")
        self.assertEqual(self.path.read_bytes(), "a\u2028β\n".encode())

    def test_stale_hash_rejects_without_overwrite(self):
        self.path.write_bytes(b"new disk content\n")
        with self.assertRaises(source.SourceConflict) as context:
            source.save_source(self.path, revision(b"old content\n"), "editor edits\n", 4096)
        self.assertEqual(context.exception.latest_hash, revision(self.path.read_bytes()))
        self.assertEqual(self.path.read_bytes(), b"new disk content\n")

    def test_oversized_bytes_rejected_before_writing(self):
        self.path.write_bytes(b"original")
        with self.assertRaisesRegex(source.SourceTransactionError, "size limit"):
            source.save_source(self.path, revision(b"original"), "Α" * 15, 20)
        self.assertEqual(self.path.read_bytes(), b"original")

    def test_existing_binary_is_readonly(self):
        for body in (b"abc\x00def", b"\xff\xfedef"):
            with self.subTest(body=body):
                self.path.write_bytes(body)
                with self.assertRaises(source.SourceNotText):
                    self.save("valid now")
                self.assertEqual(self.path.read_bytes(), body)

    def test_invalid_revision_and_unicode_are_rejected(self):
        self.path.write_bytes(b"original")
        for bad in ("", "abcd", "g" * 64, None):
            with self.subTest(bad=bad), self.assertRaises(source.SourceTransactionError):
                source.save_source(self.path, bad, "valid", 4096)
        with self.assertRaisesRegex(source.SourceTransactionError, "surrogate"):
            source.save_source(self.path, revision(b"original"), "bad \ud800", 4096)
        self.assertEqual(self.path.read_bytes(), b"original")

    def test_preserves_posix_permission_bits(self):
        self.path.write_bytes(b"old")
        self.path.chmod(0o640)
        self.save("new")
        self.assertEqual(stat.S_IMODE(self.path.stat().st_mode), 0o640)

    def test_write_failure_keeps_original_and_removes_temp(self):
        self.path.write_bytes(b"old")
        with patch.object(source.os, "replace", side_effect=OSError("simulated disk error")):
            with self.assertRaises(OSError):
                self.save("new")
        self.assertEqual(self.path.read_bytes(), b"old")
        self.assertEqual(list(self.path.parent.glob(".Data.mon.source-desk-*")), [])

    def test_external_edit_during_save_is_detected(self):
        self.path.write_bytes(b"old")
        real_revalidate = source._revalidate_before_replace

        def external_edit(path, expected, metadata, limit):
            path.write_bytes(b"external")
            return real_revalidate(path, expected, metadata, limit)

        with patch.object(source, "_revalidate_before_replace", side_effect=external_edit):
            with self.assertRaises(source.SourceConflict):
                self.save("new")
        self.assertEqual(self.path.read_bytes(), b"external")
        self.assertEqual(list(self.path.parent.glob(".Data.mon.source-desk-*")), [])

    def test_two_simultaneous_clients_cannot_both_commit_same_revision(self):
        self.path.write_bytes(b"baseline")
        barrier = threading.Barrier(2)

        def worker(text):
            barrier.wait(timeout=5)
            try:
                source.save_source(self.path, revision(b"baseline"), text, 4096)
                return "saved"
            except source.SourceConflict:
                return "conflict"

        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            result = list(pool.map(worker, ("client a", "client b")))
        self.assertCountEqual(result, ["saved", "conflict"])
        self.assertIn(self.path.read_bytes(), (b"client a", b"client b"))

    @unittest.skipUnless(hasattr(os, "O_NOFOLLOW"), "O_NOFOLLOW not available")
    def test_direct_symlink_cannot_be_written_by_transaction(self):
        target = self.path.parent / "target.mon"
        target.write_bytes(b"safe")
        self.path.symlink_to(target)
        with self.assertRaises(OSError):
            self.save("overwritten")
        self.assertEqual(target.read_bytes(), b"safe")


@unittest.skipUnless(shutil.which("node"), "Node.js is unavailable")
class BrowserSourceStateTests(unittest.TestCase):
    def test_browser_helpers_preserve_edit_revision_and_export_semantics(self):
        path = Path(__file__).resolve().parent
        script = r'''
const assert = require("node:assert/strict");
const state = require("./source-editor-state.js");
assert.equal(state.normalizeEditorText("a\r\nb\rc\nd"), "a\nb\nc\nd");
assert.equal(state.normalizeEditorText(""), "");
assert.equal(state.normalizeEditorText(null), "");
assert.equal(state.isCurrentSave("core/A.mon", "a1", "core/A.mon", "a1"), true);
assert.equal(state.isCurrentSave("core/A.mon", "a1", "core/B.mon", "b2"), false);
assert.equal(state.isCurrentSave("core/A.mon", "a1", "core/A.mon", "a2"), false);
assert.equal(state.exportName("core/Σ.mon"), "Σ.unsaved.mon");
assert.equal(state.exportName("README"), "README.unsaved.txt");
assert.equal(state.exportName("a/b:evil.mon"), "b_evil.unsaved.mon");
'''
        subprocess.run(["node", "-e", script], check=True, cwd=path, capture_output=True)

    def test_browser_wiring_and_syntax_are_present(self):
        path = Path(__file__).resolve().parent
        html = (path / "editor.html").read_text(encoding="utf-8")
        js = (path / "editor.js").read_text(encoding="utf-8")
        self.assertIn('src="source-editor-state.js"', html)
        self.assertIn('id="export-edits"', html)
        self.assertIn('id="source-conflict-dialog"', html)
        self.assertIn('id="review-conflict"', html)
        self.assertIn("MonadSourceState.normalizeEditorText(payload.content", js)
        self.assertIn("isCurrentSave(pathBeingSaved", js)
        self.assertIn("Export edits first", js)
        self.assertIn("fileLoadRequest", js)
        self.assertIn("reviewSourceConflict", js)
        subprocess.run(["node", "--check", "editor.js"], check=True, cwd=path, capture_output=True)


if __name__ == "__main__":
    unittest.main()
