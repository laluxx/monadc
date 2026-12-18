"""Cycle 29 contracts, extended for the Cycle 31 Agda-aligned catalog."""
from __future__ import annotations

from html.parser import HTMLParser
import json
from pathlib import Path
import re
import tempfile
import unittest

from documentation.manual_catalog import manual_catalog, active_manual_root
from documentation.manual_search import search_manual

ROOT=Path(__file__).resolve().parent
STARTER=ROOT/'manual'


class LocalLinks(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links=[]
        self.ids=[]
        self.headings=0

    def handle_starttag(self, tag, attrs):
        attrs=dict(attrs)
        if tag=='a' and attrs.get('href'):
            self.links.append(attrs['href'])
        if 'id' in attrs:self.ids.append(attrs['id'])
        if tag=='h1':self.headings+=1


class ReaderCycle29Tests(unittest.TestCase):
    def test_all_seed_pages_exist_and_are_navigable(self):
        entries=json.loads((STARTER/'catalog.json').read_text())['pages']
        self.assertGreaterEqual(len(entries),65)
        self.assertEqual(len({entry['path'] for entry in entries}),len(entries))
        paths={entry['path'] for entry in entries}
        self.assertIn('index.html',paths)
        for entry in entries:
            file=STARTER/entry['path']
            with self.subTest(page=entry['path']):
                self.assertTrue(file.is_file())
                html=file.read_text()
                self.assertIn('class="document"',html)
                self.assertNotIn('>Agda<',html)
                parser=LocalLinks();parser.feed(html)
                self.assertEqual(parser.headings,1)
                self.assertEqual(len(parser.ids),len(set(parser.ids)))
                for link in parser.links:
                    if link.startswith('/documentation/reference/mark/'):
                        path=link.removeprefix('/documentation/reference/mark/').split('#')[0]
                        self.assertTrue((STARTER/path).is_file(), f"Broken local chapter link: {path}")

    def test_catalog_follows_generated_mark_when_present(self):
        with tempfile.TemporaryDirectory() as tmp:
            compiled=Path(tmp)/'compiled';compiled.mkdir()
            current=manual_catalog(compiled,STARTER)
            self.assertEqual(current['source'],'starter')
            self.assertEqual(current['count'],len(json.loads((STARTER/'catalog.json').read_text())['pages']))
            (compiled/'index.html').write_text('<div class="document"><h1>Real Mark output</h1></div>')
            root,kind=active_manual_root(compiled,STARTER)
            self.assertEqual(root,compiled)
            self.assertEqual(kind,'mark')
            data=manual_catalog(compiled,STARTER)
            self.assertEqual(data['source'],'mark')
            self.assertEqual(data['count'],1)
            self.assertEqual(data['pages'][0]['title'],'Real Mark output')

    def test_search_index_and_deep_links(self):
        result=search_manual(STARTER,'Monad')
        self.assertEqual(result['pages'],len(json.loads((STARTER/'catalog.json').read_text())['pages']))
        self.assertTrue(result['results'])
        self.assertTrue(all((STARTER / hit['path']).is_file() for hit in result['results']))
        scoped=search_manual(STARTER,'compiler',scope='overview.html')
        self.assertEqual(scoped['scope'],'overview.html')
        self.assertTrue(all(hit['path']=='overview.html' for hit in scoped['results']))
        with self.assertRaises(ValueError):
            search_manual(STARTER,'Monad',scope='../secrets.html')

    def test_only_one_ui_owner_and_stable_route(self):
        page=(ROOT/'reader.html').read_text()
        self.assertIn('id="manual-react-root"',page)
        self.assertIn('assets/manual-react.js',page)
        self.assertNotIn('manual-reader.js',page)
        self.assertNotIn('<iframe',page)
        self.assertNotIn('querySelector', (ROOT/'manual-reader.js').read_text())
        source=(ROOT/'src/main.tsx').read_text()
        self.assertIn('if(manualRoot)',source)
        self.assertIn('createRoot(manualRoot).render(<ManualApp/>);',source)
        self.assertIn('reader_catalog(', (ROOT/'serve.py').read_text())
        self.assertIn('reader_document_path(', (ROOT/'serve.py').read_text())
        self.assertIn('/__api/manual/catalog', (ROOT/'serve.py').read_text())


if __name__=='__main__':unittest.main()
