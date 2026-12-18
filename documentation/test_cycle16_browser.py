"""Isolated browser test of the semantic landing page and its shared commands.

Uses local fixture responses, not a claim that the production compiler is online.
"""
import re
import shutil
import unittest
from pathlib import Path

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None

ROOT = Path(__file__).resolve().parent
BROWSER = shutil.which('chromium') or shutil.which('chromium-browser')


@unittest.skipUnless(sync_playwright and BROWSER, 'Chromium + Playwright required')
class LandingBrowserTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.playwright = sync_playwright().start()
        cls.browser = cls.playwright.chromium.launch(headless=True, executable_path=BROWSER,
                args=['--no-sandbox', '--disable-dev-shm-usage'])

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.playwright.stop()

    def page(self, viewport, theme='night'):
        page = self.browser.new_page(viewport=viewport)
        errors = []
        page.on('pageerror', lambda error: errors.append(str(error)))
        html = (ROOT / 'index.html').read_text(encoding='utf8')
        html = re.sub(r'<script\b[^>]*>.*?</script>', '', html, flags=re.S | re.I)
        html = re.sub(r'<link\b[^>]*>', '', html, flags=re.S | re.I)
        page.set_content(html, wait_until='domcontentloaded')
        for css in ('site.css', 'portal.css', 'editor.css', 'repl-workspace.css',
                    'emacs-keys.css', 'landing-fluid.css'):
            page.add_style_tag(content=(ROOT / css).read_text(encoding='utf8'))
        page.add_script_tag(content=(ROOT / 'themes.js').read_text(encoding='utf8'))
        page.evaluate("theme => window.MonadThemes.apply(theme,{persist:false})", theme)
        page.evaluate('''() => {
          window.__dashboardCompilerChecks = 0;
          window.fetch=async(url,opts={})=>{
            const path=new URL(String(url),'http://localhost').pathname;
            let data={},ok=true,status=200;
            if(path==='/__api/compiler-status')data={
              available:++window.__dashboardCompilerChecks===1,
              locations:[{path:'build/bin/monad'}],
            };
            else if(path==='/__api/info/manuals')data={manuals:[{id:'emacs'},{id:'monad'}]};
            else if(path==='/__api/wiki/status')data={ready:false,articles:0};
            else if(path==='/__api/repl/capabilities')data={contract:'monad.repl.v1',available:false,modes:['host','core','wisp']};
            else if(path==='/__api/repl/evaluate'){
              let req=JSON.parse(opts.body);
              data={contract:'monad.repl.v1',id:req.id,ok:false,error:{code:'REPL_NOT_CONNECTED',message:'Runtime not connected'}};
              ok=false;status=501;
            } else {ok=false;status=404;}
            return {ok,status,json:async()=>structuredClone(data)};
          };
        }''')
        for js in ('emacs-keymap.js', 'workspace-commands.js', 'repl-contract.js',
                   'repl-workspace.js', 'monad-icons.js',
                   'landing-interactions.js'):
            page.add_script_tag(content=(ROOT / js).read_text(encoding='utf8'))
        page.add_script_tag(
            content=(ROOT / 'assets/react-shell.js').read_text(encoding='utf8'),
            type='module',
        )
        page.locator('[data-dashboard-state]').first.wait_for()
        page.wait_for_function('''() => [...document.querySelectorAll('[data-dashboard-state]')].every(x=>x.textContent!=='Checking')''')
        return page, errors

    def test_layout_contract_in_both_themes_and_viewports(self):
        for viewport, theme in (({'width':1512,'height':920},'night'),
                                ({'width':390,'height':844},'night'),
                                ({'width':1280,'height':800},'paper')):
            with self.subTest(theme=theme, viewport=viewport['width']):
                page, errors = self.page(viewport, theme)
                checks = page.evaluate('''() => ({
                    overflow:document.documentElement.scrollWidth>innerWidth,
                    borders:[...document.querySelectorAll('.landing-section')].map(el=>getComputedStyle(el).borderWidth),
                    cards:document.querySelectorAll('.dashboard-card,.surface-card,.syntax-card').length,
                    icons:document.querySelectorAll('#dashboard .monad-icon').length,
                    statuses:[...document.querySelectorAll('[data-dashboard-state]')].map(el=>el.textContent),
                })''')
                self.assertFalse(checks['overflow'], checks)
                self.assertTrue(all(border == '0px' for border in checks['borders']), checks)
                self.assertEqual(checks['cards'], 0)
                self.assertGreaterEqual(checks['icons'], 12)
                self.assertEqual(checks['statuses'], ['Available','Available','Not connected','Not connected'])
                self.assertFalse(errors, errors)
                page.close()

    def test_repl_palette_keymap_copy_and_clickable_guide(self):
        page, errors = self.page({'width':1512,'height':920})
        page.locator('.landing-refresh').click()
        page.wait_for_function('''() => document.querySelector(
          '[data-dashboard-status="compiler"] [data-dashboard-state]'
        )?.textContent.trim() === 'Not connected' ''')
        page.locator('[data-repl-launch="wisp"]').click()
        self.assertEqual(page.locator('dialog.monad-repl-dialog[open]').count(), 1)
        self.assertIn('Wisp REPL', page.locator('.repl-mode-title').inner_text())
        page.locator('.repl-close').click()
        # Cycle 22: M-x dispatches to the one shared site palette rather than
        # constructing an independent .monad-command-dialog.
        page.evaluate("""() => {
          window.__commandOpens = [];
          document.addEventListener('monad-open-command-palette',
            event => window.__commandOpens.push(event.detail));
        }""")
        page.locator('[data-monad-command="execute-extended-command"]').click()
        self.assertEqual(page.evaluate('window.__commandOpens.length'), 1)
        self.assertEqual(page.locator('.monad-command-dialog').count(), 0)
        page.keyboard.press('Control+c')
        page.keyboard.press('Control+r')
        self.assertEqual(page.locator('dialog.monad-repl-dialog[open]').count(), 1)
        page.locator('.repl-close').click()
        copy_button = page.locator('.dashboard-copy[data-copy-command="./make all"]')
        copy_button.click()
        page.wait_for_function('''() => {
          const button = document.querySelector('.dashboard-copy[data-copy-command="./make all"]');
          return button?.textContent.includes('Copy unavailable');
        }''')
        self.assertTrue(copy_button.is_disabled())
        page.wait_for_function('''() => {
          const button = document.querySelector('.dashboard-copy[data-copy-command="./make all"]');
          return button && !button.disabled && button.textContent.trim() === 'Copy';
        }''', timeout=3000)
        self.assertEqual(page.locator('.landing-path--info').get_attribute('href'), 'info.html')
        self.assertFalse(errors, errors)
        page.close()


if __name__ == '__main__':
    unittest.main()
