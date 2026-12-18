"""Cycle 25: real React Source Desk and compatibility contracts.

These tests are network-free. Run `node tests/react_source_smoke.cjs` after
`npm run build` to exercise the compiled frontend at desktop and mobile widths.
"""
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parent
SRC = ROOT / 'src'


class ReactSourcePort(unittest.TestCase):
    def test_react_source_is_real_page_not_legacy_redirect(self):
        html = (ROOT/'source.html').read_text()
        self.assertIn('id="source-react-root"',html)
        self.assertIn('assets/react-shell.js?v=26',html)
        self.assertIn('src/features/source/source-desk.css',html)
        self.assertNotIn('src="editor.js"',html)
        self.assertNotIn('src="editor-runtime.js"',html)
        self.assertIn('<SourceDesk/>',(SRC/'main.tsx').read_text())

    def test_react_source_has_separate_typed_components(self):
        files = ['SourceDesk.tsx','SourceTree.tsx','SourceCode.tsx','SourceInspector.tsx',
                 'source-model.ts','source-api.ts','source-desk.css']
        for name in files:
            with self.subTest(name=name):
                self.assertGreater((SRC/'features/source'/name).stat().st_size,500)
        source = (SRC/'features/source/SourceDesk.tsx').read_text()
        for component in ('<SourceTree','<SourceCode','<SourceInspector','<IconAction','<Action'):
            self.assertIn(component,source)
        self.assertNotIn('dangerouslySetInnerHTML',(SRC/'features/source/SourceCode.tsx').read_text())
        self.assertNotIn('editor.js',source)

    def test_source_buffer_is_revision_safe(self):
        api=(SRC/'features/source/source-api.ts').read_text()
        app=(SRC/'features/source/SourceDesk.tsx').read_text()
        model=(SRC/'features/source/source-model.ts').read_text()
        for endpoint in ('/__api/files','/__api/source','/__api/save','/__api/format','/__api/diff'):
            self.assertIn(endpoint,api)
        self.assertIn('sha256',api)
        self.assertIn('hash:receipt.sha256',app)
        self.assertIn('error.status===409',app)
        self.assertIn('Discard unsaved changes',app)
        self.assertIn("window.addEventListener('beforeunload'",app)
        self.assertIn('closeBuffer',model)
        self.assertIn('updateBuffer',model)

    def test_source_nav_and_keyboard_are_shared(self):
        destinations=(SRC/'systems/navigation/destinations.ts').read_text()
        pane=(SRC/'features/workspace/PaneWorkspace.tsx').read_text()
        self.assertIn('source.html',destinations)
        self.assertIn('<PaneWorkspace/>',(SRC/'main.tsx').read_text())
        for key in ("'2':'split-horizontal'","'3':'split-vertical'","o:'other'","'1':'only'"):
            self.assertIn(key,pane)
        source=(SRC/'features/source/SourceDesk.tsx').read_text()
        for key in ("key==='j'","key==='n'","key==='p'","key==='/'"):
            self.assertIn(key,source)
        self.assertIn('editable(event.target)',source)

    def test_responsive_source_and_accessible_buttons(self):
        css=(SRC/'features/source/source-desk.css').read_text()
        self.assertIn('@container source-shell (max-width:740px)',css)
        self.assertIn('@container source-shell (max-width:1150px)',css)
        self.assertIn('prefers-reduced-motion:reduce',css)
        app=(SRC/'features/source/SourceDesk.tsx').read_text()
        self.assertIn('ResizeObserver',app)
        self.assertIn('setExplorer(false)',app)
        action=(SRC/'components/primitives/Action.tsx').read_text()
        self.assertIn("typeof children==='string'",action)
        self.assertIn('aria-label=',action)

    def test_build_assets_are_compiled_and_not_node_shims(self):
        js=(ROOT/'assets/react-shell.js').read_text()
        css=(ROOT/'assets/react-shell.css').read_text()
        self.assertGreater(len(js),100_000)
        self.assertGreater(len(css),20_000)
        self.assertNotIn('process.env.NODE_ENV',js)
        self.assertNotIn('require("react")',js)
        self.assertIn('source-app',js)
        self.assertIn('.source-workbar',css)
        vite=(ROOT/'vite.config.mts').read_text()
        self.assertIn("'process.env.NODE_ENV'",vite)
        self.assertIn("'/__api'",vite)

    def test_existing_specialist_editor_retained_during_port(self):
        self.assertTrue((ROOT/'editor.html').exists())
        self.assertTrue((ROOT/'editor.js').exists())
        self.assertNotIn('editor.js',(ROOT/'source.html').read_text())
        app=(SRC/'features/source/SourceDesk.tsx').read_text()
        self.assertIn('Existing editor.html deep links remain supported',app)


if __name__=='__main__':
    unittest.main()
