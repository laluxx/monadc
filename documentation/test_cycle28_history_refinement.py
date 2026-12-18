"""Cycle 28: semantic diff presentation, keyboard review and responsive workbench."""
from __future__ import annotations
import json, shutil, subprocess, unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parent
FEATURE=ROOT/'src/features/history'

class RefinedDiffModel(unittest.TestCase):
    @unittest.skipUnless(shutil.which('node'), 'Node.js required')
    def test_semantic_alignment_word_edits_and_search(self):
        # Execute the real TS source to prevent a duplicate Python implementation.
        source=r'''const fs=require('fs'),ts=require('typescript');
const mods={};for(const name of ['diff-model','diff-presentation']){
 const src=fs.readFileSync('src/features/history/'+name+'.ts','utf8');
 const js=ts.transpileModule(src,{compilerOptions:{module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2022}}).outputText;
 const module={exports:{}};new Function('module','exports','require',js)(module,module.exports,()=>({}));mods[name]=module.exports;
}
const {parsePatch,fileChangeKind}=mods['diff-model'];
const {alignDiffRows,changedSpans,findPatchMatches,safeDiffSettings}=mods['diff-presentation'];
const patch=parsePatch([
'diff --git a/lib/A.mon b/lib/A.mon','new file mode 100644','--- /dev/null','+++ b/lib/A.mon',
'@@ -1,3 +1,4 @@ definition',' old','-first obsolete','-second obsolete',
'+first upgraded','+second upgraded','+++literal plus','---literal minus',' unchanged',
'diff --git a/lib/B.mon b/lib/B.mon','rename from lib/B.mon','rename to lib/Now.mon',
'@@ -5,1 +5,1 @@','-alpha','+beta'].join('\n'));
const h=patch.files[0].hunks[0];const rows=alignDiffRows(h.rows,true);
const [before,after]=changedSpans('the old implementation','the new implementation');
process.stdout.write(JSON.stringify({
 kinds:patch.files.map(fileChangeKind),add:patch.additions,del:patch.deletions,
 plus:h.rows.find(row=>row.text==='+++literal plus')?.kind,
 minus:h.rows.find(row=>row.text==='---literal minus')?.kind,
 lineNumbers:rows.map(row=>[row.before?.oldLine,row.after?.newLine]),
 aSpans:before,bSpans:after,
 found:findPatchMatches(patch,'upgraded').length,
 cleared:findPatchMatches(patch,'').length,
 invalid:safeDiffSettings({layout:'invalid',wrap:'wrong',intraline:false}),
 aligned:rows.filter(row=>row.before?.kind==='deletion'&&row.after?.kind==='addition').length
}));'''
        run=subprocess.run(['node','-e',source],cwd=ROOT,stdout=subprocess.PIPE,
                           stderr=subprocess.PIPE,timeout=15,text=True)
        self.assertEqual(run.returncode,0,run.stderr)
        data=json.loads(run.stdout)
        self.assertEqual(data['kinds'],['added','renamed'])
        self.assertEqual(data['plus'],'addition')
        self.assertEqual(data['minus'],'deletion')
        self.assertEqual(data['aligned'],3)
        self.assertEqual(data['found'],2)
        self.assertEqual(data['cleared'],0)
        self.assertEqual(data['invalid']['layout'],'unified')
        self.assertEqual(data['invalid']['wrap'],False)
        self.assertEqual(data['invalid']['intraline'],False)
        self.assertTrue(any(part['text']=='old' and part['changed'] for part in data['aSpans']))
        self.assertTrue(any(part['text']=='new' and part['changed'] for part in data['bSpans']))

    def test_feature_boundaries_and_compiled_assets(self):
        app=(FEATURE/'HistoryApp.tsx').read_text()
        view=(FEATURE/'HistoryDiffView.tsx').read_text()
        controls=(FEATURE/'HistoryReviewControls.tsx').read_text()
        self.assertIn('HistoryPaneResize',app)
        self.assertIn('HistoryPatchFind',controls)
        self.assertIn('HistoryFileIndex',controls)
        self.assertIn('alignDiffRows',view)
        self.assertIn('aria-valuenow',controls)
        self.assertIn('localStorage.setItem',app)
        self.assertIn('monad:workspace-command',app)
        for fragment in ('history-diff-code--split','history-review-strip','history-pane-resize'):
            self.assertIn(fragment,(FEATURE/'history-react.css').read_text())
        self.assertNotIn('dangerouslySetInnerHTML',''.join(p.read_text() for p in FEATURE.glob('*.tsx')))
        self.assertTrue((ROOT/'assets/react-shell.js').exists())
        self.assertTrue((ROOT/'assets/react-shell.css').exists())

class ReactHistoryRefinedBrowser(unittest.TestCase):
    def test_real_compiled_react_review_controls(self):
        try:from playwright.sync_api import sync_playwright
        except ImportError:self.skipTest('Playwright unavailable')
        chromium=shutil.which('chromium') or shutil.which('chromium-browser')
        if not chromium:self.skipTest('Chromium unavailable')
        commits=[dict(hash='a'*40,short='aaaaaaa',date='2026-11-06',author='Ada',subject='Improve checker')]
        patch='\n'.join(['commit '+'a'*40,'Author: Ada',
            'diff --git a/core/A.mon b/core/A.mon','@@ -1,3 +1,3 @@',
            ' unchanged','-old type','+new type',' more',
            'diff --git a/core/B.mon b/core/B.mon','@@ -5,1 +5,2 @@',
            ' context','+now searchable'])
        html=('<html><head><meta charset="utf-8"><base href="http://localhost/documentation/history.html"></head>'
              '<body class="history-react-page" data-page="history"><header class="portal-header monad-shell-header"></header>'
              '<div id="history-react-root"></div></body></html>')
        with sync_playwright() as playwright:
            browser=playwright.chromium.launch(executable_path=chromium,headless=True,
                args=['--no-sandbox','--disable-dev-shm-usage'])
            try:
                for width in (1500,740,390):
                    page=browser.new_page(viewport={'width':width,'height':900})
                    errors=[]
                    page.on('pageerror',lambda error:errors.append(str(error)))
                    page.set_content(html)
                    for file in ('site.css','portal.css','ui-foundation.css','src/styles/monad-shell.css',
                                 'src/features/workspace/pane-workspace.css','assets/react-shell.css'):
                        page.add_style_tag(content=(ROOT/file).read_text())
                    page.evaluate('''([commits,patch])=>{window.fetch=async u=>String(u).includes('/__api/commits')
                      ? new Response(JSON.stringify({commits,total:1,offset:0,limit:32,hasMore:false}),{status:200})
                      :new Response(patch,{status:200})}''',[commits,patch])
                    page.add_script_tag(content=(ROOT/'assets/react-shell.js').read_text(),type='module')
                    page.locator('.history-app').wait_for(timeout=10000)
                    if width==390:page.locator('.history-log-switch').click()
                    page.locator('.history-commit').first.click()
                    page.locator('.git-section--file').first.wait_for(timeout=10000)
                    page.locator('.history-patch').click(position={'x':90,'y':26})
                    page.keyboard.press('s')
                    self.assertEqual(page.locator('.git-split-head').count(),2)
                    self.assertGreater(page.locator('.git-split-pair').count(),1)
                    page.keyboard.press('u')
                    self.assertGreater(page.locator('.history-diff-line').count(),1)
                    page.keyboard.press('F')
                    input=page.locator('.history-patch-find input');input.wait_for()
                    input.fill('searchable')
                    self.assertIn('1 / 1',page.locator('.history-patch-find__count').inner_text())
                    input.press('Enter')
                    self.assertGreater(page.locator('.history-diff-line.is-active-match').count(),0)
                    input.press('Escape')
                    self.assertEqual(page.locator('.history-patch-find').count(),0)
                    page.locator('.history-file-index button').last.click()
                    self.assertEqual(page.locator('.git-section--file[data-selected="true"]').count(),1)
                    if width==1500:
                        old=page.locator('.history-log').evaluate('(el)=>el.getBoundingClientRect().width')
                        page.locator('.history-pane-resize').focus()
                        page.keyboard.press('ArrowRight')
                        new=page.locator('.history-log').evaluate('(el)=>el.getBoundingClientRect().width')
                        self.assertGreater(new,old+10)
                        page.locator('.history-patch').click(position={'x':90,'y':26})
                        page.keyboard.press('Control+x');page.keyboard.press('3')
                        self.assertEqual(page.locator('.monad-pane-dock--vertical').count(),1)
                        page.keyboard.press('Control+x');page.keyboard.press('1')
                        self.assertEqual(page.locator('.monad-pane-dock').count(),0)
                    self.assertFalse(errors,(width,errors))
                    self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth-document.documentElement.clientWidth'),1)
                    page.close()
            finally:browser.close()

if __name__=='__main__':unittest.main()
