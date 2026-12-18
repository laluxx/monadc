"""Cycle 12: Source Desk/Info read-only buffer bridge.

No compiler is needed. The optional browser run uses mocked local HTTP
responses and explicitly does not certify real filesystem or production UI.
"""
from __future__ import annotations
import asyncio
import os
import re
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent


@unittest.skipUnless(shutil.which('node'), 'Node.js is needed for the pure contract suite')
class SourceInfoContractTests(unittest.TestCase):
    def run_node(self, source):
        done=subprocess.run(['node','-e',source],cwd=ROOT,capture_output=True,text=True,timeout=20)
        self.assertEqual(done.returncode,0,done.stderr)

    def test_path_safety_and_navigation_url_contract(self):
        self.run_node(r'''
const a=require('node:assert/strict'), c=require('./source-info-contract.js');
for(const path of ['/tmp/a.mon','../x','a/../b','a/./b','a//b','a\\b','a\0b','a\nb',''])a.equal(c.validPath(path),false,path);
for(const path of ['documentation/README.org','core/λ Proof.mon','src/main.c','my file.x'])a.equal(c.validPath(path),true,path);
a.equal(c.sourceHref('core/λ Proof.mon',42,'edit'),'editor.html?path=core%2F%CE%BB+Proof.mon&line=42&mode=edit#source');
a.equal(c.infoHref('core/λ Proof.mon',9,true),'info.html?source=core%2F%CE%BB+Proof.mon&line=9&split=right');
a.equal(c.infoHref('a.mon',0),'info.html?source=a.mon&line=1');
a.equal(c.sourceBufferName('a.mon'),'*source* a.mon');
a.throws(()=>c.sourceHref('../x'),TypeError);
''')

    def test_unicode_line_page_and_identifier_contract(self):
        self.run_node(r'''
const a=require('node:assert/strict'),c=require('./source-info-contract.js');
a.deepEqual(c.splitLines('λ\r\n∀\r🙂\nx'),['λ','∀','🙂','x']);
a.deepEqual(c.pageFor(401,895),{start:401,end:800,line:401,total:895,pages:3,index:1});
a.equal(c.pageFor(999,801).line,801);
a.equal(c.pageFor(0,2).start,1);
a.equal(c.extractIdentifier('🙂 αβ_12 = 5',3),'αβ_12');
a.equal(c.extractIdentifier('42 ∀ value',7),'value');
''')

    @unittest.skip('Retired Info DOM/window system; superseded by test_cycle24_info_react_and_panes')
    def test_script_order_and_explicit_read_only_boundary(self):
        info=(ROOT/'info.html').read_text('utf8')
        editor=(ROOT/'editor.html').read_text('utf8')
        self.assertLess(info.index('buffer-workspace.js'),info.index('source-info-bridge.js'))
        self.assertLess(info.index('source-info-contract.js'),info.index('source-info-bridge.js'))
        self.assertLess(editor.index('source-info-contract.js'),editor.index('editor-info-link.js'))
        for expected in ['C-x C-r','C-x 4 r','C-c s','monad-source-open-file',
                         'monad-source-open-editor','source-find-local-definition','q']:
            self.assertIn(expected,(ROOT/'source-info-bridge.js').read_text('utf8'))
        body=(ROOT/'source-info-bridge.js').read_text('utf8')
        self.assertIn('/__api/source?',body)
        self.assertIn('.textContent',body)
        self.assertNotIn('innerHTML',body)
        self.assertNotIn('localStorage',body)
        self.assertIn('Unsaved drafts',body)

try:
    from playwright.async_api import async_playwright
except ImportError:
    async_playwright=None

@unittest.skipUnless(async_playwright and shutil.which('chromium'),'Optional Chromium isolated integration run')
class SourceInfoBrowserTests(unittest.TestCase):
    @unittest.skip('Retired Info DOM/window system; superseded by test_cycle24_info_react_and_panes')
    def test_source_in_other_window_and_reuse_with_keyboard(self):
        async def check():
            async with async_playwright() as tool:
                browser=await tool.chromium.launch(executable_path=shutil.which('chromium'),
                    headless=True,args=['--no-sandbox','--disable-dev-shm-usage'])
                try:
                    page=await browser.new_page(viewport={'width':1440,'height':920})
                    problems=[]
                    page.on('pageerror',lambda err:problems.append(str(err)))
                    html=(ROOT/'info.html').read_text('utf8')
                    sources=re.findall(r'<script\b[^>]*\bsrc="([^"]+)"[^>]*></script>',html,re.I)
                    html=re.sub(r'<script\b[^>]*>.*?</script>','',html,flags=re.I|re.S)
                    html=re.sub(r'<link\b[^>]*rel="stylesheet"[^>]*>','',html,flags=re.I|re.S)
                    await page.set_content(html,wait_until='domcontentloaded')
                    await page.evaluate(r'''()=>{
                      const m=new Map();Object.defineProperty(window,'localStorage',{configurable:true,value:{
                        getItem:k=>m.get(k)||null,setItem:(k,v)=>m.set(k,String(v))}});
                      history.pushState=()=>{};history.replaceState=()=>{};
                      const code=Array.from({length:870},(_,i)=>i===4?'α : Type':i===5?'α = λ':'line '+(i+1)).join('\n')+'\n<script>alert(1)</script>';
                      const response=(data,status=200)=>({ok:status===200,status,json:async()=>structuredClone(data)});
                      window.__reads={};
                      window.fetch=async url=>{
                        const u=new URL(String(url),'http://localhost');
                        if(u.pathname==='/__api/info/manuals')return response({manuals:[{id:'monad-reader'}],has_dir:false});
                        if(u.pathname==='/__api/info/node')return response({node:{manual:'monad-reader',name:'Top',body:'Info top\n\nRead source beside this manual.',links:[],menu:[],next:null,prev:null,up:null,position:0,total:1},title:'GNU Info',toc:[{name:'Top',items:0}],order_next:null,order_prev:null});
                        if(u.pathname==='/__api/files')return response({entries:[{path:'documentation/README.org',kind:'text',suffix:'.org'}]});
                        if(u.pathname==='/__api/source'){
                          const p=u.searchParams.get('path');window.__reads[p]=(window.__reads[p]||0)+1;
                          if(p!=='documentation/README.org')return response({error:'Missing'},404);
                          return response({kind:'text',path:p,content:code,sha256:'deadbeef',lines:871});
                        }
                        return response({error:'Unknown endpoint '+u.pathname},404);
                      };
                    }''')
                    for css in ['info-reader.css','emacs-keys.css','workspace-commands.css',
                                'buffer-workspace.css','source-info-bridge.css']:
                        await page.add_style_tag(content=(ROOT/css).read_text('utf8'))
                    for script in sources:
                        path=ROOT/script.split('?')[0]
                        if path.exists():
                            await page.add_script_tag(content=path.read_text('utf8'))
                    await page.wait_for_function('window.MonadInfo?.selectedWindow?.() && window.MonadSourceInfo',timeout=10000)
                    self.assertTrue(await page.evaluate("MonadSourceInfo.openFile('documentation/README.org',{line:405,otherWindow:true})"))
                    await page.wait_for_function("document.querySelectorAll('.source-info-line').length===400",timeout=10000)
                    self.assertEqual(await page.locator('.info-window-pane').count(),2)
                    self.assertEqual(await page.evaluate('MonadBuffers.current()'),'source')
                    if os.environ.get('MONAD_CYCLE12_SCREENSHOT'):
                        await page.screenshot(path=os.environ['MONAD_CYCLE12_SCREENSHOT'])
                    self.assertEqual(await page.locator('.source-info-target').get_attribute('data-source-line'),'405')
                    self.assertEqual(await page.locator('.source-info-line').count(),400)
                    self.assertIn('mode=edit',await page.locator('.source-info-primary').get_attribute('href'))
                    self.assertIn('λ',await page.evaluate('MonadSourceInfoContract.extractIdentifier("λ x",0)'))
                    self.assertEqual(await page.locator('.source-info-code script').count(),0)
                    self.assertTrue(await page.evaluate("MonadSourceInfo.openFile('documentation/README.org',{line:5})"))
                    self.assertEqual(await page.locator('.source-info-target').get_attribute('data-source-line'),'5')
                    self.assertEqual(await page.evaluate("window.__reads['documentation/README.org']"),1)
                    await page.locator('.monad-buffer-content').last.focus()
                    await page.keyboard.press('q')
                    self.assertEqual(await page.evaluate('MonadBuffers.current()'),'native')
                    await page.locator('.info-reading-surface').last.focus()
                    await page.keyboard.press('Control+x');await page.keyboard.press('Control+r')
                    await page.wait_for_selector('.source-info-picker',state='visible')
                    await page.locator('.source-info-picker input').fill('documentation/README.org')
                    await page.locator('.source-info-picker input').press('Enter')
                    await page.wait_for_function("MonadBuffers.current()==='source'",timeout=10000)
                    self.assertEqual(await page.evaluate("window.__reads['documentation/README.org']"),1)
                    # Reuse must preserve the same live buffer identity.
                    self.assertEqual(await page.evaluate("MonadBuffers.bufferEntries().filter(x=>x.kind==='source').length"),1)
                    self.assertFalse(problems,problems)
                finally:
                    await browser.close()
        asyncio.run(check())
