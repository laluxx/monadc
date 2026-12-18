"""Cycle 21 / one UI foundation across all fifteen Monad interfaces.

Isolated browser tests use set_content, not a network or file navigation. They
verify computed styling and interaction semantics, but do not claim complete
end-to-end application behavior without the local backend.
"""
from __future__ import annotations

from pathlib import Path
import re
import shutil
import unittest

from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parent
PAGES = (
    'index', 'core', 'history', 'changelog', 'blog', 'downloads',
    'settings', 'shortcuts', 'editor', 'reader', 'info', 'wiki',
    'org', 'lisp', 'wisp',
)

try:
    import tinycss2
except ImportError:
    tinycss2 = None
try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None

CHROME = shutil.which('chromium') or shutil.which('chromium-browser')


class FoundationContracts(unittest.TestCase):
    def test_every_page_loads_foundation_last_and_exactly_once(self):
        for name in PAGES:
            with self.subTest(page=name):
                soup = BeautifulSoup((ROOT / f'{name}.html').read_text(), 'html.parser')
                css = [tag.get('href', '').split('?')[0] for tag in soup.head.select('link[rel=stylesheet]')]
                js = [tag.get('src', '').split('?')[0] for tag in soup.head.select('script[src]')]
                self.assertEqual(css[-3:], ['ui-foundation.css', 'src/styles/monad-shell.css', 'assets/react-shell.css'])
                self.assertEqual(css.count('assets/react-shell.css'), 1)
                self.assertEqual(css.count('ui-foundation.css'), 1)
                self.assertEqual(js.count('ui-foundation.js'), 1)
                self.assertEqual(soup.head.select_one('script[src^="ui-foundation.js"]').get('defer'), '')

    def test_wikipedia_uses_canonical_theme_engine(self):
        soup = BeautifulSoup((ROOT / 'wiki.html').read_text(), 'html.parser')
        scripts = [tag.get('src', '').split('?')[0] for tag in soup.head.select('script[src]')]
        self.assertEqual(scripts.count('themes.js'), 1)
        self.assertLess(scripts.index('themes.js'), scripts.index('ui-foundation.js'))

    def test_org_document_styles_are_not_after_foundation(self):
        source = (ROOT / 'org.html').read_text()
        self.assertNotIn('<style>', source)
        self.assertLess(source.index('org-reader.css'), source.index('ui-foundation.css'))

    @unittest.skipUnless(tinycss2, 'tinycss2 required for CSS syntax test')
    def test_stylesheets_parse_without_unexpected_tokens(self):
        for name in ('ui-foundation.css', 'org-reader.css'):
            with self.subTest(name=name):
                rules = tinycss2.parse_stylesheet((ROOT / name).read_text(),
                                                   skip_comments=True, skip_whitespace=True)
                self.assertFalse([rule for rule in rules if rule.type == 'error'])
                self.assertGreater(len(rules), 5)

    def test_foundation_does_not_install_click_capture(self):
        code = (ROOT / 'ui-foundation.js').read_text()
        self.assertNotIn('location.assign(', code)
        self.assertNotIn('window.open(', code)
        self.assertNotIn('event.stopPropagation()', code)
        self.assertIn('aria-current', code)
        self.assertIn('Escape', code)

    def test_no_cross_page_duplicate_active_js_injection(self):
        for page in PAGES:
            source = (ROOT / f'{page}.html').read_text()
            self.assertEqual(len(re.findall(r'ui-foundation\.(css|js)', source)), 2)


@unittest.skipUnless(sync_playwright and CHROME, 'Chromium and Playwright required')
class IsolatedBrowserContracts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.driver = sync_playwright().start()
        cls.browser = cls.driver.chromium.launch(
            executable_path=CHROME, headless=True,
            args=['--no-sandbox', '--disable-dev-shm-usage'])

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.driver.stop()

    def setUp(self):
        self.page = self.browser.new_page(viewport={'width': 1280, 'height': 850})

    def tearDown(self):
        self.page.close()

    def load_style(self, *names):
        for name in names:
            self.page.add_style_tag(content=(ROOT / name).read_text())

    def test_navigation_marks_only_current_destination(self):
        self.page.set_content('''<html><head><base href="http://monad.test/documentation/wiki.html"></head>
          <body data-page="wiki">
          <nav class="wiki-toplinks">
            <a href="wiki.html?article=Type_theory">Wiki</a>
            <a href="index.html">Home</a><a href="editor.html?path=core%2FBool.mon">Source</a>
            <a href="https://external.test/wiki.html">External</a>
          </nav>
          <input type="search" placeholder="Find an article">
          <button id="plain">Click</button></body></html>''')
        self.page.add_script_tag(content=(ROOT / 'ui-foundation.js').read_text())
        self.assertEqual(self.page.locator('a[aria-current="page"]').count(), 1)
        self.assertEqual(self.page.locator('a[aria-current="page"]').first.inner_text(), 'Wiki')
        self.assertIsNone(self.page.locator('nav a[href="index.html"]').get_attribute('aria-current'))
        self.assertEqual(self.page.locator('input[type=search]').get_attribute('aria-label'), 'Find an article')
        self.assertEqual(self.page.locator('button#plain').get_attribute('type'), 'button')

    def test_portal_dropdowns_have_exclusive_open_state_and_escape(self):
        self.page.set_content('''<html><head><base href="http://monad.test/documentation/core.html"></head>
        <body data-page="core"><nav class="portal-nav">
          <a href="core.html">Core</a>
          <details class="portal-more-menu" id="more"><summary>More</summary><div>
          <a href="wiki.html">Wiki</a></div></details>
          <details class="portal-page-menu" id="pages"><summary>Pages</summary><div>
          <a href="settings.html">Settings</a></div></details></nav>
          <button id="outside">Outside</button></body></html>''')
        self.page.add_script_tag(content=(ROOT / 'ui-foundation.js').read_text())
        self.assertEqual(self.page.locator('nav > a').get_attribute('aria-current'), 'page')
        self.page.locator('#more > summary').click()
        self.assertTrue(self.page.locator('#more').evaluate('(el) => el.open'))
        self.page.locator('#pages > summary').click()
        self.assertFalse(self.page.locator('#more').evaluate('(el) => el.open'))
        self.assertTrue(self.page.locator('#pages').evaluate('(el) => el.open'))
        self.page.keyboard.press('Escape')
        self.assertFalse(self.page.locator('#pages').evaluate('(el) => el.open'))
        self.assertEqual(self.page.evaluate('document.activeElement.textContent.trim()'), 'Pages')
        self.page.locator('#more > summary').click()
        self.page.locator('#outside').click()
        self.assertFalse(self.page.locator('#more').evaluate('(el) => el.open'))

    def test_wikipedia_themes_control_background_ink_and_buttons(self):
        self.page.set_content('''<html><body class="wiki-full-page"><div class="wiki-layout">
          <header class="wiki-topbar"><a class="wiki-logo" href="#">Monad</a></header>
          <aside class="wiki-sidebar"><p>Library</p></aside>
          <main class="wiki-main"><div class="wiki-search-toolbar"><div class="wiki-search-row">
          <input type="search" value="Monad"><button>Search</button></div></div>
          <section class="wiki-reading-column"><h1 class="wiki-article-title">Article</h1><p class="wiki-article-paragraph">Body</p></section></main>
          <aside class="wiki-right-pane">Contents</aside></div></body></html>''')
        self.load_style('wiki-reader.css', 'ui-foundation.css')
        for theme, paper, raised, ink, accent, strong in (
            ('paper', '#f3f0e8', '#faf8f2', '#202721', '#28483a', '#1a352a'),
            ('night', '#111915', '#1a241e', '#e5eee6', '#a5c7a7', '#d7e9d4'),
        ):
            with self.subTest(theme=theme):
                self.page.evaluate('''({theme, paper, raised, ink, accent, strong}) => {
                  const root=document.documentElement;
                  root.dataset.theme=theme;
                  for (const [key,val] of Object.entries({'--paper':paper, '--paper-raised':raised,
                    '--ink':ink,'--pine':accent,'--pine-deep':strong})) root.style.setProperty(key,val);
                }''', dict(theme=theme, paper=paper, raised=raised, ink=ink, accent=accent, strong=strong))
                values = self.page.evaluate('''() => {
                    const c=(s,p)=>getComputedStyle(document.querySelector(s))[p];
                    return [c('.wiki-topbar','backgroundColor'), c('.wiki-sidebar','backgroundColor'),
                      c('.wiki-search-row button','backgroundColor'), c('.wiki-search-row button','color')];
                }''')
                self.assertEqual(values[0], _rgb(raised))
                self.assertEqual(values[2], _rgb(strong))
                self.assertEqual(values[3], _rgb(paper))
                self.assertNotEqual(values[1], values[0])

    def test_mobile_org_navigation_is_visible(self):
        self.page.set_viewport_size({'width': 360, 'height': 740})
        self.page.set_content('''<html><body class="org-document-page"><header class="org-page-topbar">
          <a href="index.html">M / Monad</a><strong>ORG · HYPERTEXT</strong>
          <nav><a href="info.html">Info</a><a href="editor.html">Source</a><a href="wiki.html">Wiki</a></nav>
          <button>Commands</button></header><main class="org-full-window">Text</main></body></html>''')
        self.load_style('site.css', 'org-reader.css', 'ui-foundation.css')
        self.assertTrue(self.page.locator('.org-page-topbar nav').is_visible())
        self.assertEqual(self.page.locator('.org-page-topbar nav').evaluate('(el) => getComputedStyle(el).display'), 'flex')
        self.assertGreater(self.page.locator('.org-page-topbar nav a').first.bounding_box()['width'], 20)

    def test_shared_focus_ring_and_reduced_motion(self):
        self.page.set_content('''<html><body class="wiki-full-page"><input id="search" type="search">
          <button id="action" type="button">Action</button></body></html>''')
        self.load_style('wiki-reader.css', 'ui-foundation.css')
        self.page.locator('#action').focus()
        self.assertEqual(self.page.locator('#action').evaluate('(el) => getComputedStyle(el).outlineWidth'), '3px')
        self.page.emulate_media(reduced_motion='reduce')
        self.assertEqual(self.page.locator('#action').evaluate('(el) => getComputedStyle(el).transitionDuration'), '1e-05s')


def _rgb(value):
    rgb = tuple(int(value[offset:offset + 2], 16) for offset in (1, 3, 5))
    return f'rgb({rgb[0]}, {rgb[1]}, {rgb[2]})'


if __name__ == '__main__':
    unittest.main()
