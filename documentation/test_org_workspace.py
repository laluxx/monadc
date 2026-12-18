"""Cycle 4: Org source contracts, Emacs commands and buffer integration.

Uses local fixtures and a loopback HTTP server; no Wikimedia network required.
"""
from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import tempfile
import threading
import unittest
import urllib.error
import urllib.parse
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

from documentation import org_contract, serve, apply_org_migration


class OrgContractTests(unittest.TestCase):
    def test_org_sections_links_todo_tags_and_distinct_ids(self):
        source = '''#+TITLE: Formal Proofs
#+DESCRIPTION: Unicode foundations
* TODO Proof :math:lemma:
:PROPERTIES:
:CUSTOM_ID: lemma-proof
:END:
Link [[wiki:Lambda_calculus][λ-calculus]], [[info:emacs#Top][Info]] and [[command:Info-next][Next]].
** Detail
A formula =Σ x → λ y= and [[color:math][𝒫]].
** Detail
#+BEGIN_SRC monad
id : ∀ A → A
#+END_SRC
'''
        model = org_contract.parse_org(source, 'documentation/proof.org')
        self.assertEqual(model['format'], 'monad.org.v1')
        self.assertEqual(model['metadata']['title'], 'Formal Proofs')
        self.assertEqual([h['id'] for h in model['headings']], ['lemma-proof', 'detail', 'detail-2'])
        self.assertEqual(model['blocks'][0]['todo'], 'TODO')
        self.assertEqual(model['blocks'][0]['tags'], ['math', 'lemma'])
        links = [x for b in model['blocks'] for x in b.get('inlines', []) if x['type'] == 'link']
        self.assertEqual([x['target'] for x in links], ['wiki:Lambda_calculus','info:emacs#Top','command:Info-next','color:math'])
        self.assertEqual([x['text'] for x in model['blocks'] if x['type']=='src'], ['id : ∀ A → A'])

    def test_inert_source_and_bounded_size(self):
        model = org_contract.parse_org('* <script>alert(1)</script>\n[[javascript:alert(1)][Run]]')
        self.assertIn('<script>alert(1)</script>', model['headings'][0]['title'])
        self.assertEqual(model['blocks'][1]['inlines'][0]['target'], 'javascript:alert(1)')
        with self.assertRaises(ValueError):
            org_contract.parse_org('x' * (org_contract.MAX_SOURCE_BYTES + 1))

    def test_every_owned_markdown_has_org_counterpart_and_dry_run_is_non_destructive(self):
        for file in apply_org_migration.FIRST_PARTY:
            self.assertTrue((apply_org_migration.ROOT / file).with_suffix('.org').is_file(), file)
        originals = {
            name: (apply_org_migration.ROOT / name).read_bytes()
            for name in apply_org_migration.FIRST_PARTY
            if (apply_org_migration.ROOT / name).is_file()
        }
        records = apply_org_migration.run()
        self.assertEqual({name for name, _ in records}, set(apply_org_migration.FIRST_PARTY))
        self.assertTrue(all(status != 'retired; Org replacement kept' for _, status in records))
        self.assertEqual(
            {
                name: (apply_org_migration.ROOT / name).read_bytes()
                for name in originals
            },
            originals,
        )

    def test_migration_preserves_edited_markdown(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            (root/'README.md').write_text('edited original')
            (root/'README.org').write_text('#+TITLE: New')
            with patch.object(apply_org_migration, 'ROOT', root), patch.object(apply_org_migration,'FIRST_PARTY', ('README.md',)):
                records=apply_org_migration.run(apply=True)
                self.assertEqual(records[0][1], 'modified since baseline, retained')
                self.assertTrue((root/'README.md').exists())


class OrgHttpTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server=ThreadingHTTPServer(('127.0.0.1',0),serve.DocumentationHandler)
        cls.thread=threading.Thread(target=cls.server.serve_forever,daemon=True)
        cls.thread.start()
        cls.base=f'http://127.0.0.1:{cls.server.server_port}'

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown();cls.server.server_close();cls.thread.join(timeout=2)

    def request(self,path):
        try:
            with urllib.request.urlopen(self.base+path,timeout=8) as response:
                return response.status,json.load(response)
        except urllib.error.HTTPError as error:
            return error.code,json.load(error)

    def test_org_hypertext_endpoint_loads_canonical_org(self):
        status,data=self.request('/__api/org/render?'+urllib.parse.urlencode({'path':'documentation/org-web-contract.org'}))
        self.assertEqual(status,200)
        self.assertEqual(data['format'],'monad.org.v1')
        self.assertTrue(any(unit['type']=='link' and unit['target'].startswith('wiki:')
                            for block in data['blocks']
                            for unit in (block.get('inlines', []) + [part for item in block.get('items', []) for part in item])))

    def test_org_endpoint_rejects_escape_and_wrong_extension(self):
        for path in ('/etc/passwd','documentation/../README.md','documentation/README.md',
                     'documentation/../../etc/passwd','documentation/org-web-contract.org/..',
                     'documentation/%00evil.org'):
            with self.subTest(path=path):
                query=urllib.parse.urlencode({'path':path})
                code,_=self.request('/__api/org/render?'+query)
                self.assertIn(code,(400,404))


@unittest.skipUnless(shutil.which('node'),'Node.js is required for the JavaScript key contracts')
class EmacsKeyMapTests(unittest.TestCase):
    def run_js(self,script):
        result=subprocess.run(['node','-e',script],cwd=Path(__file__).parent,
                              capture_output=True,text=True,check=True,timeout=15)
        return result.stdout

    def test_native_emacs_grammar_and_window_tree(self):
        self.run_js(r'''
const assert=require('node:assert/strict');
const keys=require('./emacs-keymap.js');
for(const item of ['C-x 2','C-x 3','C-x 0','C-x 1','C-x o','C-x +','C-x ^','C-x -','M-v','C-v','C-c C-l','<f12>','C-M-λ'])assert.equal(keys.valid(item),true,item);
for(const item of ['',' C-x 2','C-x 2 ','C-C-x','C-x  2','C-z-unknown','<bad space>'])assert.equal(keys.valid(item),false,item);
assert.equal(keys.stripModifiers('A-C-M-λ'),'λ');
''')
        self.assertIn('splitWorkspace', (Path(__file__).parent/'src/systems/workspace/pane-model.ts').read_text())

    def test_project_wide_named_commands_have_executable_callbacks(self):
        output=self.run_js(r'''
const assert=require('node:assert/strict');
const keymap=require('./emacs-keymap.js');
const field={readOnly:false,disabled:false,addEventListener:()=>{},value:'',selectionStart:0,selectionEnd:0};
global.document={body:{dataset:{page:'editor'}},querySelectorAll:()=>[],
  querySelector:s=>s==='#source-text'?field:s==='#current-path'?{textContent:'documentation/README.org'}:null};
global.location={href:'http://localhost/documentation/info.html',search:''};
global.window={MonadEmacsKeys:keymap, addEventListener:()=>{}};
require('./workspace-commands.js');
const all=window.MonadEmacsKeys.availableCommands();
assert.ok(all.length>=100,`Only ${all.length} registered commands`);
assert.ok(all.every(a=>typeof a.run==='function'&&a.command&&a.description));
assert.ok(all.some(a=>a.command==='org-wikipedia-annotate'));
assert.ok(all.some(a=>a.command==='org-insert-command-link'));
assert.ok(all.some(a=>a.command==='wikipedia-at-point'));
assert.ok(all.some(a=>a.command==='switch-to-prev-buffer'));
console.log(all.length);
''')
        self.assertGreaterEqual(int(output.strip()),65)

    def test_org_link_targets_are_safely_typed(self):
        self.run_js(r'''
const assert=require('node:assert/strict');
const org=require('./org-surface.js');
assert.deepEqual(org.resolveLink('wiki:Lambda_calculus'),{type:'wiki',value:'Lambda calculus'});
assert.deepEqual(org.resolveLink('info:emacs#Top'),{type:'info',value:'emacs#Top'});
assert.deepEqual(org.resolveLink('file:../README.org','documentation/blog/README.org'),{type:'org',value:'documentation/README.org',fragment:''});
assert.equal(org.resolveLink('file:../../../etc/passwd','documentation/blog/README.org'),null);
assert.equal(org.resolveLink('javascript:alert(1)'),null);
assert.equal(org.resolveLink('file:/etc/passwd','documentation/README.org'),null);
assert.equal(org.resolveLink('file:foo\\bar.org','documentation/README.org'),null);
''')


if __name__=='__main__': unittest.main()
