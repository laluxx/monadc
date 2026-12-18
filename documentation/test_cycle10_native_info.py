"""Cycle 10: shared native Info buffers, per-window point, global mark ring.

Contract tests run in Node without a browser. Browser tests use genuine GNU
Info fixtures and synthetic local API responses, with no internet dependency.
"""
from __future__ import annotations
import asyncio
import re
import shutil
import subprocess
import unittest
from pathlib import Path
from documentation import info_backend

ROOT=Path(__file__).parent

@unittest.skipUnless(shutil.which('node'), 'Node.js required')
class SharedInfoContractTests(unittest.TestCase):
    def node(self,code):
        result=subprocess.run(['node','-e',code],cwd=ROOT,text=True,capture_output=True,timeout=15)
        self.assertEqual(result.returncode,0,result.stderr)

    @unittest.skip('Retired Info DOM/window system; superseded by test_cycle24_info_react_and_panes')
    def test_native_info_identity_cloning_request_epochs_and_history(self):
        self.node(r'''
const assert=require('node:assert/strict');
const {Registry,MAX_BUFFERS}=require('./info-buffer-state.js');
const s=new Registry(),a=s.get();
assert.deepEqual(s.names(),['*info*']);
assert.strictEqual(s.create('*info*'),a);
assert.throws(()=>s.create('../etc/passwd'),/Invalid/);
const first=s.begin(a);
assert.equal(s.commit(a,first.epoch,{manual:'emacs',node:'Top'}, {node:{body:'Hello'}}),true);
const clone=s.clone(a);assert.equal(clone.name,'*info*<2>');
assert.notStrictEqual(clone,a);assert.notStrictEqual(clone.trail,a.trail);
assert.notStrictEqual(clone.visited,a.visited);assert.deepEqual(clone.current,a.current);
const prior=s.begin(a),latest=s.begin(a);
assert.equal(prior.signal.aborted,true);
assert.equal(s.commit(a,prior.epoch,{manual:'emacs',node:'Wrong'},{}),false);
assert.equal(s.commit(a,latest.epoch,{manual:'emacs',node:'Intro'},{}),true);
assert.equal(a.current.node,'Intro');assert.equal(a.trail.length,1);
assert.equal(clone.current.node,'Top');
const other=s.begin(clone);s.commit(clone,other.epoch,{manual:'info',node:'Top'},{});
assert.equal(a.current.manual,'emacs');assert.equal(clone.current.manual,'info');
for(let i=3;i<=MAX_BUFFERS;i++)s.clone(a);
assert.equal(s.names().length,MAX_BUFFERS);
assert.throws(()=>s.clone(a),/Maximum/);
''')

    def test_bounded_rotating_global_marks_and_buffer_change_policy(self):
        self.node(r'''
const assert=require('node:assert/strict');
const {GlobalMarkRing}=require('./global-mark-ring.js');
const a={},b={},c={},ring=new GlobalMarkRing(2);
assert.equal(ring.record(a,3,{manual:'emacs',node:'Top'}),true);
assert.equal(ring.record(a,4),false);
ring.record(b,5);ring.record(c,7);
assert.deepEqual(ring.snapshot().map(x=>x.position),[7,5]);
assert.equal(ring.pop().position,7);
assert.equal(ring.pop().position,5);
assert.equal(ring.pop().position,7);
ring.discard(c);
assert.deepEqual(ring.snapshot().map(x=>x.position),[5]);
assert.equal(ring.record(c,9),true);
assert.throws(()=>new GlobalMarkRing(0));
''')

    @unittest.skip('Retired Info DOM/window system; superseded by test_cycle24_info_react_and_panes')
    def test_wiring_order_and_buffer_commands(self):
        html=(ROOT/'info.html').read_text('utf8')
        self.assertLess(html.index('info-buffer-state.js'),html.index('info-reader.js'))
        self.assertLess(html.index('global-mark-ring.js'),html.index('reading-point.js'))
        reader=(ROOT/'info-reader.js').read_text('utf8')
        self.assertIn('Info-clone-buffer',reader)
        self.assertIn('redisplay(buffer',reader)
        self.assertIn('onClone:(source,pane)',reader)
        self.assertIn('switchNativeBuffer',reader)
        point=(ROOT/'reading-point.js').read_text('utf8')
        self.assertIn('pop-global-mark',point)
        self.assertIn('sharedMarks',point)

try:
    from playwright.async_api import async_playwright
except ImportError:
    async_playwright=None

@unittest.skipUnless(async_playwright and shutil.which('chromium'),
                     'Optional real-browser conformance suite')
class NativeInfoBrowserTests(unittest.TestCase):
    @unittest.skip('Retired Info DOM/window system; superseded by test_cycle24_info_react_and_panes')
    def test_shared_native_info_and_independent_named_buffer_navigation(self):
        manual=info_backend.load('monad-reader',
            {'monad-reader':(ROOT/'info'/'monad-reader.info',)})
        pages={node.name:{'node':node.public('monad-reader',i+1,len(manual.nodes)),
                          'title':manual.title,'toc':manual.toc(),
                          'order_prev':manual.nodes[i-1].name if i else None,
                          'order_next':manual.nodes[i+1].name if i+1<len(manual.nodes) else None}
               for i,node in enumerate(manual.nodes)}
        async def verify():
            async with async_playwright() as tool:
                browser=await tool.chromium.launch(executable_path=shutil.which('chromium'),
                    headless=True,args=['--no-sandbox','--disable-dev-shm-usage'])
                try:
                    page=await browser.new_page(viewport={'width':1360,'height':840})
                    errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
                    html=(ROOT/'info.html').read_text('utf8')
                    html=re.sub(r'<script\b[^>]*>.*?</script>','',html,flags=re.I|re.S)
                    html=re.sub(r'<link\b[^>]*rel="stylesheet"[^>]*>','',html,flags=re.I|re.S)
                    await page.set_content(html,wait_until='domcontentloaded')
                    await page.evaluate('''pages=>{
                      const mem=new Map();Object.defineProperty(window,'localStorage',{configurable:true,value:{
                        getItem:k=>mem.get(k)||null,setItem:(k,v)=>mem.set(k,String(v))}});
                      history.replaceState=()=>{};history.pushState=()=>{};
                      window.fetch=async url=>{
                        const path=new URL(String(url),'http://localhost');let data;
                        if(path.pathname==='/__api/info/manuals')data={manuals:[{id:'monad-reader'}],has_dir:false};
                        else if(path.pathname==='/__api/info/node')data=pages[path.searchParams.get('node')||'Top'];
                        else data={error:'Unknown '+path.pathname};
                        return {ok:!!data&&!data.error,status:data?.error?404:200,json:async()=>structuredClone(data)};
                      }
                    }''',pages)
                    for css in ('info-reader.css','emacs-keys.css','workspace-commands.css',
                                'buffer-workspace.css','wiki-context.css','emacs-help.css'):
                        await page.add_style_tag(content=(ROOT/css).read_text('utf8'))
                    for js in ('emacs-keymap.js','workspace-commands.js','info-windows.js',
                               'info-buffer-state.js','info-window-layout.js','info-rich-text.js',
                               'minibuffer-completion.js','info-reader.js','wiki-core.js',
                               'org-surface.js','buffer-workspace.js','wiki-context.js',
                               'emacs-help.js','info-fluent.js','global-mark-ring.js','reading-point.js'):
                        await page.add_script_tag(content=(ROOT/js).read_text('utf8'))
                    await page.evaluate("MonadInfo.navigate({manual:'monad-reader',node:'Top'})")
                    await page.keyboard.press('Control+x');await page.keyboard.press('2')
                    self.assertEqual(await page.locator('.info-window-pane').count(),2)
                    self.assertTrue(await page.evaluate('''()=>{
                      const panes=Array.from(document.querySelectorAll('.info-window-pane'));
                      return MonadInfo.selectedWindow().model.name==='*info*' &&
                        panes.length===2 && panes[0].querySelector('.info-node-body').textContent===
                        panes[1].querySelector('.info-node-body').textContent;
                    }'''))
                    # Separate point positions in two views of the same buffer.
                    await page.locator('.info-reading-surface').first.focus()
                    await page.keyboard.press('Control+f');await page.keyboard.press('Control+f')
                    self.assertEqual(await page.evaluate('MonadReadingPoint.current().model.point'),2)
                    await page.keyboard.press('Control+x');await page.keyboard.press('o')
                    self.assertEqual(await page.evaluate('MonadReadingPoint.current().model.point'),0)
                    await page.keyboard.press('Control+f')
                    await page.keyboard.press('Control+Space')
                    self.assertEqual(await page.evaluate('MonadReadingPoint.current().model.mark'),1)
                    await page.keyboard.press('Control+x');await page.keyboard.press('o')
                    self.assertEqual(await page.evaluate('MonadReadingPoint.current().model.point'),2)
                    self.assertEqual(await page.evaluate('MonadReadingPoint.current().model.mark'),1)
                    # Navigating the shared buffer redraws both views.
                    await page.evaluate("MonadInfo.navigate({manual:'monad-reader',node:'Reading Nodes'})")
                    self.assertTrue(await page.evaluate('''()=>{
                      const a=[...document.querySelectorAll('.info-window-pane')];
                      return a.every(p=>p.querySelector('.info-document-heading').textContent==='Reading Nodes')
                        && MonadInfo.currentBuffer().current.node==='Reading Nodes';
                    }'''))
                    self.assertTrue(await page.evaluate('MonadInfo.cloneInfoBuffer()'))
                    self.assertEqual(await page.evaluate('MonadInfo.currentBuffer().name'),'*info*<2>')
                    await page.evaluate("MonadInfo.navigate({manual:'monad-reader',node:'Top'})")
                    await page.keyboard.press('Control+x');await page.keyboard.press('o')
                    self.assertEqual(await page.evaluate('MonadInfo.currentBuffer().name'),'*info*')
                    self.assertEqual(await page.evaluate('MonadInfo.currentBuffer().current.node'),'Reading Nodes')
                    # Named native buffers are discoverable from C-x b.
                    await page.keyboard.press('Control+x');await page.keyboard.press('b')
                    await page.locator('.monad-buffer-switch-dialog input').fill('*info*<2>')
                    await page.locator('.monad-buffer-switch-dialog input').press('Enter')
                    self.assertEqual(await page.evaluate('MonadInfo.currentBuffer().name'),'*info*<2>')
                    # Cross-buffer mark navigation chooses the right native buffer.
                    await page.locator('.info-reading-surface').last.focus()
                    await page.keyboard.press('Control+Space')
                    await page.evaluate("MonadInfo.switchNativeBuffer('*info*')")
                    await page.keyboard.press('Control+Space')
                    await page.keyboard.press('Control+x');await page.keyboard.press('Control+Space')
                    await page.wait_for_timeout(50)
                    self.assertEqual(await page.evaluate('MonadInfo.currentBuffer().name'),'*info*')
                    await page.keyboard.press('Control+x');await page.keyboard.press('Control+Space')
                    await page.wait_for_timeout(50)
                    self.assertEqual(await page.evaluate('MonadInfo.currentBuffer().name'),'*info*<2>')
                    # The same global ring can jump out of a temporary Help
                    # buffer, and killing Help does not keep dead references.
                    await page.evaluate("MonadBuffers.openHelp('*Help*', el=>{el.textContent='Help text for global mark tests'})")
                    await page.locator('.monad-buffer-content').last.focus()
                    await page.keyboard.press('Control+Space')
                    await page.keyboard.press('Control+x');await page.keyboard.press('Control+Space')
                    await page.keyboard.press('Control+x');await page.keyboard.press('Control+Space')
                    self.assertEqual(await page.evaluate('MonadBuffers.current()'),'native')
                    self.assertEqual(await page.evaluate('MonadInfo.currentBuffer().name'),'*info*')
                    # The ring is a bounded rotating structure, not a stack.
                    self.assertLessEqual(await page.evaluate('MonadReadingPoint.globalMarkRing().snapshot().length'),16)
                    self.assertFalse(errors,errors)
                finally:
                    await browser.close()
        asyncio.run(verify())

if __name__=='__main__':unittest.main()
