"""Cycle 11: Source Desk source-file buffers and physical Emacs editing keys.

Pure tests run without a compiler or network. Chromium tests use local mocked
HTTP responses; they do not claim to exercise a production filesystem.
"""
from __future__ import annotations
import asyncio
import re
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT=Path(__file__).parent

@unittest.skipUnless(shutil.which('node'),'Node.js needed for JS contract tests')
class SourceBufferRegistryTests(unittest.TestCase):
    def node(self,source):
        run=subprocess.run(['node','-e',source],text=True,capture_output=True,cwd=ROOT,timeout=20)
        self.assertEqual(run.returncode,0,run.stderr)

    def test_independent_drafts_revisions_history_mark_and_lifecycle(self):
        self.node(r'''
const assert=require('node:assert/strict');
const {Registry,safePath,MAX_BUFFERS}=require('./source-buffer-registry.js');
const r=new Registry(3),payload=(path,content='a\nb')=>({path,content,kind:'text',editable:true,sha256:'a1'});
const a=r.visit(payload('core/α.mon'));
r.record(a.path,{text:'edited α\n∀ A → A',mode:'edit',mark:4,
 position:{path:a.path,selectionStart:8,selectionEnd:8,scrollTop:200}});
assert.equal(r.dirty(a.path),true);
const b=r.visit(payload('core/β.mon'));
r.record(b.path,{text:'edited β',mode:'edit'});
assert.equal(r.visit(payload(a.path,'different disk content')),a);
assert.equal(a.text,'edited α\n∀ A → A');assert.equal(a.revision,'a1');
assert.equal(a.position.scrollTop,200);
assert.equal(b.text,'edited β');
assert.deepEqual(r.modified().map(x=>x.path),[a.path,b.path]);
assert.equal(r.saved(a.path,'outdated','edited α','new'),false);
assert.equal(r.saved(a.path,'a1','edited α','a2'),true);
assert.equal(a.saved,'edited α');assert.equal(a.revision,'a2');assert.equal(r.dirty(a.path),true);
assert.equal(r.setConflict(b.path,'a1'),true);assert.equal(b.conflict,true);
assert.equal(r.kill(b.path),false);assert.equal(r.kill(b.path,{discard:true}),true);
assert.equal(r.get(b.path),null);
assert.equal(safePath('../etc/passwd'),false);assert.equal(safePath('core/ok.mon'),true);
assert.throws(()=>new Registry(0));assert.equal(MAX_BUFFERS,256);
''')

    def test_same_file_mark_ring_cycles_and_overflow(self):
        self.node(r'''
const assert=require('node:assert/strict');const {Registry}=require('./source-buffer-registry.js');
const r=new Registry(2),a=r.visit({path:'x.mon',content:'abcdef'});
assert.equal(r.setMark('x.mon',2),true);assert.equal(r.setMark('x.mon',5),true);
assert.equal(r.exchangeMark('x.mon',4),5);
assert.equal(a.mark,4);assert.equal(r.popMark('x.mon'),2);
assert.equal(a.mark,2);
r.visit({path:'y.mon',content:'Ω'});
assert.equal(r.cycleFrom('y.mon',-1),'x.mon');
r.visit({path:'x.mon',content:'x'});
assert.equal(r.cycleFrom('x.mon',-1),'y.mon');
assert.throws(()=>r.visit({path:'z.mon'}),/Too many/);
''')

    def test_literal_search_escapes_regex_and_uses_utf16_coordinates(self):
        if not (ROOT/'node_modules/typescript').exists():
            self.skipTest('TypeScript needed for the source search contract')
        self.node(r'''
const assert=require('node:assert/strict');
const fs=require('node:fs');const ts=require('./node_modules/typescript');
const source=fs.readFileSync('./src/features/editor/source-search.ts','utf8');
const compiled=ts.transpileModule(source,{compilerOptions:{
  module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2022
}}).outputText;
const loaded={exports:{}};
new Function('exports','require','module',compiled)(loaded.exports,require,loaded);
const s=loaded.exports.MonadSourceSearch;
assert.equal(Object.isFrozen(s),true);
const list=s.occurrences('🙂 λ (x) λ foo\nλ','λ');
assert.deepEqual(list,[{start:3,end:4},{start:9,end:10},{start:15,end:16}]);
assert.deepEqual(s.occurrences('a.b (x) a.b','a.b'),[{start:0,end:3},{start:8,end:11}]);
assert.deepEqual(s.occurrences('Aa aA','aa'),[{start:0,end:2},{start:3,end:5}]);
assert.equal(s.pick(list,4,1).start,9);assert.equal(s.pick(list,3,-1).start,15);
assert.equal(s.pick(list,3,1,{include:true}).start,3);
assert.equal(s.pick(list,3,-1,{include:true}).start,3);
assert.equal(s.pick([],3),null);
assert.equal(s.occurrences('x','').length,0);
assert.equal(s.occurrences('x'.repeat(s.MAX_RESULTS+1),'x').length,s.MAX_RESULTS);
assert.equal(s.occurrences('x'.repeat(10),'x',{limit:2}).length,2);
assert.deepEqual(s.occurrences('a'.repeat(s.MAX_QUERY),'a'.repeat(s.MAX_QUERY)),
  [{start:0,end:s.MAX_QUERY}]);
assert.deepEqual(s.occurrences('a'.repeat(s.MAX_QUERY+1),'a'.repeat(s.MAX_QUERY+1)),[]);
assert.equal(s.occurrences('x'.repeat(s.MAX_TEXT),'x',{limit:1}).length,1);
assert.deepEqual(s.occurrences('x'.repeat(s.MAX_TEXT+1),'x',{limit:1}),[]);
''')

try:
    from playwright.async_api import async_playwright
except ImportError:
    async_playwright=None

@unittest.skipUnless(async_playwright and shutil.which('chromium'),
    'Optional Chromium local-HTTP editing integration suite')
class SourceBrowserTests(unittest.TestCase):
    def test_source_drafts_buffer_switching_save_and_keymap(self):
        async def run():
            async with async_playwright() as tool:
                browser=await tool.chromium.launch(executable_path=shutil.which('chromium'),headless=True,
                    args=['--no-sandbox','--disable-dev-shm-usage'])
                try:
                    page=await browser.new_page(viewport={'width':1440,'height':960})
                    errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
                    html=(ROOT/'editor.html').read_text('utf8')
                    srcs=re.findall(r'<script\b[^>]*\bsrc="([^"]+)"[^>]*></script>',html,re.I)
                    html=re.sub(r'<script\b[^>]*>.*?</script>','',html,flags=re.I|re.S)
                    html=re.sub(r'<link\b[^>]*rel="stylesheet"[^>]*>','',html,flags=re.I|re.S)
                    await page.set_content(html,wait_until='domcontentloaded')
                    await page.evaluate('''()=>{
                      history.replaceState=()=>{};
                      window.confirm=()=>true;
                      window.__reads={};
                      const files={'core/A.mon':'A : Type\\nA = Type\\n',
                                   'core/B.mon':'B : Type\\nB = Type\\n'};
                      let hashes={'core/A.mon':'hashA','core/B.mon':'hashB'};
                      const response=data=>({ok:!data.error,status:data.error?409:200,json:async()=>structuredClone(data)});
                      window.fetch=async (url,opt={})=>{
                        const path=new URL(String(url),'http://localhost');
                        if(path.pathname==='/__api/files')return response({files:Object.keys(files),entries:[]});
                        if(path.pathname==='/__api/changes')return response({changes:[]});
                        if(path.pathname==='/__api/symbols')return response({symbols:[]});
                        if(path.pathname==='/__api/diff')return response({added:1,removed:0,binary:false});
                        if(path.pathname==='/__api/source'){
                          const p=path.searchParams.get('path');window.__reads[p]=(window.__reads[p]||0)+1;
                          return response({path:p,content:files[p],kind:'text',editable:true,sha256:hashes[p],size:files[p].length});
                        }
                        if(path.pathname==='/__api/save'){
                          const body=JSON.parse(opt.body);if(hashes[body.path]!==body.sha256)return response({error:'Stale source revision'});
                          files[body.path]=body.content;hashes[body.path]='saved'+body.path;
                          return response({sha256:hashes[body.path],size:body.content.length});
                        }
                        return response({error:'Unknown '+path.pathname});
                      };
                    }''')
                    for css in ['site.css','editor.css','editor-buffers.css','code-widgets.css','unicode-input.css','emacs-keys.css','workspace-commands.css']:
                        await page.add_style_tag(content=(ROOT/css).read_text('utf8'))
                    for src in srcs:
                        file=ROOT/src.split('?')[0]
                        if '/vendor/' in src or src.startswith('vendor/') or file.name=='performance-trace.js' or not file.exists():continue
                        await page.add_script_tag(content=file.read_text('utf8'))
                    await page.wait_for_function('window.MonadSourceDesk && window.MonadSourceDesk.files().length===2',timeout=12000)
                    await page.evaluate("MonadSourceDesk.open('core/A.mon','edit')")
                    await page.locator('#source-text').fill('A : Type\nA = Bool\n')
                    self.assertTrue(await page.evaluate('MonadSourceDesk.dirty()'))
                    await page.evaluate("MonadSourceDesk.open('core/B.mon','edit')")
                    await page.locator('#source-text').fill('B : Type\nB = Nat\n')
                    await page.keyboard.press('Control+x');await page.keyboard.press('b')
                    await page.locator('.source-mini-input').fill('core/A.mon');
                    await page.locator('.source-mini-input').press('Enter')
                    await page.wait_for_function("MonadSourceDesk.current()==='core/A.mon'")
                    self.assertEqual(await page.locator('#source-text').input_value(),'A : Type\nA = Bool\n')
                    self.assertEqual(await page.evaluate('window.__reads["core/A.mon"]'),1)
                    self.assertEqual(await page.evaluate('MonadSourceDesk.registry.modified().length'),2)
                    await page.locator('#source-text').focus()
                    await page.keyboard.press('Control+x');await page.keyboard.press('Control+s')
                    await page.wait_for_function("!MonadSourceDesk.dirty()")
                    self.assertEqual(await page.evaluate('MonadSourceDesk.registry.modified().length'),1)
                    await page.keyboard.press('Control+x');await page.keyboard.press('Control+b')
                    self.assertTrue(await page.locator('.emacs-help-paper').count()>0)
                    await page.locator('.monad-buffer-content').last.focus()
                    await page.keyboard.press('q')
                    await page.locator('#source-text').focus()
                    await page.keyboard.press('Control+s')
                    self.assertEqual(await page.locator('#source-isearch').count(),1)
                    await page.locator('.source-isearch-input').fill('Bool')
                    self.assertIn('matches',await page.locator('.source-isearch-status').inner_text())
                    await page.locator('.source-isearch-input').press('Escape')
                    self.assertEqual(await page.locator('#source-isearch').count(),0)
                    # The one remaining modified file is B. Leave A and return to B.
                    await page.keyboard.press('Control+x');await page.keyboard.press('k')
                    await page.wait_for_function("MonadSourceDesk.current()==='core/B.mon'")
                    self.assertEqual(await page.locator('#source-text').input_value(),'B : Type\nB = Nat\n')
                    self.assertTrue(await page.evaluate("""()=>{
                      const event=new Event('beforeunload',{cancelable:true});
                      dispatchEvent(event);return event.defaultPrevented;
                    }"""))
                    await page.evaluate("showFolder('',true)")
                    self.assertTrue(await page.evaluate("MonadSourceDesk.registry.dirty('core/B.mon')"))
                    await page.evaluate("MonadSourceDesk.open('core/B.mon')")
                    self.assertEqual(await page.locator('#source-text').input_value(),'B : Type\nB = Nat\n')
                    await page.evaluate('MonadSourceDesk.toggleMode()')
                    self.assertEqual(await page.evaluate('MonadSourceDesk.mode()'),'read')
                    await page.locator('#source-text').focus()
                    await page.keyboard.press('Control+x');await page.keyboard.press('Control+s')
                    await page.wait_for_function("!MonadSourceDesk.dirty()")
                    self.assertFalse(errors,errors)
                finally:
                    await browser.close()
        asyncio.run(run())
