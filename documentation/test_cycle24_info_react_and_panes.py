"""Cycle 24 source, keyboard and API contracts, runnable without npm/network."""
from __future__ import annotations
import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent
TS = ROOT / 'src'
PAGES = ('index','core','history','changelog','blog','downloads','settings',
         'shortcuts','editor','reader','info','wiki','org','lisp','wisp','source')
RETIRED = ('info-reader.js','info-reader.css','info-windows.js','info-window-layout.js',
           'info-buffer-state.js','info-rich-text.js','info-fluent.js')

class ReactInfoPort(unittest.TestCase):
    def test_info_page_is_react_only_and_old_info_system_is_retired(self):
        html=(ROOT/'info.html').read_text()
        self.assertIn('id="info-react-root"',html)
        self.assertIn('assets/react-shell.js?v=26',html)
        self.assertNotIn('info-reader.js',html)
        self.assertNotIn('info-window-layout.js',html)
        self.assertIn('src/features/info/info-react.css',html)
        for name in RETIRED:
            self.assertFalse((ROOT/name).exists(),name)
    def test_every_page_has_one_shared_pane_entry(self):
        for page in PAGES:
            with self.subTest(page=page):
                html=(ROOT/f'{page}.html').read_text()
                self.assertEqual(len(re.findall(r'<script\b[^>]*src="assets/react-shell.js',html)),1)
                self.assertEqual(html.count('src/features/workspace/pane-workspace.css'),1)
    def test_react_info_owns_real_navigation_search_and_reading(self):
        # Cycle 26 moves the old monolithic reader into composable controllers,
        # layout, API clients and dedicated rendering components. Verify the
        # complete behavior across modules rather than one historical file.
        app=(TS/'features/info/InfoApp.tsx').read_text()
        model=(TS/'features/info/useInfoReader.ts').read_text()
        article=(TS/'features/info/InfoArticle.tsx').read_text()
        panels=(TS/'features/info/InfoPanels.tsx').read_text()
        sidebar=(TS/'features/info/InfoSidebar.tsx').read_text()
        for symbol in ('useInfoReader','InfoArticle','InfoLibrary','InfoOutline',
                       'InfoSearchPanel','monad:info-command'):
            self.assertIn(symbol,app)
        for symbol in ('loadInfoNode','loadInfoCatalog','window.history.pushState','popstate'):
            self.assertIn(symbol,model)
        for symbol in ('InfoText','info-react-article','onNavigate={navigate}'):
            self.assertIn(symbol,article)
        for symbol in ('searchInfo','info-react-search'):
            self.assertIn(symbol,panels)
        for symbol in ('info-react-manual-filter','info-react-toc-filter'):
            self.assertIn(symbol,sidebar)
        api=(TS/'features/info/info-api.ts').read_text()
        for endpoint in ('/__api/info/manuals','/__api/info/node','/__api/info/search'):
            self.assertIn(endpoint,api)
        text=(TS/'features/info/InfoText.tsx').read_text()
        self.assertNotIn('dangerouslySetInnerHTML',text)
        self.assertIn('validTarget(link.target)',text)
    def test_single_palette_used_in_info_and_other_pages(self):
        shell=(TS/'app/shell/MonadShell.tsx').read_text()
        main=(TS/'main.tsx').read_text()
        self.assertIn('<CommandPalette />',shell)
        self.assertIn('installInfoCommandBridge()',main)
        self.assertNotIn('info-command-dialog', (ROOT/'info.html').read_text())
    def test_sitewide_two_pane_commands_and_safe_embedded_navigation(self):
        component=(TS/'features/workspace/PaneWorkspace.tsx').read_text()
        model=(TS/'systems/workspace/pane-model.ts').read_text()
        for binding in ("'2':'split-horizontal'","'3':'split-vertical'","o:'other'","'1':'only'"):
            self.assertIn(binding,component)
        self.assertIn('event.stopImmediatePropagation()',component)
        self.assertIn('isComposing',component)
        self.assertIn('input,textarea,select',component)
        self.assertIn('location.origin',component)
        self.assertIn('otherWorkspacePane',component)
        self.assertIn('splitWorkspace',component)
        self.assertIn('secondaryHref',model)
        self.assertIn('state.secondaryHref)',model)
    def test_cleanup_does_not_touch_already_migrated_info(self):
        result=subprocess.run(['python3',str(ROOT/'apply_cycle24_cleanup.py'),'--check'],
                              capture_output=True,text=True)
        self.assertEqual(result.returncode,0,result.stdout + result.stderr)
        self.assertIn('0 retired GNU Info files listed',result.stdout)
        self.assertTrue((ROOT/'assets/react-shell.css').is_file())

    def test_incremental_build_has_css_output(self):
        config=(ROOT/'vite.config.mts').read_text()
        self.assertIn("cssFileName: 'react-shell'",config)
        self.assertIn('emptyOutDir: false',config)
    @unittest.skipUnless(shutil.which('node'),'Node required for pure model contracts')
    def test_workspace_state_machine(self):
        program=r'''
const ts=require(process.argv[1]), fs=require('fs'),vm=require('vm');
const source=fs.readFileSync(process.argv[2],'utf8');
const compiled=ts.transpileModule(source,{compilerOptions:{module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2022}}).outputText;
const module={exports:{}};vm.runInNewContext(compiled,{module,exports:module.exports,URL,URLSearchParams,Object,RegExp});
const x=module.exports,assert=require('assert');
const initial=x.SINGLE_PANE, current='/documentation/info.html?manual=proof&node=Top';
const a=x.splitWorkspace(initial,'vertical',current);
assert.equal(a.axis,'vertical');assert.equal(a.active,0);
assert.equal(a.secondaryHref,current);
const b=x.otherWorkspacePane(a);assert.equal(b.active,1);
assert.equal(x.otherWorkspacePane(b).active,0);
const c=x.splitWorkspace(b,'horizontal','/documentation/core.html');
assert.equal(c.axis,'horizontal');assert.equal(c.secondaryHref,current);
const d=x.onlyWorkspacePane(c);assert.equal(d.axis,null);assert.equal(d.secondaryHref,null);
assert.equal(x.embeddedHref(current).includes('monad_pane=1'),true);
assert.equal(x.cleanPaneHref(x.embeddedHref(current)),current);
assert.equal(x.validateWorkspaceState({axis:'vertical',active:1,secondaryHref:'javascript:alert(1)'}).axis,null);
console.log('state model passed');
'''
        compiler=Path(shutil.which('tsc')).resolve().parent.parent/'lib/node_modules/typescript'
        if not compiler.exists():compiler=Path('/opt/nvm/versions/node/v22.16.0/lib/node_modules/typescript')
        if not compiler.exists():self.skipTest('TypeScript compiler missing')
        result=subprocess.run(['node','-e',program,str(compiler),str(TS/'systems/workspace/pane-model.ts')],
                              capture_output=True,text=True,timeout=15)
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertIn('state model passed',result.stdout)

if __name__=='__main__':unittest.main()
