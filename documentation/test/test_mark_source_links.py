"""Contracts for rendered Mark source locations."""

from __future__ import annotations

import unittest

from mark.tools import markdoc


class MarkSourceLinkTests(unittest.TestCase):
    def test_inline_source_location_renders_as_accessible_source_desk_link(self):
        rendered = markdoc.render_inline(
            "Read `src/main.c:6856` for the implementation."
        )

        self.assertIn(
            'href="/documentation/editor.html?path=src%2Fmain.c&line=6856&mode=read#workspace"',
            rendered,
        )
        self.assertIn('class="source-location-link source-location-inline"', rendered)
        self.assertIn('aria-label="Open src/main.c at line 6856 in Source Desk"', rendered)
        self.assertIn('data-source-path="src/main.c" data-source-line="6856"', rendered)
        self.assertIn('<span class="source-location-icon" aria-hidden="true"></span>', rendered)

    def test_source_evidence_links_the_checked_line_range(self):
        rendered = markdoc.source_link("src/main.c:6856-6858")

        self.assertIn('<span class="source-evidence-label">Source</span>', rendered)
        self.assertIn('line=6856&mode=read#workspace', rendered)
        self.assertIn('data-source-end-line="6858"', rendered)
        self.assertIn('aria-label="Open src/main.c at line 6856 through 6858 in Source Desk"', rendered)


if __name__ == "__main__":
    unittest.main()
