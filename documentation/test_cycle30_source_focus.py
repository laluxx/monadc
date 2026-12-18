"""Cycle 30: the embedded source reader retains source behavior with less chrome.

The static contracts need only Python and Node. The optional browser contract
uses an isolated, network-free document; it never opens a repository file for
writing and does not depend on localhost browser access.
"""
from __future__ import annotations

from html.parser import HTMLParser
from pathlib import Path
import shutil
import subprocess
import unittest

ROOT = Path(__file__).resolve().parent


class Identifiers(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids: list[str] = []

    def handle_starttag(self, name, attrs):
        values = dict(attrs)
        if values.get('id'):
            self.ids.append(values['id'])


class EmbeddedSourceFocusContracts(unittest.TestCase):
    def test_original_ui_controls_are_preserved_in_markup(self):
        markup = (ROOT / 'editor.html').read_text()
        parser = Identifiers()
        parser.feed(markup)
        required = (
            'source-text', 'source', 'source-highlight', 'mode-toggle', 'save-file',
            'source-buffers-toggle', 'copy-link', 'source-open-in-info',
            'format-source', 'copy-source-image', 'editor-font', 'fullscreen-toggle',
            'review-conflict', 'export-edits', 'reload-file', 'source-metadata',
            'source-comment-headings', 'source-comment-headings-list', 'dirty-state',
            'source-buffers-count', 'show-file-directory', 'cursor-position',
        )
        for identifier in required:
            with self.subTest(identifier=identifier):
                self.assertEqual(parser.ids.count(identifier), 1)

    def test_focus_assets_load_last_and_carry_nytrix_mappings(self):
        markup = (ROOT / 'editor.html').read_text()
        self.assertIn('source-focus-ui.js?v=30', markup)
        self.assertIn('source-focus-ui.css?v=30', markup)
        self.assertGreater(markup.index('source-focus-ui.css'), markup.index('assets/react-shell.css'))
        self.assertGreater(markup.index('source-focus-ui.js'), markup.index('editor-comment-headings.js'))
        self.assertIn('src/styles/monad-shell.css', markup)
        for name in ('list', 'layers', 'code', 'book', 'key', 'search', 'link',
                     'check', 'info', 'dots', 'folder', 'history', 'window',
                     'copy', 'file', 'chevron'):
            path = ROOT / 'vendor' / 'nytrix-assets' / 'assets' / 'website' / 'svg' / f'{name}.svg'
            self.assertTrue(path.is_file(), name)

    def test_toolbar_moves_existing_controls_not_copies(self):
        code = (ROOT / 'source-focus-ui.js').read_text()
        self.assertIn("if (!document.body.classList.contains('is-embedded')) return", code)
        self.assertIn('parent.append(node)', code)
        self.assertIn('toolbar.replaceChildren(view, menu)', code)
        self.assertNotIn('cloneNode', code)
        self.assertNotIn('innerHTML', code)
        for item in ('mode-toggle', 'source-buffers-toggle', 'copy-link',
                     'save-file', 'format-source', 'copy-source-image',
                     'source-open-in-info', 'show-file-directory',
                     'reload-file', 'review-conflict', 'export-edits',
                     'fullscreen-toggle', 'cursor-position'):
            self.assertIn(f"'{item}'", code)
        self.assertIn('source-focus-outline-toggle', code)
        self.assertIn('source-focus-details-toggle', code)
        self.assertIn('source-focus-more-toggle', code)
        self.assertIn('aria-expanded', code)
        self.assertIn("dialog[open]", code)

    def test_source_preserving_section_engine_and_keyboard_commands_survive(self):
        code = (ROOT / 'editor-comment-headings.js').read_text()
        self.assertIn('window.MonadCommentHeadings', code)
        self.assertIn('setRaw(!state.raw)', code)
        self.assertIn('setAll(true)', code)
        self.assertIn('setAll(false)', code)
        self.assertIn('source.value', code)
        self.assertIn("'C-c C-f'", code)
        self.assertIn("'C-c C-e'", code)
        self.assertIn("'C-c C-o'", code)
        self.assertIn("icon('chevron')", code)
        self.assertIn("label(toggle,structured?'code':'book'", code)

    def test_full_height_document_and_overlay_containers(self):
        css = (ROOT / 'source-focus-ui.css').read_text()
        self.assertIn('height:48px', css)
        self.assertIn('flex:0 0 48px', css)
        self.assertIn('position:absolute', css)
        self.assertIn('source-focus-outline-open', css)
        self.assertIn('source-metadata.source-focus-metadata', css)
        self.assertIn('.source-structured-view', css)
        self.assertIn('@media (max-width:560px)', css)
        self.assertIn('prefers-reduced-motion:reduce', css)
        self.assertIn('.nytrix', css)

    @unittest.skipUnless(shutil.which('node'), 'Node required for JS syntax checking')
    def test_javascript_syntax(self):
        for name in ('source-focus-ui.js', 'editor-comment-headings.js'):
            completed = subprocess.run(['node', '--check', str(ROOT / name)],
                                       capture_output=True, text=True, timeout=15)
            self.assertEqual(completed.returncode, 0, completed.stderr)


if __name__ == '__main__':
    unittest.main()
