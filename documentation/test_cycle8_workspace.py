"""Cycle 8: live shared-buffer movement, Winner window history, completion.

Includes real Chromium keyboard and DOM tests with local in-memory API fixtures;
no external server, Wikipedia download, or compiler checkout required.
"""
from __future__ import annotations

import asyncio
import re
import shutil
import subprocess
import unittest
from pathlib import Path

from documentation import info_backend, org_contract

ROOT = Path(__file__).parent


@unittest.skipUnless(shutil.which('node'), 'Node.js not installed')
class MinibufferContractTests(unittest.TestCase):
    def node(self, code):
        process = subprocess.run(['node', '-e', code], cwd=ROOT, capture_output=True,
                                 text=True, timeout=12, check=False)
        self.assertEqual(process.returncode, 0, process.stderr)

    def test_unicode_fuzzy_matching_ranking_and_stability(self):
        self.node(r'''
const assert=require('node:assert/strict');
const C=require('./minibuffer-completion.js');
const entries=[{label:'Info-next',detail:'Next node'},
 {label:'Info-find-node',detail:'Visit Info node'},
 {label:'Info-index',detail:'Index search'},
 {label:'λ-calculus',detail:'Unicode binder'},
 {label:'Γ ⊢ t : A',detail:'Proof judgment'}];
assert.equal(C.rank(entries,'info next')[0].label,'Info-next');
assert.equal(C.rank(entries,'infonext')[0].label,'Info-next');
assert.equal(C.rank(entries,'λ calc')[0].label,'λ-calculus');
assert.equal(C.rank(entries,'Γ ⊢')[0].label,'Γ ⊢ t : A');
assert.deepEqual(C.rank(entries,'alien tokens'),[]);
assert.deepEqual(C.rank(entries,'',2),entries.slice(0,2));
assert.equal(C.commonPrefix(['Info-next','Info-node']),'Info-n');
assert.equal(C.commonPrefix(['abc','abd','abc']),'ab');
assert.equal(C.score('Info-next','','Info-next')<C.score('Info-next','','next'),true);
''')

    def test_bounded_minibuffer_history_and_draft_restoration(self):
        self.node(r'''
const assert=require('node:assert/strict');
const h=require('./minibuffer-completion.js').history(3);
h.record('abc');h.record('def');h.record('abc');
assert.deepEqual(h.items(),['abc','def']);
assert.equal(h.move(-1,'draft'),'abc');
assert.equal(h.move(-1,'draft'),'def');
assert.equal(h.move(1,'draft'),'abc');
assert.equal(h.move(1,'draft'),'draft');
h.record('ghi');h.record('jkl');assert.deepEqual(h.items(),['jkl','ghi','abc']);
''')

    @unittest.skip('Retired Info DOM/window system; superseded by test_cycle24_info_react_and_panes')
    def test_documented_winner_and_buffer_keybindings_executable(self):
        js=(ROOT/'info-reader.js').read_text('utf8')
        for term in ('C-c <left>', 'C-c <right>', 'C-x 4 b',
                     'C-x <left>', 'C-x <right>'):
            self.assertIn(term,js)
        html=(ROOT/'info.html').read_text('utf8')
        self.assertIn('src="minibuffer-completion.js"',html)
        self.assertLess(html.index('minibuffer-completion.js'),html.index('info-reader.js'))


try:
    from playwright.async_api import async_playwright
except ImportError:
    async_playwright = None


@unittest.skipUnless(async_playwright is not None and shutil.which('chromium'),
                     'Optional Playwright/Chromium browser tests')
class SharedWorkspaceBrowserTests(unittest.TestCase):
    @unittest.skip('Retired Info DOM/window system; superseded by test_cycle24_info_react_and_panes')
    def test_window_configuration_and_cross_window_buffer_identity(self):
        manual=info_backend.load('monad-reader',
            {'monad-reader':(ROOT/'info'/'monad-reader.info',)})
        data={node.name:{'node':node.public('monad-reader',idx+1,len(manual.nodes)),
                          'title':manual.title,'toc':manual.toc(),
                          'order_prev':None,'order_next':None}
              for idx,node in enumerate(manual.nodes)}
        org=org_contract.parse_org((ROOT/'org-web-contract.org').read_text('utf8'),
                                    'documentation/org-web-contract.org')
        async def verify():
            async with async_playwright() as playwright:
                browser=await playwright.chromium.launch(
                    executable_path=shutil.which('chromium'),headless=True,
                    args=['--no-sandbox','--disable-dev-shm-usage'])
                try:
                    page=await browser.new_page(viewport={'width':1400,'height':900})
                    errors=[]
                    page.on('pageerror',lambda error:errors.append(str(error)))
                    html=(ROOT/'info.html').read_text('utf8')
                    html=re.sub(r'<script\b[^>]*>.*?</script>','',html,flags=re.I|re.S)
                    html=re.sub(r'<link\b[^>]*rel="stylesheet"[^>]*>','',html,flags=re.I|re.S)
                    await page.set_content(html,wait_until='domcontentloaded')
                    await page.evaluate('''({pages,org})=>{
                      const store=new Map();
                      Object.defineProperty(window,'localStorage',{configurable:true,value:{
                        getItem:k=>store.get(k)||null,setItem:(k,v)=>store.set(k,String(v))}});
                      history.replaceState=()=>{};history.pushState=()=>{};
                      window.fetch=async url=>{
                        const uri=new URL(String(url),'http://localhost');let data;
                        if(uri.pathname==='/__api/info/manuals')data={manuals:[{id:'monad-reader'}],has_dir:false};
                        else if(uri.pathname==='/__api/info/node')data=pages[uri.searchParams.get('node')||'Top'];
                        else if(uri.pathname==='/__api/org/render')data=org;
                        else if(uri.pathname==='/__api/wiki/search')data={ready:false,results:[]};
                        else data={error:'Unknown API: '+uri.pathname};
                        return {ok:!!data&&!data.error,status:data?.error?404:200,json:async()=>structuredClone(data)};
                      };
                    }''',{'pages':data,'org':org})
                    for css in ('info-reader.css','emacs-keys.css','workspace-commands.css',
                                'buffer-workspace.css','wiki-context.css','emacs-help.css'):
                        await page.add_style_tag(content=(ROOT/css).read_text('utf8'))
                    for js in ('emacs-keymap.js','workspace-commands.js','info-windows.js','info-buffer-state.js',
                               'info-window-layout.js','info-rich-text.js','minibuffer-completion.js',
                               'info-reader.js','wiki-core.js','org-surface.js',
                               'buffer-workspace.js','wiki-context.js','emacs-help.js','info-fluent.js'):
                        await page.add_script_tag(content=(ROOT/js).read_text('utf8'))
                    await page.evaluate("MonadInfo.navigate({manual:'monad-reader',node:'Top'})")
                    await page.wait_for_timeout(100)
                    # Split. An Org buffer in right window must retain its exact DOM node.
                    await page.keyboard.press('Control+x');await page.keyboard.press('3')
                    self.assertEqual(await page.locator('.info-window-pane').count(),2)
                    await page.keyboard.press('Control+x');await page.keyboard.press('o')
                    await page.evaluate("MonadBuffers.openOrg('documentation/org-web-contract.org')")
                    await page.wait_for_timeout(110)
                    first=await page.evaluate('''()=>{
                      const pane=MonadInfo.selectedWindow();const view=MonadBuffers.session().active;
                      window.__orgNode=view.shell;view.content.dataset.marker='original';
                      return {id:view.id,count:MonadBuffers.bufferCount(),selected:pane.shell.dataset.selected};
                    }''')
                    self.assertEqual(first['count'],1)
                    self.assertEqual(await page.locator('.monad-org-paper:visible').count(),1)
                    # Cross the split. Select Org from another window with C-x b.
                    await page.keyboard.press('Control+x');await page.keyboard.press('o')
                    await page.keyboard.press('Control+x');await page.keyboard.press('b')
                    await page.locator('.monad-buffer-switch-dialog input').fill('org')
                    await page.locator('.monad-buffer-switch-dialog input').press('Enter')
                    self.assertTrue(await page.evaluate('''()=>
                      MonadBuffers.session().active.shell===window.__orgNode &&
                      MonadBuffers.session().active.content.dataset.marker==='original'
                    '''))
                    self.assertEqual(await page.locator('.monad-buffer[data-buffer="org"]:visible').count(),1)
                    self.assertEqual(await page.evaluate('MonadBuffers.bufferCount()'),1)
                    # `q` hides, rather than kills, the buffer; it remains selectable.
                    await page.keyboard.press('q')
                    self.assertEqual(await page.evaluate('MonadBuffers.bufferCount()'),1)
                    await page.keyboard.press('Control+x');await page.keyboard.press('b')
                    await page.locator('.monad-buffer-switch-dialog input').fill('org')
                    await page.locator('.monad-buffer-switch-dialog input').press('Enter')
                    self.assertTrue(await page.evaluate('MonadBuffers.session().active.shell===window.__orgNode'))
                    # Winner undo/redo restores the actual split tree and pane models.
                    await page.keyboard.press('Control+x');await page.keyboard.press('1')
                    self.assertEqual(await page.locator('.info-window-pane').count(),1)
                    await page.keyboard.press('Control+c');await page.keyboard.press('ArrowLeft')
                    self.assertEqual(await page.locator('.info-window-pane').count(),2)
                    await page.keyboard.press('Control+c');await page.keyboard.press('ArrowRight')
                    self.assertEqual(await page.locator('.info-window-pane').count(),1)
                    # C-x 4 b must really select a buffer in another window.
                    await page.keyboard.press('Control+x');await page.keyboard.press('4');await page.keyboard.press('b')
                    self.assertEqual(await page.locator('.info-window-pane').count(),2)
                    self.assertEqual(await page.locator('.monad-buffer-switch-dialog[open]').count(),1)
                    await page.locator('.monad-buffer-switch-dialog input').fill('org')
                    await page.locator('.monad-buffer-switch-dialog input').press('Enter')
                    self.assertTrue(await page.evaluate('MonadBuffers.session().active.shell===window.__orgNode'))
                    # Repeated buffer cycling walks the whole MRU ring,
                    # rather than oscillating between the most recent pair.
                    await page.evaluate('''()=>{
                      MonadBuffers.openHelp('*Cycle-A*',content=>{content.textContent='first'});
                      MonadBuffers.openHelp('*Cycle-B*',content=>{content.textContent='second'});
                    }''')
                    await page.keyboard.press('Control+x');await page.keyboard.press('ArrowLeft')
                    self.assertEqual(await page.evaluate('MonadBuffers.session().active.label'),'*Cycle-A*')
                    await page.keyboard.press('Control+x');await page.keyboard.press('ArrowLeft')
                    self.assertEqual(await page.evaluate('MonadBuffers.session().active.kind'),'org')
                    await page.keyboard.press('Control+x');await page.keyboard.press('ArrowRight')
                    self.assertEqual(await page.evaluate('MonadBuffers.session().active.label'),'*Cycle-A*')
                    # M-x fuzzy matching, physical C-p / C-n and Tab completion.
                    await page.keyboard.press('Alt+x')
                    await page.locator('#info-command-input').fill('winnerun')
                    self.assertGreater(await page.locator('.info-command-row').count(),0)
                    await page.locator('#info-command-input').press('Escape')
                    self.assertEqual(await page.locator('.info-window-pane').count(),2)
                    self.assertFalse(errors,errors)
                finally:
                    await browser.close()
        asyncio.run(verify())


if __name__=='__main__':unittest.main()
