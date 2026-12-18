"""Cycle 14: executable contracts for source folding and the REPL.

These tests distinguish an executable frontend from a connected compiler REPL.
No code evaluation is performed by the documentation server.
"""
from __future__ import annotations
import json
import shutil
import subprocess
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent


@unittest.skipUnless(shutil.which('node'), 'Node.js needed for pure JS contracts')
class PureContractsTests(unittest.TestCase):
    def node(self, program: str):
        completed = subprocess.run(['node', '-e', program], cwd=ROOT, capture_output=True,
                                   text=True, timeout=15)
        self.assertEqual(completed.returncode, 0, completed.stderr)

    def test_comment_sections_preserve_unicode_lines_and_symbol_locations(self):
        self.node(r'''
const a=require('node:assert/strict');
const p=require('./source-sections.js');
const src=';;; FiniteMap.mon --- Intro\n:author Laluxx\n;;; Commentary:\n Every mapping\n   f : Fin n → Fin m\n   im(f) ≔ ∃ y\n\n;;; Code:\nmodule Data.FiniteMap where\nidentity : ∀ A → A → A\nidentity _ x = x\n\n;;; II. Inverses\nnot : Bool → Bool\nnot t = f';
const sections=p.parse(src);a.equal(sections.length,4);
a.deepEqual(sections.map(s=>s.startLine),[1,3,8,13]);
a.deepEqual(sections.map(s=>s.endLine),[2,7,12,15]);
a.equal(sections[1].notes.some(x=>x.text.includes('∃')),true);
a.equal(sections[2].code.some(x=>x.text.includes('identity _ x')),true);
a.equal(sections[2].symbols.find(x=>x.name==='identity').line,10);
a.equal(p.search(sections,'inverse')[0].title,'II. Inverses');
a.equal(p.parse(src).map(s=>s.code.map(r=>r.text).join('\n')).join('\n').includes(';;;'),false);
''')

    def test_repl_evaluation_validation_and_no_code_execution(self):
        self.node(r'''
const a=require('node:assert/strict');
const c=require('./repl-contract.js');
a.equal(c.normalizeMode('core'),'core');a.equal(c.normalizeMode('javascript'),null);
a.deepEqual(c.evaluateRequest('wisp','∀ x → x','r1'),{contract:c.VERSION,mode:'wisp',code:'∀ x → x',id:'r1'});
a.throws(()=>c.evaluateRequest('host',' ','r1'),/Empty/);
a.throws(()=>c.evaluateRequest('host','x'.repeat(33000),'r1'),/32768/);
a.throws(()=>c.evaluateRequest('host','x','../x'),/request ID/);
a.equal(c.responseIsValid({contract:c.VERSION,id:'r1',ok:false,error:{code:'REPL_NOT_CONNECTED',message:'Not connected'}},'r1'),true);
a.equal(c.responseIsValid({contract:c.VERSION,id:'r2',ok:false,error:{code:'REPL_NOT_CONNECTED'}},'r1'),false);
''')

class ReplHttpBoundaryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            from .serve import DocumentationHandler
        except ImportError:
            from serve import DocumentationHandler
        cls.server=ThreadingHTTPServer(('127.0.0.1',0),DocumentationHandler)
        cls.thread=threading.Thread(target=cls.server.serve_forever,daemon=True)
        cls.thread.start()
        cls.base=f'http://127.0.0.1:{cls.server.server_port}'

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown();cls.server.server_close();cls.thread.join(timeout=5)

    def request(self, path, data=None):
        request=urllib.request.Request(self.base+path,data=data,
            headers={'Content-Type':'application/json'} if data else {})
        try:
            with urllib.request.urlopen(request,timeout=5) as reply:
                return reply.status,json.loads(reply.read())
        except urllib.error.HTTPError as error:
            return error.code,json.loads(error.read())

    def test_capabilities_never_advertise_a_fake_evaluator(self):
        status, data=self.request('/__api/repl/capabilities')
        self.assertEqual(status,200)
        self.assertEqual(data['contract'],'monad.repl.v1')
        self.assertFalse(data['available'])
        self.assertEqual(data['modes'],['host','core','wisp'])

    def test_evaluation_explicitly_declines_without_running_code(self):
        code=json.dumps({'contract':'monad.repl.v1','mode':'host',
                         'code':'__import__("os").system("touch /tmp/should-not-exist")',
                         'id':'example-14'}).encode()
        status,data=self.request('/__api/repl/evaluate',code)
        self.assertEqual(status,501)
        self.assertFalse(data['ok'])
        self.assertEqual(data['id'],'example-14')
        self.assertEqual(data['error']['code'],'REPL_NOT_CONNECTED')

    def test_invalid_mode_rejected_without_execution(self):
        status,data=self.request('/__api/repl/evaluate',json.dumps({
            'contract':'monad.repl.v1','mode':'python','code':'print(42)','id':'id'}).encode())
        self.assertEqual(status,400)
        self.assertEqual(data['error']['code'],'INVALID_REQUEST')


if __name__ == '__main__':
    unittest.main()

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None


@unittest.skipUnless(sync_playwright and shutil.which('chromium'),
                     'Optional offline Chromium interaction tests')
class Cycle14BrowserTests(unittest.TestCase):
    def test_source_folding_and_repl_error_are_real_interactions(self):
        with sync_playwright() as tool:
            browser=tool.chromium.launch(executable_path=shutil.which('chromium'),
                headless=True,args=['--no-sandbox','--disable-dev-shm-usage'])
            try:
                page=browser.new_page(viewport={'width':1200,'height':800})
                errors=[]
                page.on('pageerror',lambda error:errors.append(str(error)))
                page.set_content('''<!doctype html><body><section id="source-comment-headings">
                  <div class="source-comment-headings-bar"></div>
                  <div id="source-comment-headings-list"></div></section>
                  <div id="source" class="code-surface"><div class="source-text-wrap">
                  <textarea id="source-text"></textarea></div></div>
                  <button data-repl-launch="core">Open REPL</button></body>''')
                page.evaluate('''() => {window.fetch=async (url,options={}) => {
                  const path=String(url);const id=options.body?JSON.parse(options.body).id:null;
                  const data=path.includes('capabilities')?{contract:'monad.repl.v1',available:false}
                    :{contract:'monad.repl.v1',ok:false,id,error:{code:'REPL_NOT_CONNECTED',message:'No runtime'}};
                  return {ok:!id,status:id?501:200,json:async()=>data};
                }}''')
                for script in ('emacs-keymap.js','monad-syntax.js','source-sections.js',
                               'editor-comment-headings.js','repl-contract.js','repl-workspace.js'):
                    page.add_script_tag(content=(ROOT/script).read_text('utf8'))
                fixture=(';;; FiniteMap.mon --- proof\n:author Laluxx\n'
                    ';;; Commentary:\n Every map has an image.\n'
                    '   im(f) ≔ ∃ x, f x\n'
                    ';;; Code:\nmodule Proof where\nproof : Bool\nproof = t')
                page.evaluate('''text => {const el=document.getElementById('source-text');
                  el.value=text;MonadCommentHeadings.sync({text,currentPath:'core/FiniteMap.mon',readMode:true});}''',fixture)
                self.assertEqual(page.locator('.source-structured-chapter').count(),3)
                self.assertEqual(page.locator('.source-structured-equation').count(),1)
                page.locator('.source-outline-control',has_text='Fold all').click()
                self.assertEqual(page.locator('[aria-expanded="true"].source-structured-heading').count(),0)
                page.locator('.source-outline-control',has_text='Expand all').click()
                self.assertEqual(page.locator('[aria-expanded="true"].source-structured-heading').count(),3)
                page.locator('.source-symbol-button',has_text='proof').first.click()
                self.assertNotIn('source-structured-active',page.locator('#source').get_attribute('class'))
                self.assertEqual(page.locator('#source-text').input_value(),fixture)
                page.locator('[data-repl-launch]').click()
                page.locator('.repl-input').fill('proof')
                page.locator('.repl-submit').click()
                page.wait_for_timeout(150)
                self.assertIn('No runtime',page.locator('.repl-transcript').inner_text())
                self.assertFalse(errors,errors)
            finally:
                browser.close()
