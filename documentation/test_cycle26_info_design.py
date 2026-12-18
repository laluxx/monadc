"""Cycle 26: React GNU Info contract and consolidation regressions."""
from __future__ import annotations

import re
import unittest
from pathlib import Path

from documentation.link_integrity import audit

ROOT = Path(__file__).resolve().parent
INFO = ROOT / 'src/features/info'
SHARED = ROOT / 'src/components/reading'


class ReactInfoDesignTests(unittest.TestCase):
    def test_info_is_composed_from_feature_components(self):
        component = (INFO / 'InfoApp.tsx').read_text('utf8')
        for name in ('InfoArticle', 'InfoLibrary', 'InfoOutline', 'InfoSearchPanel',
                     'InfoPreferencesPanel', 'ReadingWorkspace', 'ReadingSheet',
                     'useInfoReader', 'useReadingPreferences'):
            self.assertIn(name, component)
        for name in ('InfoArticle.tsx', 'InfoSidebar.tsx', 'InfoPanels.tsx',
                     'InfoText.tsx', 'info-format.ts', 'useInfoReader.ts'):
            self.assertTrue((INFO / name).is_file(), name)
        self.assertLess(len(component.splitlines()), 150, 'Orchestrator should remain small')

    def test_reading_ui_is_reusable_and_pane_responsive(self):
        primitives = (SHARED / 'ReadingWorkspace.tsx').read_text('utf8')
        css = (SHARED / 'reading-workspace.css').read_text('utf8')
        for item in ('ReadingWorkspace', 'ReadingRailHeading', 'ReadingButton',
                     'ReadingIconButton', 'ReadingField', 'ReadingListButton',
                     'ReadingEmpty', 'ReadingSheet'):
            self.assertIn('function ' + item + '(', primitives)
        self.assertIn('@container reading-host (max-width:1180px)', css)
        self.assertIn('@container reading-host (max-width:760px)', css)
        self.assertIn('prefers-reduced-motion', css)
        self.assertIn('aria-modal="true"', primitives)

    def test_info_structural_renderer_preserves_offsets_and_security(self):
        renderer = (INFO / 'InfoText.tsx').read_text('utf8')
        parser = (INFO / 'info-format.ts').read_text('utf8')
        self.assertIn('infoLinkIntervals', renderer)
        self.assertIn('parseInfoBlocks(node.body)', renderer)
        self.assertIn('infoHref(link.target)', renderer)
        self.assertNotIn('dangerouslySetInnerHTML', renderer)
        for token in ('heading', 'paragraph', 'menu', 'code', 'table', 'definition'):
            self.assertIn("'" + token + "'", parser)
        self.assertIn('Number.isSafeInteger(link.start)', parser)

    def test_original_info_frontend_not_loaded_or_reintroduced(self):
        html = (ROOT / 'info.html').read_text('utf8')
        self.assertIn('id="info-react-root"', html)
        self.assertIn('assets/react-shell.js', html)
        for obsolete in ('info-reader.js', 'info-windows.js', 'info-fluent.js'):
            self.assertNotIn(obsolete, html)
        self.assertNotIn('id="info-minibuffer"', html)
        self.assertNotIn('info-react-modeline', (INFO / 'info-react.css').read_text())

    def test_existing_shared_two_pane_controller_maintained(self):
        source = (ROOT / 'src/features/workspace/PaneWorkspace.tsx').read_text('utf8')
        self.assertIn('PaneWorkspace', source)
        for shortcut in ('x', '2', '3', '1'):
            self.assertIn("'" + shortcut + "'", source)
        self.assertIn("o:'other'", source)
        self.assertIn('.info-article,', source)
        self.assertNotIn('info-windows', (INFO / 'InfoApp.tsx').read_text())

    def test_legacy_navigation_is_replaced_with_typed_api(self):
        main = (ROOT / 'src/main.tsx').read_text('utf8')
        self.assertIn('window.MonadNavigationRouting=MonadNavigationRouting;', main)
        self.assertIn('createRoot(dashboardRoot).render(<DashboardControls/>)', main)
        self.assertIn('id="dashboard-react-status"', (ROOT / 'index.html').read_text('utf8'))
        self.assertTrue(audit(ROOT)['ok'])

    def test_production_assets_are_present(self):
        js = ROOT / 'assets/react-shell.js'
        css = ROOT / 'assets/react-shell.css'
        self.assertTrue(js.is_file() and js.stat().st_size > 10000)
        self.assertTrue(css.is_file() and css.stat().st_size > 10000)
        self.assertIn('assets/react-shell.js?v=26', (ROOT / 'info.html').read_text('utf8'))
        for html in ROOT.glob('*.html'):
            page = html.read_text('utf8')
            if 'assets/react-shell.js' in page:
                self.assertRegex(page, r'assets/react-shell\.css\?v=\d+', html.name)
        self.assertIn('.reading-workspace-frame', css.read_text('utf8'))


if __name__ == '__main__':
    unittest.main()
