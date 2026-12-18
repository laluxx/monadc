"""Regression checks for the real 81+N manual collection and safe Agda import."""
from __future__ import annotations
import importlib.util
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
import zipfile
from contextlib import redirect_stderr, redirect_stdout
from unittest.mock import patch

from documentation.manual_reader_catalog import reader_catalog, reader_document_path, reader_search
from documentation.verify_agda_parity import audit

ROOT = Path(__file__).parent
MANUAL = ROOT / 'manual'


class Cycle36ManualTests(unittest.TestCase):
    def test_full_reference_is_never_hidden_by_small_mark_build(self):
        with tempfile.TemporaryDirectory() as folder:
            generated = Path(folder)
            for number in range(9):
                (generated / f'chapter-{number}.html').write_text(
                    f'<html><div class="document"><h1>Chapter {number}</h1>'
                    f'<p>Compiler token generated_{number}</p></div></html>', encoding='utf-8')
            (generated / 'index.html').write_text(
                '<html><div class="document"><h1>Generated Mark</h1><p>Compiler token</p></div></html>', encoding='utf-8')
            catalog = reader_catalog(generated, MANUAL)
            self.assertEqual(catalog['reference_pages'], 81)
            self.assertEqual(catalog['generated_pages'], 10)
            self.assertEqual(catalog['count'], 91)
            self.assertEqual(catalog['pages'][0]['path'], 'index.html')
            self.assertIn('generated/index.html', [page['path'] for page in catalog['pages']])
            self.assertEqual(reader_document_path(generated, MANUAL, 'index.html'), MANUAL / 'index.html')
            self.assertEqual(reader_document_path(generated, MANUAL, 'generated/index.html'), generated / 'index.html')
            self.assertIsNone(reader_document_path(generated, MANUAL, 'generated/../../private.html'))
            self.assertIsNone(reader_document_path(generated, MANUAL, '../../etc/passwd'))
            self.assertIsNone(reader_document_path(generated, MANUAL, 'generated//index.html'))
            result = reader_search(generated, MANUAL, 'compiler')
            self.assertGreaterEqual(result['pages'], 91)
            self.assertTrue(any(hit['path'].startswith('generated/') for hit in result['results']))
            only_generated = reader_search(generated, MANUAL, 'generated_3', scope='generated/chapter-3.html')
            self.assertTrue(all(hit['path'] == 'generated/chapter-3.html' for hit in only_generated['results']))

    def test_no_generated_build_keeps_canonical_pages(self):
        with tempfile.TemporaryDirectory() as folder:
            catalog = reader_catalog(Path(folder), MANUAL)
            self.assertEqual(catalog['count'], 81)
            self.assertEqual(catalog['reference_pages'], 81)
            self.assertEqual(catalog['generated_pages'], 0)

    def test_audit_distinguishes_structure_from_prose(self):
        result = audit()
        self.assertTrue(result['structure_parity'])
        self.assertTrue(result['has_agda_license'])
        self.assertEqual(result['local_monad_extensions'], 5)
        self.assertEqual(result['missing_pages'], [])
        self.assertEqual(result['broken_links'], [])
        self.assertFalse(result['content_parity'])

    def test_strict_import_does_not_touch_local_files_when_zip_is_partial(self):
        module_spec = importlib.util.spec_from_file_location('agda_importer_c36', ROOT / 'import_agda_manual.py')
        assert module_spec and module_spec.loader
        importer = importlib.util.module_from_spec(module_spec)
        module_spec.loader.exec_module(importer)
        with tempfile.TemporaryDirectory() as folder:
            directory = Path(folder)
            target = directory / 'manual'
            target.mkdir()
            catalog = json.loads((MANUAL / 'catalog.json').read_text(encoding='utf-8'))
            (target / 'catalog.json').write_text(json.dumps(catalog))
            original = '<div class="document"><h1>Local custom chapter</h1></div>'
            (target / 'index.html').write_text(original)
            archive = directory / 'incomplete.zip'
            with zipfile.ZipFile(archive, 'w') as zipfile_out:
                zipfile_out.writestr('version/index.html',
                   '<html><main><h1>Agda</h1><p>Partial download</p></main></html>')
            with (patch.object(importer, 'MANUAL', target),
                  patch.object(sys, 'argv', ['import_agda_manual.py', str(archive), '--replace', '--require-complete']),
                  redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO())):
                with self.assertRaises(SystemExit):
                    importer.main()
            self.assertEqual((target / 'index.html').read_text(), original)
            self.assertEqual(json.loads((target / 'catalog.json').read_text()), catalog)
            self.assertFalse((target / '_before_agda_import').exists())

    def test_topic_icons_use_installed_nytrix_masks(self):
        source = (ROOT / 'src/features/manual/manual-semantics.ts').read_text()
        self.assertIn('Compiler-Generated', source)
        self.assertIn('manualPageTone', source)
        self.assertIn("[/cubical|two-level|universe", source)
        self.assertIn('manualGroupIcon', source)


if __name__ == '__main__':
    unittest.main()
