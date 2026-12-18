"""Cycle 32: full Agda release acquisition, source integrity, and richer reader."""
import importlib.util
from io import BytesIO, StringIO
import json
from pathlib import Path
import re
import sys
import tempfile
import unittest
from unittest.mock import patch
from contextlib import redirect_stdout
from zipfile import ZipFile

from documentation.manual_catalog import manual_catalog
from documentation.manual_search import search_manual
from documentation import sync_agda_290rc3 as sync

DOCS = Path(__file__).resolve().parent


def importer():
    spec = importlib.util.spec_from_file_location('full_agda_importer', DOCS/'import_agda_manual.py')
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class FullManualCycle32(unittest.TestCase):
    def test_version_is_pinned_and_local_urls_rejected(self):
        self.assertIn('/en/v2.9.0-rc3/',sync.ROOT)
        self.assertIsNone(sync.local_path('https://example.com/en/v2.9.0-rc3/index.html'))
        self.assertIsNone(sync.local_path(sync.ROOT+'../../private.html'))
        self.assertIsNone(sync.local_path(sync.ROOT+'_static/script.js',asset=True))
        self.assertEqual(sync.local_path(sync.ROOT+'language/cubical.html#types'), 'language/cubical.html')
        self.assertEqual(sync.local_path(sync.ROOT+'_images/cube.svg',asset=True),'_images/cube.svg')

    def test_crawler_acquires_all_pages_and_images(self):
        total=81
        index='<html><main><h1>Agda</h1>'+''.join(
            f'<a href="language/chapter-{i:03}.html">Chapter {i}</a>' for i in range(total))+'</main></html>'
        requested=[]
        def get(url, **kwargs):
            requested.append(url)
            if url.endswith('index.html'):return index.encode()
            if url.endswith('cube.svg'):return b'<svg/>'
            if re.search(r'/language/chapter-\d{3}\.html$',url):
                return b'<main><h1>Chapter</h1><img src="../_images/cube.svg"></main>'
            raise RuntimeError(url)
        pages,images=sync.crawl_release(retrieve=get,verbose=False)
        self.assertEqual(len(pages),total+1)
        self.assertEqual(len(images),1)
        self.assertTrue(all('.html' in key for key in pages))
        self.assertIn('_images/cube.svg',images)
        self.assertTrue(all(x.startswith(sync.ROOT) for x in requested))

    def test_official_archive_validation_counts_html_not_assets(self):
        stream=BytesIO()
        with ZipFile(stream,'w') as z:
            z.writestr('agda/index.html','<main>Index</main>')
            for i in range(90):z.writestr(f'agda/_static/file-{i}.png','x')
        self.assertFalse(sync.valid_html_zip(stream.getvalue()))
        stream=BytesIO()
        with ZipFile(stream,'w') as z:
            for i in range(81):z.writestr(f'agda/chapter-{i:03}.html', '<main><p>Chapter</p></main>')
            z.writestr('agda/index.html','<main>Index</main>')
        self.assertTrue(sync.valid_html_zip(stream.getvalue()))

    def test_importer_covers_extra_chapters_with_author_credit_and_original_code(self):
        module=importer()
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp)
            manual=base/'manual';manual.mkdir()
            first={'path':'index.html','title':'Welcome to Monad’s documentation!','group':'Welcome'}
            second={'path':'getting-started/what-is-monad.html','title':'What is Monad?','group':'Getting Started'}
            third={'path':'language/cubical.html','title':'Cubical','group':'Language Reference'}
            catalog={'manual':'mark','upstream':{'project':'Agda'},'pages':[first,second,third]}
            (manual/'catalog.json').write_text(json.dumps(catalog))
            (manual/'index.html').write_text('<div class="document"><main role="main"><h1>OLD</h1></main></div>')
            archive=base/'agda.zip'
            with ZipFile(archive,'w') as z:
                z.writestr('html/index.html','''<html><body><div role="main"><h1>Agda guide</h1>
                  <a href="getting-started/what-is-agda.html">What is Agda?</a>
                  <a href="language/cubical.html">Cubical</a></div></body></html>''')
                z.writestr('html/getting-started/what-is-agda.html','''<html><body><main role="main"><section>
                  <h1>What is Agda?</h1><p>Agda is a language.</p>
                  <pre><code>Agda → Agda</code></pre>
                  <script>alert("no")</script>
                  <a href="../language/cubical.html#interval">Cubical</a></section></main></body></html>''')
                z.writestr('html/language/cubical.html','''<html><body><main role="main"><section id="interval">
                  <h1>Cubical</h1><p>Agda allows paths.</p><img src="../_images/cube.svg" onerror="bad()"></section>
                  </main></body></html>''')
                z.writestr('html/language/auxiliary.html','''<html><body><main role="main"><h1>Extra</h1>
                  <p>Agda aux reference.</p></main></body></html>''')
                z.writestr('html/_images/cube.svg','<svg viewBox="0 0 5 5"/>')
            args=['import_agda_manual.py',str(archive),'--replace']
            with patch.object(module,'MANUAL',manual),patch.object(sys,'argv',args),redirect_stdout(StringIO()):
                self.assertEqual(module.main(),0)
            html=(manual/'getting-started/what-is-monad.html').read_text()
            self.assertIn('Monad is a language',html)
            self.assertIn('Agda → Agda',html)
            self.assertNotIn('<script>',html)
            self.assertIn('/documentation/reference/mark/language/cubical.html#interval',html)
            self.assertIn('upstream authors retain copyright',html)
            self.assertIn('team.html',html)
            self.assertTrue((manual/'_images/cube.svg').is_file())
            self.assertTrue((manual/'_before_agda_import/index.html').is_file())
            catalog=json.loads((manual/'catalog.json').read_text())
            self.assertEqual(len(catalog['pages']),4)
            self.assertGreaterEqual(catalog['upstream']['imported_pages'],3)
            self.assertIn('language/auxiliary.html',[p['path'] for p in catalog['pages']])
            self.assertEqual(manual_catalog(base/'compiled',manual)['imported_pages'],4)
            self.assertIn('Monad', (manual/'language/cubical.html').read_text())
            result=search_manual(manual,'Monad')
            self.assertEqual(result['pages'],4)

    def test_no_replace_does_not_destroy_authored_pages(self):
        module=importer()
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp)
            manual=base/'manual';manual.mkdir()
            (manual/'catalog.json').write_text(json.dumps({'pages':[
                {'path':'index.html','title':'Monad Docs','group':'Welcome'}]}))
            (manual/'index.html').write_text('CUSTOM USER TEXT')
            archive=base/'agda.zip'
            with ZipFile(archive,'w') as z:z.writestr('root/index.html','<main role="main"><h1>Agda</h1></main>')
            args=['import_agda_manual.py',str(archive)]
            with patch.object(module,'MANUAL',manual),patch.object(sys,'argv',args),redirect_stdout(StringIO()):
                self.assertEqual(module.main(),0)
            self.assertEqual((manual/'index.html').read_text(),'CUSTOM USER TEXT')

    def test_license_and_interface_quality_guards(self):
        copyright=(DOCS/'manual/AGDA-LICENSE.txt').read_text()
        self.assertIn('Permission is hereby granted',copyright)
        self.assertIn('Copyright (c)',copyright)
        app=(DOCS/'src/features/manual/ManualApp.tsx').read_text()
        parser=(DOCS/'src/features/manual/manual-document.ts').read_text()
        self.assertIn("panel==='shelf'",app)
        self.assertIn('restoreRef.current',app)
        self.assertIn('case \'b\':toggleCurrent();',app)
        self.assertIn("panel==='outline'",app)
        self.assertIn('manual-code-label',parser)
        self.assertIn('manual-table-scroll',parser)
        self.assertIn('manual-heading-link',parser)
        self.assertIn('manual-token--keyword',parser)
        self.assertNotIn('<iframe',app)
        self.assertTrue((DOCS/'assets/manual-react.js').is_file())


if __name__ == '__main__': unittest.main()
