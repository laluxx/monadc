"""Cycle 9: Unicode reading point, native region, and Emacs key contracts.

The DOM tests use a genuine generated Texinfo manual, local API fixtures,
and real Chromium keydown/Selection/Range behavior without external services.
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


@unittest.skipUnless(shutil.which('node'), 'Node.js required for JavaScript contracts')
class UnicodePointContractTests(unittest.TestCase):
    def run_node(self, code):
        result = subprocess.run(['node', '-e', code], cwd=ROOT, capture_output=True,
                                text=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_unicode_offsets_and_motion_are_codepoint_based(self):
        self.run_node(r'''
const assert=require('node:assert/strict');
const {PointModel,cpToUtf16,utf16ToCp}=require('./reading-point.js');
const x=new PointModel('α ∀ A 😀\nλ calculus\nlast');
assert.equal(x.length,23);
assert.equal(cpToUtf16('α😀λ',2),3);
assert.equal(utf16ToCp('α😀λ',3),2);
x.move(6); assert.equal(x.chars[x.point],'😀');
x.move(1); assert.equal(x.chars[x.point],'\n');
x.nextLine(1);assert.equal(x.point,15); // maintain source-line column across lines
x.nextLine(-1);assert.equal(x.point,7);
x.beginning();x.word(1);assert.equal(x.point,1);
x.word(1);assert.equal(x.point,5);
x.word(-1);assert.equal(x.point,4);
assert.equal(x.lineStart(),0);
x.end();assert.equal(x.lineEnd(),x.length);
''')

    def test_mark_ring_region_exchange_and_snapshot_roundtrip(self):
        self.run_node(r'''
const assert=require('node:assert/strict');
const {PointModel}=require('./reading-point.js');
const x=new PointModel('alpha βeta 😀 gamma');
x.at(6);assert.equal(x.setMark(),true);
x.at(10);assert.deepEqual(x.region(),[6,10]);
assert.equal(x.selectedText(),'βeta');
assert.equal(x.exchange(),true);assert.equal(x.point,6);assert.equal(x.mark,10);
assert.deepEqual(x.region(),[6,10]);
x.deactivate();assert.equal(x.region(),null);
x.at(1);x.setMark();x.at(4);x.setMark();
assert.equal(x.popMark(),true);assert.equal(x.active,false);
const snap=x.snapshot(),y=new PointModel(x.text);y.restore(snap);
assert.deepEqual(y.snapshot(),snap);
y.all();assert.equal(y.selectedText(),y.text);
const z=new PointModel('abc');z.at(2);z.setMark();assert.equal(z.setMark(),false);
assert.equal(z.region(),null);
for(let i=0;i<100;i++){z.at(i%3);z.setMark();z.deactivate();}
assert.ok(z.ring.length<=16);
''')

    @unittest.skip('Retired Info DOM/window system; superseded by test_cycle24_info_react_and_panes')
    def test_keyboard_binding_registry_and_native_activation(self):
        reader=(ROOT/'reading-point.js').read_text('utf-8')
        for key in ('C-SPC', 'C-x C-x', 'C-u C-SPC', 'C-f', 'C-b', 'C-n', 'C-p',
                    'C-a', 'C-e', 'M-f', 'M-b', 'C-x h', 'RET'):
            self.assertIn("'"+key+"'", reader)
        html=(ROOT/'info.html').read_text('utf-8')
        self.assertLess(html.index('info-reader.js'),html.index('reading-point.js'))
        self.assertIn("event.target?.closest?.('a,button,[role=button]')",
                      (ROOT/'emacs-keymap.js').read_text('utf-8'))


try:
    from playwright.async_api import async_playwright
except ImportError:
    async_playwright = None


@unittest.skipUnless(async_playwright and shutil.which('chromium'),
                     'Chromium and Playwright required for keyboard integration')
class ReadingPointBrowserTests(unittest.TestCase):
    @unittest.skip('Retired Info DOM/window system; superseded by test_cycle24_info_react_and_panes')
    def test_native_info_point_mark_link_and_cross_window_state(self):
        manual=info_backend.load('monad-reader',
            {'monad-reader':(ROOT/'info'/'monad-reader.info',)})
        pages={node.name:{'node':node.public('monad-reader',i+1,len(manual.nodes)),
                          'title':manual.title,'toc':manual.toc(),
                          'order_prev':manual.nodes[i-1].name if i else None,
                          'order_next':manual.nodes[i+1].name if i+1<len(manual.nodes) else None}
               for i,node in enumerate(manual.nodes)}
        org=org_contract.parse_org((ROOT/'org-web-contract.org').read_text('utf-8'),
                                    'documentation/org-web-contract.org')
        async def verify():
            async with async_playwright() as driver:
                browser=await driver.chromium.launch(executable_path=shutil.which('chromium'),
                    headless=True,args=['--no-sandbox','--disable-dev-shm-usage'])
                try:
                    page=await browser.new_page(viewport={'width':1350,'height':850})
                    errors=[]
                    page.on('pageerror',lambda error:errors.append(str(error)))
                    html=(ROOT/'info.html').read_text('utf-8')
                    html=re.sub(r'<script\b[^>]*>.*?</script>','',html,flags=re.I|re.S)
                    html=re.sub(r'<link\b[^>]*rel="stylesheet"[^>]*>','',html,flags=re.I|re.S)
                    await page.set_content(html,wait_until='domcontentloaded')
                    await page.evaluate('''({pages,org})=>{
                      const storage=new Map();Object.defineProperty(window,'localStorage',{configurable:true,value:{
                        getItem:k=>storage.get(k)||null,setItem:(k,v)=>storage.set(k,String(v))}});
                      history.replaceState=()=>{};history.pushState=()=>{};
                      window.fetch=async url=>{
                        const uri=new URL(String(url),'http://localhost');let data;
                        if(uri.pathname==='/__api/info/manuals')data={manuals:[{id:'monad-reader'}],has_dir:false};
                        else if(uri.pathname==='/__api/info/node')data=pages[uri.searchParams.get('node')||'Top'];
                        else if(uri.pathname==='/__api/org/render')data=org;
                        else if(uri.pathname==='/__api/wiki/search')data={ready:false,results:[]};
                        else data={error:'Unknown API '+uri.pathname};
                        return {ok:!!data&&!data.error,status:data?.error?404:200,json:async()=>structuredClone(data)};
                      };
                    }''',{'pages':pages,'org':org})
                    for css in ('info-reader.css','emacs-keys.css','workspace-commands.css',
                                'buffer-workspace.css','wiki-context.css','emacs-help.css'):
                        await page.add_style_tag(content=(ROOT/css).read_text('utf-8'))
                    for js in ('emacs-keymap.js','workspace-commands.js','info-windows.js','info-buffer-state.js',
                               'info-window-layout.js','info-rich-text.js','minibuffer-completion.js',
                               'info-reader.js','wiki-core.js','org-surface.js','buffer-workspace.js',
                               'wiki-context.js','emacs-help.js','info-fluent.js','global-mark-ring.js','reading-point.js'):
                        await page.add_script_tag(content=(ROOT/js).read_text('utf-8'))
                    await page.evaluate("MonadInfo.navigate({manual:'monad-reader',node:'Top'})")
                    await page.locator('.info-reading-surface').first.focus()
                    self.assertEqual(await page.evaluate('MonadReadingPoint.current().model.point'),0)
                    await page.keyboard.press('Control+f')
                    self.assertEqual(await page.evaluate('MonadReadingPoint.current().model.point'),1)
                    await page.keyboard.press('Control+Space')
                    await page.keyboard.press('Control+f')
                    self.assertEqual(await page.evaluate('MonadReadingPoint.current().model.selectedText().length'),1)
                    self.assertEqual(await page.evaluate('getSelection().toString().length'),1)
                    await page.keyboard.press('Control+x');await page.keyboard.press('Control+x')
                    self.assertEqual(await page.evaluate('MonadReadingPoint.current().model.point'),1)
                    await page.keyboard.press('Control+g')
                    self.assertEqual(await page.evaluate('MonadReadingPoint.current().model.region()'),None)
                    self.assertEqual(await page.locator('#info-point-position').inner_text(),'Ln 1, Col 1')
                    self.assertEqual(await page.locator('.monad-reading-caret').count(),1)
                    await page.keyboard.press('Control+u');await page.keyboard.press('Control+Space')
                    self.assertEqual(await page.evaluate('MonadReadingPoint.current().model.point'),2)
                    await page.keyboard.press('Control+b')
                    self.assertEqual(await page.evaluate('MonadReadingPoint.current().model.point'),1)
                    # Native Info node changes retain their own point position.
                    await page.keyboard.press('Control+x');await page.keyboard.press('2')
                    await page.keyboard.press('Control+x');await page.keyboard.press('o')
                    self.assertEqual(await page.evaluate('MonadReadingPoint.current().model.point'),0)
                    await page.keyboard.press('Control+f');await page.keyboard.press('Control+f')
                    self.assertEqual(await page.evaluate('MonadReadingPoint.current().model.point'),2)
                    await page.keyboard.press('Control+x');await page.keyboard.press('o')
                    self.assertEqual(await page.evaluate('MonadReadingPoint.current().model.point'),1)
                    # Clicking an external toolbar command still works with RET bound.
                    await page.locator('#info-next').focus()
                    self.assertEqual(await page.evaluate('document.activeElement.id'),'info-next')
                    await page.keyboard.press('Enter')
                    await page.wait_for_timeout(50)
                    self.assertEqual(await page.evaluate('MonadInfo.selectedWindow().model.current.node'),'Reading Nodes')
                    self.assertFalse(errors,errors)
                    await page.evaluate("MonadInfo.navigate({manual:'monad-reader',node:'Top'})")
                    # Move point inside a native, hyperlinked Info reference.
                    found=await page.evaluate('''()=>{
                      const c=MonadReadingPoint.current();
                      const a=c.root.querySelector('a.info-text-link');if(!a)return false;
                      const start=MonadReadingPoint.domOffset(c.root,a,0);
                      c.model.at(start);MonadReadingPoint.showRange(c.root,c.model);return true;
                    }''')
                    self.assertTrue(found,'Fixture must contain a real Info menu link')
                    await page.locator('.info-reading-surface').first.focus()
                    await page.keyboard.press('Enter')
                    await page.wait_for_timeout(60)
                    self.assertNotEqual(await page.evaluate('MonadInfo.selectedWindow().model.current.node'),'Top')
                    await page.keyboard.press('l')
                    await page.wait_for_timeout(60)
                    self.assertEqual(await page.evaluate('MonadInfo.selectedWindow().model.current.node'),'Top')
                    # Org buffer uses the same region/point command engine.
                    await page.evaluate("MonadBuffers.openOrg('documentation/org-web-contract.org')")
                    await page.locator('.monad-org-paper').wait_for(state='visible')
                    await page.evaluate('MonadReadingPoint.current().model.at(4)')
                    await page.keyboard.press('Control+Space')
                    await page.keyboard.press('Control+f')
                    self.assertEqual(await page.evaluate('MonadReadingPoint.current().model.selectedText().length'),1)
                    self.assertFalse(errors,errors)
                finally:await browser.close()
        asyncio.run(verify())


if __name__=='__main__':unittest.main()
