"""Cycle 37 — Atlas, per-chapter provenance and source-preserving reader controls."""
from __future__ import annotations
import json
import tempfile
from pathlib import Path
import unittest

from documentation.manual_reader_catalog import reader_catalog

ROOT = Path(__file__).parent


class Cycle37AtlasTests(unittest.TestCase):
    def test_distinguish_real_imports_from_scaffold_by_page_not_global_count(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            starter = base / 'manual'
            generated = base / 'compiled'
            starter.mkdir()
            generated.mkdir()
            (starter / 'catalog.json').write_text(json.dumps({
                'pages': [
                    {'path': 'index.html', 'title': 'Index', 'group': 'Welcome', 'origin': 'agda-draft'},
                    {'path': 'real.html', 'title': 'Real', 'group': 'Language Reference', 'origin': 'agda-draft'},
                    {'path': 'extension.html', 'title': 'Monad', 'group': 'Monad Extensions'},
                ],
                'upstream': {'imported_pages': 76, 'canonical_import_completed': True}
            }))
            (starter / 'index.html').write_text('<p>Editorial scaffold.</p>')
            (starter / 'real.html').write_text(
                '<main><p>Actual technical prose</p><aside class="manual-original-credit">Agda 2.9.0-rc3</aside></main>')
            (starter / 'extension.html').write_text('<main><h1>Monad</h1></main>')
            (generated / 'index.html').write_text('<main><h1>Generated Mark</h1></main>')
            report = reader_catalog(generated, starter)
            mapping = {entry['path']: entry['origin'] for entry in report['pages']}
            self.assertEqual(mapping['index.html'], 'local-draft')
            self.assertEqual(mapping['real.html'], 'agda-draft')
            self.assertEqual(mapping['extension.html'], 'monad-native')
            self.assertEqual(mapping['generated/index.html'], 'generated')
            self.assertFalse(report['content_parity'])
            self.assertEqual(report['imported_pages'], 1)
            self.assertEqual(report['draft_pages'], 1)

    def test_atlas_exposes_all_four_collections_with_real_catalog_navigation(self):
        atlas = (ROOT / 'src/features/manual/ManualAtlas.tsx').read_text()
        app = (ROOT / 'src/features/manual/ManualApp.tsx').read_text()
        self.assertIn("'reference'", atlas)
        self.assertIn("'generated'", atlas)
        self.assertIn("'extensions'", atlas)
        self.assertIn("'bookmarks'", atlas)
        self.assertIn('onChoose(page.path)', atlas)
        self.assertIn('manualPageIcon(page)', atlas)
        self.assertIn("case 'a':setPanel('atlas')", app)
        self.assertIn('manual-code-wrap', app)

    def test_code_and_admonition_enrichment_preserve_original_text_nodes(self):
        transform = (ROOT / 'src/features/manual/manual-document.ts').read_text()
        self.assertIn("wrap.append(wrapIcon,doc.createTextNode('Wrap'))", transform)
        self.assertIn('content.querySelectorAll<HTMLElement>(\'.admonition\')', transform)
        self.assertIn('title.prepend(icon)', transform)
        self.assertIn('content.querySelectorAll(\'table\')', transform)


if __name__ == '__main__':
    unittest.main()
