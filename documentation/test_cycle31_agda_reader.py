"""Cycle 31: content mapping, compatibility, search, and offline migration."""
import importlib.util
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
import zipfile
from contextlib import redirect_stdout
from unittest.mock import patch

from documentation.manual_catalog import manual_catalog
from documentation.manual_search import search_manual

ROOT=Path(__file__).resolve().parent
MANUAL=ROOT/'manual'


class AgdaReaderCycle31Tests(unittest.TestCase):
    def test_chapter_manifest_is_fully_local_and_unique(self):
        m=json.loads((MANUAL/'catalog.json').read_text())
        paths=[p['path'] for p in m['pages']]
        self.assertEqual(len(paths),81)
        self.assertEqual(len(paths),len(set(paths)))
        self.assertEqual(paths[0],'index.html')
        for path in paths:
            with self.subTest(path=path):
                self.assertFalse(path.startswith('/'))
                self.assertNotIn('..',Path(path).parts)
                self.assertTrue((MANUAL/path).is_file())

    def test_upstream_language_chapters_are_present_in_order(self):
        m=json.loads((MANUAL/'catalog.json').read_text())
        titles=[p['title'] for p in m['pages'] if p['group']=='Language Reference']
        self.assertEqual(len(titles),51)
        self.assertEqual(titles[:5],['Abstract definitions','Built-ins','Coinduction','Copatterns','Core language'])
        self.assertEqual(titles[-3:],['Universe Levels','With-Abstraction','Without K'])
        for name in ('Cubical','Cubical compatible','Local Rewriting','Lossy Unification',
                     'Postulates','Pragmas','Syntactic Sugar','Sized Types','Flat Modality'):
            self.assertIn(name,titles)

    def test_search_only_exposes_manifest_pages_not_stale_versions(self):
        result=search_manual(MANUAL,'Monad')
        self.assertEqual(result['pages'],81)
        manifest={p['path'] for p in json.loads((MANUAL/'catalog.json').read_text())['pages']}
        self.assertTrue(all(x['path'] in manifest for x in result['results']))

    def test_compiled_mark_remains_authoritative(self):
        with tempfile.TemporaryDirectory() as folder:
            compiled=Path(folder)/'built';compiled.mkdir()
            self.assertEqual(manual_catalog(compiled,MANUAL)['count'],81)
            (compiled/'index.html').write_text('<div class="document"><h1>Compiled</h1></div>')
            self.assertEqual(manual_catalog(compiled,MANUAL)['source'],'mark')
            self.assertEqual(manual_catalog(compiled,MANUAL)['count'],1)

    def test_exact_local_reader_url_kept(self):
        s=(ROOT/'reader.html').read_text()
        self.assertIn('manual-agda.css',s)
        self.assertRegex(s,r'manual-react\.js\?v=\d+')
        self.assertIn('manual-react-root',s)
        ui=(ROOT/'src/features/manual/ManualApp.tsx').read_text()
        self.assertIn('manual-reading-workspace--focus',ui)
        self.assertIn('Focus reading: hide sidebars',ui)

    def test_upstream_importer_rewrites_prose_but_keeps_source(self):
        spec=importlib.util.spec_from_file_location('agda_importer',ROOT/'import_agda_manual.py')
        assert spec and spec.loader
        module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
        with tempfile.TemporaryDirectory() as folder:
            d=Path(folder);manual=d/'manual';manual.mkdir()
            fixture={'pages':[{'path':'index.html','title':'Welcome to Monad’s documentation!','group':'Welcome'},
                              {'path':'language/abstract-definitions.html','title':'Abstract definitions','group':'Language Reference'}]}
            (manual/'catalog.json').write_text(json.dumps(fixture))
            (manual/'index.html').write_text('<p>Local content</p>')
            upstream=d/'sphinx.zip'
            with zipfile.ZipFile(upstream,'w') as z:
                z.writestr('site/index.html','''<html><body><div role="main"><h1>Agda documentation</h1><p>Agda is here.</p>
                    <a href="language/abstract-definitions.html">Abstract definitions</a></div></body></html>''')
                z.writestr('site/language/abstract-definitions.html','''<html><body><div role="main"><section id="abstract">
                 <h1>Abstract definitions</h1><p>Agda abstract syntax.</p><pre><code>Agda → Agda</code></pre>
                 <a href="../index.html#top">Agda home</a></section></div></body></html>''')
            args=['import_agda_manual.py',str(upstream),'--replace']
            with patch.object(module,'MANUAL',manual),patch.object(sys,'argv',args),redirect_stdout(io.StringIO()):
                self.assertEqual(module.main(),0)
            page=(manual/'language/abstract-definitions.html').read_text()
            self.assertIn('Monad abstract syntax',page)
            self.assertIn('Agda → Agda',page)
            self.assertIn('/documentation/reference/mark/index.html#top',page)
            self.assertIn('upstream authors retain copyright',page)
            self.assertTrue((manual/'_before_agda_import/index.html').is_file())

if __name__=='__main__':unittest.main()
