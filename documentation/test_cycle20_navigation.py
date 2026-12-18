"""Cycle 20 — navigation ownership and real-browser interaction regression.

The temporary static server supplies the shipped documentation resources only.
Compiler/source APIs are deliberately NOT emulated; pane navigation is tested
without claiming that a repository or compiler is present.
"""
from __future__ import annotations

import shutil
import re
import subprocess
import threading
import unittest
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent
NODE = shutil.which('node')
TYPESCRIPT = ROOT / 'node_modules/typescript'
CHROMIUM = shutil.which('chromium') or shutil.which('chromium-browser')
try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None


@unittest.skipUnless(NODE and TYPESCRIPT.exists(), 'Node.js and TypeScript required for navigation policy contracts')
class NavigationContract(unittest.TestCase):
    def test_pages_are_not_editor_routes(self):
        program = r'''
const assert=require('node:assert/strict');
const fs=require('node:fs');
const ts=require('./node_modules/typescript');
const source=fs.readFileSync('./src/systems/navigation/navigation-routing.ts','utf8');
const compiled=ts.transpileModule(source,{compilerOptions:{
  module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2022
}}).outputText;
const loaded={exports:{}};
new Function('exports','require','module',compiled)(loaded.exports,require,loaded);
const nav=loaded.exports.MonadNavigationRouting;
const base='http://localhost:8123/documentation/index.html';
for(const path of [
 'index.html#overview','core.html#builtins','history.html','blog.html',
 'changelog.html','settings.html','downloads.html','shortcuts.html',
 'wiki.html','info.html','org.html','lisp.html','wisp.html',
 'editor.html','reader.html','reader.html?manual=mark/index.html',
 '/documentation/reference/mark/language.html#type'
]) assert.equal(nav.shouldOpenPane(path,base),false,path);
for(const path of [
 'editor.html?path=src%2Fmain.c&line=40#source',
 'editor.html?folder=core%2FType',
 '/core/Syntax/Builtin/Bool.mon',
 '/documentation/README.org',
 '/src/lib.c', '/src/render.html'
]) assert.equal(nav.shouldOpenPane(path,base),true,path);
for(const [path,intent,expect] of [
 ['editor.html','pane',true],
 ['reader.html?manual=mark/index.html','pane',true],
 ['editor.html?path=core%2Fx.mon','page',false],
 ['core.html','pane',false],
 ['https://example.org/hello.mon','pane',false],
 ['mailto:test@example.com','pane',false],
 ['#overview','pane',false],
 ['index.html#other','pane',false],
]) assert.equal(nav.shouldOpenPane(path,base,{intent}),expect,path);
assert.equal(nav.shouldOpenPane('editor.html?path=core%2Fx.mon',base,{pageDestination:true}),false);
assert.equal(nav.classify('info.html',base),'page');
assert.equal(nav.classify('reader.html?manual=x',base),'manual-page');
assert.equal(nav.classify('editor.html?path=x',base),'source');
assert.equal(nav.classify('editor.html',base),'page');
console.log('Website and source-routing scenarios verified');
'''
        result = subprocess.run([NODE, '-e', program], cwd=ROOT,
                                capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stderr)

class QuietStaticHandler(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


@unittest.skipUnless(sync_playwright and CHROMIUM, 'Chromium + Playwright required')
class BrowserNavigation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        handler = partial(QuietStaticHandler, directory=str(ROOT.parent))
        cls.server = ThreadingHTTPServer(('127.0.0.1', 0), handler)
        cls.server.daemon_threads = True
        cls.worker = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.worker.start()
        cls.base = f'http://127.0.0.1:{cls.server.server_port}/documentation/'
        cls.playwright = sync_playwright().start()
        cls.browser = cls.playwright.chromium.launch(
            executable_path=CHROMIUM, headless=True,
            args=['--no-sandbox', '--disable-dev-shm-usage'])
        probe = cls.browser.new_page()
        try:
            probe.goto(cls.base + 'index.html', wait_until='domcontentloaded', timeout=9000)
        except Exception as error:
            if 'ERR_BLOCKED_BY_ADMINISTRATOR' not in str(error):
                raise
            probe.close()
            cls.browser.close()
            cls.playwright.stop()
            cls.server.shutdown()
            cls.server.server_close()
            cls.worker.join(timeout=3)
            raise unittest.SkipTest('Chromium navigation blocked by environment policy') from error
        else:
            probe.close()

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.playwright.stop()
        cls.server.shutdown()
        cls.server.server_close()
        cls.worker.join(timeout=3)

    def test_landing_destinations_open_real_pages(self):
        for selector, destination in (
            ('.landing-path--core', 'core.html'),
            ('.landing-path--info', 'info.html'),
            ('.landing-path--source', 'editor.html'),
            ('.landing-path--org', 'org.html'),
            ('.landing-path--wiki', 'wiki.html'),
            ('.landing-path--keys', 'shortcuts.html'),
            ('a[href="reader.html?manual=mark/index.html"]', 'reader.html'),
        ):
            with self.subTest(destination=destination):
                page = self.browser.new_page(viewport={'width': 1900, 'height': 920})
                try:
                    page.goto(self.base + 'index.html', wait_until='domcontentloaded')
                    page.locator(selector).first.click(timeout=15000)
                    page.wait_for_url(f'**/{destination}*', timeout=15000)
                    self.assertEqual(page.url.split('?')[0].split('#')[0].rsplit('/', 1)[-1], destination)
                finally:
                    page.close()

    def test_portal_nav_and_content_links_are_not_captured(self):
        page = self.browser.new_page(viewport={'width': 1880, 'height': 900})
        try:
            page.goto(self.base + 'core.html', wait_until='domcontentloaded')
            page.locator('.portal-more-menu > summary').click()
            page.locator('.portal-more-menu a[data-destination="history"]').click()
            page.wait_for_url('**/history.html*')
            self.assertNotIn('source-pane-open', page.locator('.site-frame').get_attribute('class'))
            page.locator('.portal-nav a[data-destination="blog"]').click()
            page.wait_for_url('**/blog.html*')
            page.locator('.portal-brand').click()
            page.wait_for_url('**/index.html#overview')
        finally:
            page.close()

    def test_explicit_source_deep_link_keeps_companion_pane(self):
        page = self.browser.new_page(viewport={'width': 2160, 'height': 1100})
        try:
            page.goto(self.base + 'index.html', wait_until='domcontentloaded')
            page.locator('.sigma-symbol-link').click()
            page.locator('.site-frame.source-pane-open').wait_for(timeout=12000)
            self.assertIn('editor.html?path=', page.locator('#source-editor-frame').get_attribute('src'))
            self.assertIn('/documentation/index.html', page.url)
            page.go_back(wait_until='domcontentloaded')
            page.wait_for_function("!document.querySelector('.site-frame').classList.contains('source-pane-open')")
        finally:
            page.close()

    def test_editor_structured_source_feature_is_initialized(self):
        page = self.browser.new_page(viewport={'width': 1800, 'height': 900})
        try:
            page.goto(self.base + 'editor.html', wait_until='domcontentloaded')
            page.wait_for_function('Boolean(window.MonadCommentHeadings)', timeout=15000)
            self.assertTrue(page.locator('#source-comment-headings').count())
            self.assertTrue(page.locator('#source-structured-view').count())
        finally:
            page.close()


@unittest.skipUnless(sync_playwright and CHROMIUM, 'Chromium + Playwright required')
class IsolatedDomContract(unittest.TestCase):
    """Inspect actual markup in Chromium without relying on blocked HTTP navigation."""
    def test_real_page_anchors_have_intentional_routes(self):
        with sync_playwright() as tool:
            browser = tool.chromium.launch(executable_path=CHROMIUM, headless=True,
                                           args=['--no-sandbox', '--disable-dev-shm-usage'])
            try:
                page = browser.new_page()
                for name in ('index', 'core', 'history', 'blog', 'shortcuts'):
                    html = (ROOT / f'{name}.html').read_text(encoding='utf8')
                    # Script execution is tested separately; no missing API is simulated.
                    html = re.sub(r'<script\b[^>]*>.*?</script>', '', html,
                                  flags=re.I | re.S)
                    page.set_content(html)
                    page.add_script_tag(
                        content=(ROOT / 'assets/react-shell.js').read_text(),
                        type='module',
                    )
                    page.wait_for_function('Boolean(window.MonadNavigationRouting)')
                    actual = page.evaluate('''() => [...document.querySelectorAll('a[href]')].map(a => ({
                        href:a.getAttribute('href'),
                        pane:MonadNavigationRouting.shouldOpenPane(
                            a.getAttribute('href'),
                            'http://localhost/documentation/index.html',
                            {intent:a.dataset.monadOpen||'',pageDestination:a.hasAttribute('data-destination')}
                        )
                    }))''')
                    destinations = [a for a in actual if a['href'].split('?')[0].split('#')[0].endswith('.html')]
                    self.assertIsInstance(destinations, list, name)
                    for anchor in destinations:
                        href = anchor['href']
                        if 'editor.html?' in href and ('path=' in href or 'folder=' in href):
                            self.assertTrue(anchor['pane'], f'{name}: {href}')
                        else:
                            self.assertFalse(anchor['pane'], f'{name}: {href}')
            finally:
                browser.close()


if __name__ == '__main__':
    unittest.main()
