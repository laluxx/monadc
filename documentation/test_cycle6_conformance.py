"""Cycle 6 cross-boundary conformance cases: Org, key sequences, and windows.

No network, external packages, compiler Core, or manually installed Info
manuals are needed for these deterministic tests.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from documentation import org_contract, org_link_integrity

ROOT = Path(__file__).parent


class OrgNamedElementTests(unittest.TestCase):
    def test_name_before_source_is_targetable_without_losing_unicode_source(self):
        source = '''#+TITLE: Research
#+NAME: law-of-identity
#+BEGIN_SRC monad
𝒫 : ∀ A → A → A
𝒫 _ x = x
#+END_SRC
[[law-of-identity][Proof]]
'''
        doc = org_contract.parse_org(source, 'documentation/research.org')
        block = doc['blocks'][0]
        self.assertEqual((block['name'], block['nameId'], block['sourceLine']),
                         ('law-of-identity', 'name-law-of-identity', 3))
        self.assertIn('∀ A → A', block['text'])
        self.assertEqual(doc['blocks'][1]['inlines'][0]['target'], 'law-of-identity')
        self.assertEqual(doc['diagnostics'], [])
        self.assertIn('law-of-identity', org_link_integrity._anchors(doc))

    def test_duplicate_explicit_id_and_name_are_diagnostics(self):
        source = '''* First
:PROPERTIES:
:CUSTOM_ID: same
:END:
#+NAME: thing
A paragraph.
* Second
:PROPERTIES:
:CUSTOM_ID: same
:END:
#+NAME: thing
A second paragraph.
'''
        doc = org_contract.parse_org(source)
        self.assertEqual([h['id'] for h in doc['headings']], ['same', 'same-2'])
        self.assertEqual(doc['headings'][1]['title'], 'Second')
        self.assertEqual([(d['kind'],d['line']) for d in doc['diagnostics']],
                         [('duplicate-custom-id',7),('duplicate-name',11)])

    def test_unterminated_block_and_orphan_name_are_reported(self):
        a = org_contract.parse_org('#+NAME: floating\n')
        self.assertEqual(a['diagnostics'][0]['kind'], 'orphan-name')
        b = org_contract.parse_org('#+BEGIN_SRC monad\nunsafe?')
        self.assertEqual(b['diagnostics'][0],
                         {'kind': 'unterminated-block','value':'SRC','line':1})

    def test_named_elements_in_cross_file_audit(self):
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary)
            (root/'a.org').write_text('''#+NAME: theorem
#+BEGIN_EXAMPLE
A = A
#+END_EXAMPLE
''')
            (root/'b.org').write_text('[[file:a.org::theorem][Theorem]]')
            report=org_link_integrity.audit(root)
            self.assertTrue(report['ok'],report)
            (root/'b.org').write_text('[[file:a.org::missing][Theorem]]')
            self.assertFalse(org_link_integrity.audit(root)['ok'])

    def test_contract_safe_html_source_is_never_a_render_instruction(self):
        doc=org_contract.parse_org('#+NAME: <img-onerror>\n#+BEGIN_SRC monad\n<script>x()</script>\n#+END_SRC')
        self.assertEqual(doc['blocks'][0]['text'],'<script>x()</script>')
        self.assertEqual(doc['blocks'][0]['name'],'<img-onerror>')


@unittest.skipUnless(shutil.which('node'), 'Node.js needed for pure JavaScript contracts')
class KeymapAndWindowTreeTests(unittest.TestCase):
    def node(self, source):
        completed=subprocess.run(['node','-e',source],cwd=ROOT,text=True,capture_output=True,timeout=15)
        self.assertEqual(completed.returncode,0,completed.stderr)

    def test_printable_shift_punctuation_is_not_a_shift_modifier(self):
        self.node(r'''
const assert=require('node:assert/strict');
const keys=require('./emacs-keymap.js');
const event=(key,opt={})=>({key,shiftKey:!!opt.shift,ctrlKey:!!opt.ctrl,altKey:!!opt.alt,metaKey:false});
assert.equal(keys.normalizeEvent(event('}',{ctrl:false,shift:true})),'}');
assert.equal(keys.normalizeEvent(event('}',{shift:true,ctrl:true})),'C-}');
assert.equal(keys.normalizeEvent(event('^',{shift:true,ctrl:true})),'C-^');
assert.equal(keys.normalizeEvent(event('+',{shift:true,ctrl:true})),'C-+');
assert.equal(keys.normalizeEvent(event('Tab',{shift:true})),'S-TAB');
assert.equal(keys.normalizeEvent(event('W',{shift:true,alt:true})),'M-W');
assert.equal(keys.normalizeEvent(event('w',{alt:true})),'M-w');
assert.ok(keys.valid('C-x }')&&keys.valid('C-x {')&&keys.valid('C-x +'));
let calls=[];
keys.registerMap('physical',[{key:'C-x }',command:'widen',run:()=>calls.push('widen')},
 {key:'C-x ^',command:'enlarge',run:()=>calls.push('enlarge')}],{active:true});
function e(key,opt={}){return {...event(key,opt),defaultPrevented:false,
 preventDefault(){this.defaultPrevented=true},stopImmediatePropagation(){},
 target:{closest(){return false;}}};}
assert.equal(keys.handleKey(e('x',{ctrl:true})),true);
assert.equal(keys.handleKey(e('}',{shift:true})),true);
assert.equal(keys.handleKey(e('x',{ctrl:true})),true);
assert.equal(keys.handleKey(e('^',{shift:true})),true);
assert.deepEqual(calls,['widen','enlarge']);
''')

    @unittest.skip('Retired Info DOM/window system; superseded by test_cycle24_info_react_and_panes')
    def test_nested_tree_resizes_only_nearest_matching_sibling(self):
        self.node(r'''
const assert=require('node:assert/strict');
const T=require('./info-windows.js');
let tree=T.leaf('A');let first=T.list(tree)[0];
tree=T.split(tree,first.id,'column',()=> 'B');
const B=T.list(tree).find(x=>x.value==='B');
tree=T.split(tree,B.id,'row',()=> 'C');
assert.equal(tree.axis,'column');
const original=tree.ratio;
const resized=T.adjust(tree,B.id,.1,'row');
assert.equal(resized.ratio,original,'vertical ancestor must remain unchanged');
assert.ok(resized.children[1].ratio>.5);
const v=T.adjust(tree,B.id,.1,'column');
assert.equal(v.children[1].ratio,.5,'horizontal subtree is untouched');
assert.ok(v.ratio<.5,'selected lower window grows by taking space above');
assert.equal(T.adjust(tree,999,.1,'row'),tree);
assert.equal(T.adjust(tree,B.id,Infinity,'row'),tree);
''')

    def test_org_renderer_named_element_and_inert_unknown_schemes(self):
        self.node(r'''
const assert=require('node:assert/strict');
const org=require('./org-surface.js');
assert.equal(org.resolveLink('javascript:alert(1)'),null);
assert.deepEqual(org.resolveLink('file:proofs.org::theorem','documentation/README.org'),
 {type:'org',value:'documentation/proofs.org',fragment:'theorem'});
''')


if __name__ == '__main__':
    unittest.main()

try:
    from playwright.async_api import async_playwright
except ImportError:
    async_playwright = None


@unittest.skipUnless(async_playwright is not None and shutil.which('chromium'),
                     'Optional Chromium / Playwright browser smoke test')
class EmacsBrowserIntegrationTests(unittest.TestCase):
    @unittest.skip('Retired Info DOM/window system; superseded by test_cycle24_info_react_and_panes')
    def test_real_keyboard_switcher_help_buffers_and_org(self):
        import asyncio
        import re
        from documentation import info_backend
        async def exercise():
            manual = info_backend.load('monad-reader',
                 {'monad-reader': (ROOT/'info'/'monad-reader.info',)})
            node, index = manual.find('Top')
            payload = {'node': node.public('monad-reader',index+1,len(manual.nodes)),
                       'title':manual.title,'toc':manual.toc(),
                       'order_prev':None,'order_next':None}
            org = org_contract.parse_org((ROOT/'org-web-contract.org').read_text('utf-8'),
                                         'documentation/org-web-contract.org')
            wiki={'ready':True,'language':'en','title':'GNU Emacs',
                  'summary':'A free software editor.','body':'GNU Emacs provides buffers and windows.',
                  'sections':[],'related':[],'revision':'1','timestamp':'2026-01-01',
                  'source_url':'https://en.wikipedia.org/wiki/GNU_Emacs',
                  'history_url':'https://en.wikipedia.org/w/index.php?title=GNU_Emacs&action=history',
                  'license_url':'https://creativecommons.org/licenses/by-sa/4.0/'}
            mocks={'info':payload,'org':org,'wiki':wiki}
            async with async_playwright() as browser_tool:
                browser=await browser_tool.chromium.launch(executable_path=shutil.which('chromium'),
                    headless=True,args=['--no-sandbox','--disable-dev-shm-usage'])
                try:
                    page=await browser.new_page(viewport={'width':1400,'height':840})
                    failures=[]
                    page.on('pageerror',lambda e:failures.append(str(e)))
                    html=(ROOT/'info.html').read_text('utf-8')
                    html=re.sub(r'<script\b[^>]*>.*?</script>', '', html,flags=re.I|re.S)
                    html=re.sub(r'<link\b[^>]*rel="stylesheet"[^>]*>', '', html,flags=re.I|re.S)
                    await page.set_content(html,wait_until='domcontentloaded')
                    await page.evaluate('''(mocks)=>{
                      history.replaceState=()=>{};history.pushState=()=>{};
                      window.fetch=async path=>{
                        const url=String(path);let value;
                        if(url.includes('/__api/info/manuals'))value={manuals:[{id:'monad-reader',title:'Monad Reader'}],has_dir:false};
                        else if(url.includes('/__api/info/node'))value=mocks.info;
                        else if(url.includes('/__api/wiki/search'))value={ready:true,results:[{title:'GNU Emacs',summary:mocks.wiki.summary}]};
                        else if(url.includes('/__api/wiki/article'))value=mocks.wiki;
                        else if(url.includes('/__api/org/render'))value=mocks.org;
                        else value={error:'Unknown fixture '+url};
                        return {ok:!value.error,status:value.error?404:200,json:async()=>structuredClone(value)};
                      };
                    }''',mocks)
                    for css in ('info-reader.css','emacs-keys.css','buffer-workspace.css','workspace-commands.css'):
                        await page.add_style_tag(content=(ROOT/css).read_text('utf-8'))
                    for script in ('emacs-keymap.js','workspace-commands.js','info-windows.js','info-buffer-state.js',
                        'info-window-layout.js','info-rich-text.js','info-reader.js','wiki-core.js',
                        'org-surface.js','buffer-workspace.js','wiki-context.js','emacs-help.js'):
                        await page.add_script_tag(content=(ROOT/script).read_text('utf-8'))
                    await page.keyboard.press('Control+x');await page.keyboard.press('2')
                    self.assertEqual(await page.locator('.info-window-pane').count(),2)
                    await page.keyboard.press('Control+x');await page.keyboard.press('o')
                    await page.evaluate("MonadBuffers.openWikipedia('GNU Emacs')")
                    await page.wait_for_timeout(60)
                    self.assertEqual(await page.locator('.monad-buffer[data-buffer="wikipedia"]:visible').count(),1)
                    await page.keyboard.press('Control+x');await page.keyboard.press('b')
                    self.assertEqual(await page.locator('.monad-buffer-switch-dialog[open]').count(),1)
                    await page.locator('.monad-buffer-switch-dialog input').fill('info')
                    await page.locator('.monad-buffer-switch-dialog input').press('Enter')
                    self.assertEqual(await page.locator('.monad-buffer[data-buffer="wikipedia"]:visible').count(),0)
                    await page.keyboard.press('Control+x');await page.keyboard.press('b')
                    await page.locator('.monad-buffer-switch-dialog input').fill('wikipedia')
                    await page.locator('.monad-buffer-switch-dialog input').press('Enter')
                    self.assertEqual(await page.locator('.monad-buffer[data-buffer="wikipedia"]:visible').count(),1)
                    await page.keyboard.press('q')
                    await page.keyboard.press('Control+x');await page.keyboard.press('Control+b')
                    # Cycle 8: q hides a temporary buffer; only C-x k kills it.
                    self.assertEqual(await page.locator('.monad-buffer-list button').count(),2)
                    await page.keyboard.press('q')
                    await page.evaluate("MonadBuffers.openOrg('documentation/org-web-contract.org')")
                    await page.wait_for_timeout(60)
                    self.assertEqual(await page.locator('.monad-org-paper:visible').count(),1)
                    await page.keyboard.press('q')
                    # A canceled fetch must resume when switching back to its
                    # preserved buffer, never leaving an eternal Loading pane.
                    await page.evaluate('''()=>{
                      const original=window.fetch;window.__orgRequests=0;
                      window.fetch=(url,options={})=>{
                        if(String(url).includes('/__api/org/render')){
                          window.__orgRequests++;
                          if(window.__orgRequests===1)return new Promise((resolve,reject)=>{
                            options.signal?.addEventListener('abort',()=>reject(new DOMException('Aborted','AbortError')),{once:true});
                          });
                        }
                        return original(url,options);
                      };
                      MonadBuffers.openOrg('documentation/org-web-contract.org');
                      MonadBuffers.switchToBuffer(0);
                      const saved=MonadBuffers.bufferEntries().find(row=>row.kind==='org');
                      if(!saved)throw Error('Pending Org view was lost');
                      MonadBuffers.switchToBuffer(saved.id);
                    }''')
                    await page.wait_for_timeout(90)
                    self.assertEqual(await page.locator('.monad-org-paper:visible').count(),1)
                    self.assertEqual(await page.evaluate('window.__orgRequests'),2)
                    self.assertFalse(failures,failures)
                finally:
                    await browser.close()
        asyncio.run(exercise())
