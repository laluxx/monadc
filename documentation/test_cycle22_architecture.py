"""Cycle 22 / single shell and command surface, including isolated Chromium.

Network navigation and npm installation are not prerequisites for these tests.
The React source is exercised by its production build in environments with npm
registry access. The test here verifies the live compatibility layer instead.
"""
from __future__ import annotations

from pathlib import Path
import json
import re
import shutil
import unittest
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parent
PAGES = ('index','core','history','changelog','blog','downloads','settings',
         'shortcuts','editor','reader','info','wiki','org','lisp','wisp')
try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None
CHROME = shutil.which('chromium') or shutil.which('chromium-browser')


class SourceContracts(unittest.TestCase):
    def test_every_page_loads_unified_shell(self):
        for page in PAGES:
            with self.subTest(page=page):
                soup = BeautifulSoup((ROOT/f'{page}.html').read_text(), 'html.parser')
                css = [tag.get('href','').split('?')[0] for tag in soup.select('link[rel=stylesheet]')]
                js = [tag.get('src','').split('?')[0] for tag in soup.select('script[src]')]
                self.assertEqual(css[-3:], ['ui-foundation.css','src/styles/monad-shell.css', 'assets/react-shell.css'])
                self.assertEqual(js.count('assets/react-shell.js'),1)
                self.assertEqual(soup.select_one('script[src^="assets/react-shell.js"]').get('type'),'module')

    def test_react_setup_is_progressive(self):
        pkg=json.loads((ROOT/'package.json').read_text())
        self.assertIn('react',pkg['dependencies'])
        self.assertIn('react-dom',pkg['dependencies'])
        self.assertIn('vite',pkg['devDependencies'])
        self.assertTrue((ROOT/'src/app/shell/AppHeader.tsx').exists())
        self.assertTrue((ROOT/'src/components/icons/NytrixIcon.tsx').exists())
        self.assertIn('createRoot(header)',(ROOT/'src/main.tsx').read_text())
        self.assertIn("emptyOutDir: false",(ROOT/'vite.config.mts').read_text())

    def test_no_duplicate_command_dialog(self):
        code=(ROOT/'workspace-commands.js').read_text()
        self.assertNotIn('createPalette()',code)
        self.assertNotIn('monad-command-dialog',code)
        self.assertIn('monad-open-command-palette',code)
        site=(ROOT/'site.js').read_text()
        self.assertIn('item.type === "executable"',site)
        self.assertIn('executeCommand?.(item.id)',site)
        self.assertIn('monad-open-command-palette',site)
        chrome=(ROOT/'page-chrome.js').read_text()
        self.assertEqual(chrome.count('palette.id = "guide-command-palette"'),1)
        self.assertIn('monad-unified-palette',chrome)

    def test_all_nytrix_icons_exist(self):
        css=(ROOT/'src/styles/monad-shell.css').read_text()
        for url in re.findall(r"url\('([^']+\.svg)'\)",css):
            self.assertTrue((ROOT/'src/styles'/url).resolve().is_file(),url)
        self.assertGreaterEqual(css.count('.nytrix--'),20)


@unittest.skipUnless(sync_playwright and CHROME,'Requires Chromium and Playwright')
class IsolatedBrowserContract(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pw=sync_playwright().start()
        cls.browser=cls.pw.chromium.launch(executable_path=CHROME,headless=True,
            args=['--no-sandbox','--disable-dev-shm-usage'])

    @classmethod
    def tearDownClass(cls):
        cls.browser.close();cls.pw.stop()

    def test_single_header_command_palette_and_shortcuts(self):
        page=self.browser.new_page(viewport={'width':1512,'height':900})
        errors=[]
        page.on('pageerror',lambda error:errors.append(str(error)))
        try:
            page.set_content('''<html><head><base href="http://localhost/documentation/index.html"></head>
            <body class="portal-page" data-page="overview"><div class="site-frame">
            <main id="top"><h1>Monad guide</h1><section><h2>Start</h2></section></main>
            </div></body></html>''')
            for name in ('site.css','portal.css','ui-foundation.css','src/styles/monad-shell.css'):
                page.add_style_tag(content=(ROOT/name).read_text())
            page.add_script_tag(content=(ROOT/'page-chrome.js').read_text())
            page.add_script_tag(content=(ROOT/'palette-ui.js').read_text())
            page.add_script_tag(content=(ROOT/'emacs-keymap.js').read_text())
            page.add_script_tag(content=(ROOT/'workspace-commands.js').read_text())
            page.add_script_tag(content=(ROOT/'site.js').read_text())
            page.add_script_tag(
                content=(ROOT/'assets/react-shell.js').read_text(),
                type='module',
            )
            page.locator('.portal-brand').wait_for()
            self.assertEqual(page.locator('.portal-header.monad-shell-header').count(),1)
            self.assertEqual(
                page.locator('.monad-shell-nav [data-destination="overview"]').get_attribute('aria-current'),
                'page',
            )
            page.locator('.monad-shell-more > summary').click()
            self.assertTrue(page.locator('.monad-shell-more').evaluate('(el) => el.open'))
            self.assertEqual(page.locator('dialog.monad-unified-palette').count(),0)
            self.assertEqual(page.locator('dialog.monad-command-dialog').count(),0)
            page.locator('#guide-command-button').click()
            page.locator('#guide-command-palette').wait_for()
            self.assertTrue(page.locator('#guide-command-palette').evaluate('(el)=>el.open'))
            self.assertEqual(page.locator('dialog.monad-unified-palette').count(),1)
            for ink in ('#f3f0e8', '#e3ebe5'):
                page.evaluate('(value) => document.documentElement.style.setProperty("--ui-ink", value)', ink)
                backdrop = page.locator('#guide-command-palette').evaluate('''(el) => {
                  const style = getComputedStyle(el, '::backdrop');
                  return { background: style.backgroundColor, filter: style.backdropFilter };
                }''')
                self.assertEqual(backdrop['background'], 'rgba(0, 0, 0, 0)')
                self.assertIn('blur(8px)', backdrop['filter'])
            self.assertIn('M-x',page.locator('#guide-palette-input').input_value())
            self.assertGreater(page.locator('#guide-palette-results [role=option]').count(),15)
            page.locator('#guide-palette-input').fill('M-x monad-open-core')
            self.assertGreater(page.locator('#guide-palette-results [role=option]').count(),0)
            page.keyboard.press('Escape')
            page.wait_for_function('!document.querySelector("#guide-command-palette")')
            self.assertFalse(errors,errors)
        finally:
            page.close()

    def test_navigation_key_contract_without_typing_interception(self):
        page=self.browser.new_page(viewport={'width':1280,'height':820})
        try:
            page.set_content('''<html><head></head><body data-page="overview">
              <main><h1>Page</h1><h2>First</h2><h2>Second</h2></main>
              <input id="composer" type="text" value=""></body></html>''')
            page.add_script_tag(content=(ROOT/'palette-ui.js').read_text())
            page.add_script_tag(
                content=(ROOT/'assets/react-shell.js').read_text(),
                type='module',
            )
            page.wait_for_function('Boolean(window.MonadNavigationKeys)')
            page.evaluate('''() => {
              window.__moves = [];window.__searches=0;window.__palettes=[];
              window.scrollBy = opts => window.__moves.push(opts.top);
              document.addEventListener('monad-context-search',()=>window.__searches++);
              document.addEventListener('monad-navigation-command',e=>window.__palettes.push(e.detail));
            }''')
            page.locator('body').click(position={'x':15,'y':320})
            page.keyboard.press('j');page.keyboard.press('k')
            self.assertEqual(page.evaluate('window.__moves'),[52,-52])
            page.keyboard.press('/')
            self.assertEqual(page.evaluate('window.__searches'),1)
            page.keyboard.press('Alt+x')
            self.assertEqual(page.evaluate('window.__palettes.at(-1).query'),'M-x ')
            page.keyboard.press('Shift+G');page.keyboard.press('h')
            self.assertEqual(
                page.evaluate('window.__palettes.at(-1).item.id'),
                'overview',
            )
            page.locator('#composer').fill('')
            page.keyboard.type('jknp/')
            self.assertEqual(page.locator('#composer').input_value(),'jknp/')
            self.assertEqual(page.evaluate('window.__moves'),[52,-52])
            self.assertEqual(page.evaluate('window.__searches'),1)
            page.evaluate('''() => {
              const frame = document.createElement('iframe');
              frame.srcdoc = '<!doctype html><body data-page="overview"><input id="frame-composer"></body>';
              document.body.append(frame);
            }''')
            page.wait_for_function(
                'Boolean(document.querySelector("iframe")?.contentDocument?.querySelector("#frame-composer"))',
            )
            page.evaluate('''() => {
              const doc = document.querySelector('iframe').contentDocument;
              window.__frameSearches = 0;
              doc.addEventListener('monad-context-search', () => window.__frameSearches++);
              window.MonadNavigationKeys.attachDocument(doc);
              window.MonadNavigationKeys.attachDocument(doc);
            }''')
            frame_editor = page.frame_locator('iframe').locator('#frame-composer')
            frame_editor.fill('')
            frame_editor.press_sequentially('jknp/')
            self.assertEqual(frame_editor.input_value(),'jknp/')
            self.assertEqual(page.evaluate('window.__frameSearches'),0)
        finally:
            page.close()

    def test_shell_is_single_row_and_without_overflow(self):
        page=self.browser.new_page(viewport={'width':1440,'height':900})
        try:
            page.set_content('''<html><head><base href="http://localhost/documentation/index.html"></head>
              <body class="portal-page" data-page="overview"><main><h1>Documentation</h1></main></body></html>''')
            for name in ('site.css','portal.css','ui-foundation.css','src/styles/monad-shell.css'):
                page.add_style_tag(content=(ROOT/name).read_text())
            page.add_script_tag(content=(ROOT/'page-chrome.js').read_text())
            dimensions=page.evaluate('''() => ({
              overflow:document.documentElement.scrollWidth>window.innerWidth,
              count:document.querySelectorAll('.portal-header').length,
              height:document.querySelector('.portal-header').getBoundingClientRect().height,
              icons:document.querySelectorAll('.monad-shell-header .nytrix').length,
            })''')
            self.assertFalse(dimensions['overflow'],dimensions)
            self.assertEqual(dimensions['count'],1)
            self.assertLessEqual(dimensions['height'],80)
            self.assertGreaterEqual(dimensions['icons'],10)
        finally:
            page.close()
