"""Cycle 27: full-screen React Git workbench and Magit-inspired navigation."""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent
FEATURE = ROOT / 'src/features/history'


class ReactHistoryContracts(unittest.TestCase):
    def test_fullscreen_history_page_is_react_owned(self):
        html = (ROOT / 'history.html').read_text(encoding='utf8')
        css = (FEATURE / 'history-react.css').read_text(encoding='utf8')
        self.assertIn('id="history-react-root"', html)
        self.assertIn('assets/react-shell.js?v=27', html)
        self.assertNotIn('id="history-search-results"', html)
        self.assertNotIn('id="history-commit-list"', html)
        self.assertIn('.history-react-page', css)
        self.assertIn('min-height:0', css.replace(' ', ''))
        self.assertIn('@container', css)
        self.assertIn('prefers-reduced-motion', css)
        self.assertTrue(re.search(r'\.history-layout\s*\{', css))

    def test_history_composed_of_reusable_components(self):
        main = (ROOT / 'src/main.tsx').read_text('utf8')
        app = (FEATURE / 'HistoryApp.tsx').read_text('utf8')
        for component in ('HistoryApp', 'HistoryLog', 'HistoryPatch', 'NytrixIcon', 'ReadingIconButton'):
            self.assertIn(component, app if component != 'HistoryApp' else main)
        self.assertIn('createRoot(historyRoot).render(<HistoryApp/>)', main)
        for name in ('HistoryApp.tsx','HistoryLog.tsx','HistoryPatch.tsx',
                     'useHistory.ts','history-api.ts','diff-model.ts','history-react.css'):
            self.assertTrue((FEATURE / name).is_file(), name)
        self.assertNotIn('dangerouslySetInnerHTML', '\n'.join(p.read_text('utf8') for p in FEATURE.glob('*.tsx')))

    def test_no_duplicate_history_dom_ui(self):
        legacy = (ROOT / 'site.js').read_text('utf8')
        for identifier in ('history-commit-list', 'history-diff-panel', 'renderHistoryCommits', 'initHistoryExplorer'):
            self.assertNotIn(identifier, legacy)
        self.assertIn('history.html', (ROOT / 'src/systems/navigation/destinations.ts').read_text('utf8'))

    def test_keys_are_scoped_and_pane_workspace_is_global(self):
        app = (FEATURE / 'HistoryApp.tsx').read_text('utf8')
        pane = (ROOT / 'src/features/workspace/PaneWorkspace.tsx').read_text('utf8')
        for key in ("case 'j':case 'k'", "case 'n':case 'p'", "case '/'", "case 'Tab'",
                    "case 'g'", "case 'f'", "case 'o'", "case 'y'", "case 'c'",
                    "case 'q'", "case '?'", "case 'd'", "case 'l'"):
            self.assertIn(key, app)
        self.assertIn('isEditable(event.target)', app)
        self.assertIn('document.addEventListener(\'keydown\',onKey,true)', app)
        self.assertIn('monad:workspace-command', app)
        for key in ("'2'", "'3'", "'1'", "o:'other'"):
            self.assertIn(key, pane)
        self.assertIn('PaneWorkspace', (ROOT / 'src/main.tsx').read_text('utf8'))

    def test_git_transport_is_read_only_and_path_checked(self):
        api = (FEATURE / 'history-api.ts').read_text('utf8')
        self.assertIn('/__api/commits?', api)
        self.assertIn('/__api/commit-diff?id=', api)
        self.assertIn('GIT_HASH.test(hash)', api)
        self.assertIn("path.split('/').includes('..')", api)
        self.assertNotRegex(api, r"method\s*:\s*['\"](?:POST|PUT|DELETE)['\"]")
        self.assertIn('currentSourceHref', api)

    @unittest.skipUnless(shutil.which('node'), 'Node unavailable for TypeScript parser test')
    def test_semantic_patch_parser_and_section_model(self):
        # Execute the pure TypeScript module, not a duplicate parser in Python.
        js = r'''const fs=require('fs'), ts=require('typescript');
const src=fs.readFileSync('src/features/history/diff-model.ts','utf8');
const compiled=ts.transpileModule(src,{compilerOptions:{module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2022}}).outputText;
const module={exports:{}};new Function('module','exports','require',compiled)(module,module.exports,require);
const {parsePatch,visibleSections,nextSection}=module.exports;
const patch=[
'diff --git a/a.mon b/a.mon','index abc..def','--- a/a.mon','+++ b/a.mon',
'@@ -3,3 +3,4 @@ definition',' alpha','-obsolete','+modern','+new',' omega',
'@@ -20,1 +21,1 @@ later','-old','+newer',
'diff --git a/b.mon b/b.mon','Binary files a/b.mon and b/b.mon differ'
].join('\\n').replace(/\\n/g,'\n');
const parsed=parsePatch(patch); const all=visibleSections(parsed,new Set());
const folded=visibleSections(parsed,new Set(['f0']));
const payload={files:parsed.files.length,hunks:parsed.hunkCount,
 adds:parsed.additions,deletes:parsed.deletions,binary:parsed.files[1].binary,
 firstRow:parsed.files[0].hunks[0].rows[0],
 additionRow:parsed.files[0].hunks[0].rows[2],
 visible:all.map(s=>s.id),folded:folded.map(s=>s.id),
 next:nextSection(all,'f0',1)?.id,sibling:nextSection(all,'f0',1,true)?.id};
process.stdout.write(JSON.stringify(payload));'''
        result = subprocess.run(['node', '-e', js], cwd=ROOT, capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)
        parsed = json.loads(result.stdout)
        self.assertEqual(parsed['files'], 2)
        self.assertEqual(parsed['hunks'], 2)
        self.assertEqual((parsed['adds'], parsed['deletes']), (3, 2))
        self.assertTrue(parsed['binary'])
        self.assertEqual(parsed['firstRow']['oldLine'], 3)
        self.assertEqual(parsed['firstRow']['newLine'], 3)
        self.assertEqual(parsed['additionRow']['newLine'], 4)
        self.assertEqual(parsed['visible'], ['f0','f0:h0','f0:h1','f1'])
        self.assertEqual(parsed['folded'], ['f0','f1'])
        self.assertEqual(parsed['next'], 'f0:h0')
        self.assertEqual(parsed['sibling'], 'f1')


class ReactHistoryBrowser(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            from playwright.sync_api import sync_playwright
            cls.playwright = sync_playwright
        except ImportError:
            cls.playwright = None
        cls.browser_path = shutil.which('chromium') or shutil.which('chromium-browser')

    def test_compiled_history_keyboard_and_responsive_ui(self):
        if not self.playwright or not self.browser_path:
            self.skipTest('Chromium/Playwright unavailable')
        from playwright.sync_api import TimeoutError as PlaywrightTimeout
        hashes = ['a'*40, 'b'*40]
        commits = [dict(hash=h, short=h[:7], date='2026-11-05', author='Contributor', subject=s)
                   for h, s in zip(hashes, ['Improve type checking', 'Refactor source tree'])]
        patch = ('commit '+'a'*40+'\nAuthor: Contributor\n\n'
                 'diff --git a/core/A.mon b/core/A.mon\n'
                 '@@ -1,2 +1,3 @@ example\n context\n-old\n+new\n+more\n'
                 'diff --git a/core/B.mon b/core/B.mon\n'
                 '@@ -5,1 +5,2 @@ next\n unchanged\n+extra\n')
        html = ('<!doctype html><html><head><meta charset="utf-8">'
                '<base href="http://localhost/documentation/history.html"></head>'
                '<body class="history-react-page" data-page="history">'
                '<header class="portal-header monad-shell-header"></header>'
                '<div id="history-react-root"></div></body></html>')
        with type(self).playwright() as runtime:
            browser = runtime.chromium.launch(executable_path=self.browser_path,
                        headless=True, args=['--no-sandbox','--disable-dev-shm-usage'])
            try:
                for width in (1500, 390):
                    page = browser.new_page(viewport={'width':width,'height':920})
                    try:
                        errors: list[str] = []
                        page.on('pageerror', lambda error: errors.append(str(error)))
                        page.set_content(html)
                        for file in ('site.css','portal.css','ui-foundation.css',
                                     'src/styles/monad-shell.css',
                                     'src/features/workspace/pane-workspace.css',
                                     'assets/react-shell.css'):
                            page.add_style_tag(content=(ROOT / file).read_text('utf8'))
                        page.evaluate('''([commits,patch])=>{window.fetch=async url=>{
                          if(String(url).includes('/__api/commits'))return new Response(JSON.stringify({commits,offset:0,limit:32,total:2,hasMore:false}),{status:200});
                          if(String(url).includes('/__api/commit-diff'))return new Response(patch,{status:200});
                          return new Response('{}',{status:200});
                        }}''', [commits, patch])
                        page.add_script_tag(content=(ROOT / 'assets/react-shell.js').read_text('utf8'), type='module')
                        page.locator('.history-app').wait_for(timeout=10000)
                        if width == 390: page.locator('.history-log-switch').click()
                        page.locator('.history-commit').first.click()
                        page.locator('.git-section--file').first.wait_for(timeout=10000)
                        self.assertEqual(page.locator('.git-section--file').count(), 2)
                        if width == 1500:
                            page.locator('.history-patch').click(position={'x':160,'y':32})
                            page.keyboard.press('n')
                            self.assertEqual(page.locator('[data-selected="true"]').first.get_attribute('data-history-section'), 'f0')
                            page.keyboard.press('n')
                            self.assertEqual(page.locator('[data-selected="true"]').first.get_attribute('data-history-section'), 'f0:h0')
                            page.keyboard.press('Tab')
                            self.assertEqual(page.locator('.git-section.is-closed').count(), 1)
                            page.keyboard.press('/')
                            self.assertEqual(page.evaluate('document.activeElement?.id'), 'history-search')
                            page.keyboard.type('just text')
                            self.assertEqual(page.locator('#history-search').input_value(), 'just text')
                            page.locator('#history-search').fill('')
                            page.locator('.history-patch').click(position={'x':160,'y':32})
                            # The actual C-x prefix dispatcher must work in History,
                            # not just the toolbar that calls the pane controller.
                            page.keyboard.press('Control+x')
                            page.keyboard.press('3')
                            self.assertEqual(page.locator('.monad-pane-dock--vertical').count(), 1)
                            page.keyboard.press('Control+x')
                            page.keyboard.press('2')
                            self.assertEqual(page.locator('.monad-pane-dock--horizontal').count(), 1)
                            page.keyboard.press('Control+x')
                            page.keyboard.press('1')
                            self.assertEqual(page.locator('.monad-pane-dock').count(), 0)
                            # A toolbar split must route through that same controller.
                            page.locator('[aria-label="Split below (C-x 2)"]').click()
                            self.assertEqual(page.locator('.monad-pane-dock').count(), 1)
                        self.assertFalse(errors, f'width {width}: {errors}')
                        self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth-document.documentElement.clientWidth'), 1)
                    except PlaywrightTimeout as exc:
                        self.fail(f'History UI did not become interactive at {width}px: {exc}')
                    finally:
                        page.close()
            finally:
                browser.close()


if __name__ == '__main__':
    unittest.main()
