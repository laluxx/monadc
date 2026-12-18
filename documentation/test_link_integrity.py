"""Static reader and deep-link cross-reference checks."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from documentation.link_integrity import audit


class SiteLinkAuditTests(unittest.TestCase):
    def test_current_documentation_shell_has_no_broken_local_links(self):
        root = Path(__file__).resolve().parent
        report = audit(root)
        self.assertTrue(report["ok"], report["issues"])
        self.assertGreater(report["checked"], 250)
        self.assertGreaterEqual(report["pages"], 10)

    def test_reports_missing_target_and_fragment(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "index.html").write_text('<a href="missing.html">missing</a>\n<a href="ok.html#bad">anchor</a>')
            (root / "ok.html").write_text('<h2 id="present">Present</h2>')
            issues = audit(root)["issues"]
            self.assertEqual([item["kind"] for item in issues], ["missing-file", "missing-anchor"])

    def test_valid_directory_and_named_anchor(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "index.html").write_text('<a href="./">Home</a>\n<a href="other.html#section">Section</a>')
            (root / "other.html").write_text('<div id="section"></div>')
            self.assertTrue(audit(root)["ok"])

    def test_mark_archive_absence_is_deferred(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "index.html").write_text('<a href="/documentation/reference/mark/language.html#type">Mark</a>')
            report = audit(root)
            self.assertTrue(report["ok"])
            self.assertEqual(report["deferred"], 1)

    def test_duplicate_ids_are_reported(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "index.html").write_text('<section id="same"></section><a id="same"></a>')
            self.assertEqual(audit(root)["issues"][0]["kind"], "duplicate-anchor")


if __name__ == "__main__":
    unittest.main()
