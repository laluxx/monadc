"""Cycle 7: editor-quality GNU Info reading, real links, and Emacs windows.

Chromium uses isolated DOM plus the actual GNU Info parser; localhost
navigation is disallowed in some CI environments. The backend HTTP tests
remain in test_info_reader.py and are not replaced by these UI contracts.
"""
from __future__ import annotations

import asyncio
import re
import shutil
import subprocess
import unittest
from pathlib import Path

from documentation import info_backend

ROOT = Path(__file__).parent


@unittest.skipUnless(shutil.which("node"), "Node.js required for pure JS contracts")
class InfoFluentPureTests(unittest.TestCase):
    @unittest.skip('Retired Info DOM/window system; superseded by test_cycle24_info_react_and_panes')
    def test_reader_helpers_handle_unicode_and_untrusted_bookmarks(self):
        script = r"""
const assert = require('node:assert/strict');
const api = require('./info-fluent.js');
assert.deepEqual(api.findMatches('∀ x → Σ y. ∀ x', '∀'),
 [{start:0,end:1},{start:11,end:12}]);
assert.deepEqual(api.findMatches('GNU Info and info','info'),
 [{start:4,end:8},{start:13,end:17}]);
assert.equal(api.findMatches('x','',100).length,0);
assert.equal(api.cleanLocation({manual:'../etc',node:'Top'}),null);
assert.equal(api.cleanLocation({manual:'emacs',node:'Top\0bad'}),null);
assert.equal(api.locationKey({manual:'emacs',node:'Top'}),'(emacs)Top');
const list=api.normalizeBookmarks([
 {manual:'emacs',node:'Top',label:'Emacs'},
 {manual:'emacs',node:'Top',label:'duplicate'},
 {manual:'../etc',node:'Top',label:'unsafe'},
 {manual:'info',node:'Top',label:'Reference'}]);
assert.equal(list.length,2);
assert.deepEqual(list.map(x=>x.label),['Emacs','Reference']);
"""
        result = subprocess.run([shutil.which("node"), "-e", script], cwd=ROOT,
                                text=True, capture_output=True, check=False)
        self.assertEqual(result.returncode, 0, result.stderr)

    @unittest.skip('Retired Info DOM/window system; superseded by test_cycle24_info_react_and_panes')
    def test_flat_semantic_shell_and_real_api_paths(self):
        html = (ROOT / "info.html").read_text("utf8")
        self.assertIn('<main class="info-main"', html)
        self.assertIn('id="info-window-host"', html)
        self.assertIn('id="info-toggle-library"', html)
        self.assertIn('id="info-toggle-outline"', html)
        self.assertIn('id="info-drawer-scrim"', html)
        self.assertIn('src="info-fluent.js"', html)
        self.assertNotIn('grid-template-columns:clamp(208px', (ROOT / "info-reader.css").read_text("utf8"))
        js = (ROOT / "info-reader.js").read_text("utf8")
        self.assertIn('/__api/info/node?', js)
        self.assertIn('info-text-link', js)
        self.assertIn('monad:info-node', js)
        self.assertIn('style.flex=\'\'', (ROOT / "info-window-layout.js").read_text("utf8"))


try:
    from playwright.async_api import async_playwright
except ImportError:
    async_playwright = None


@unittest.skipUnless(async_playwright is not None and shutil.which("chromium"),
                     "Optional Chromium / Playwright interaction test")
class InfoFluentBrowserTests(unittest.TestCase):
    @unittest.skip('Retired Info DOM/window system; superseded by test_cycle24_info_react_and_panes')
    def test_real_info_hyperlinks_drawers_search_and_window_conformance(self):
        manual = info_backend.load("monad-reader",
            {"monad-reader": (ROOT / "info" / "monad-reader.info",)})
        pages = {}
        for idx, node in enumerate(manual.nodes):
            pages[node.name] = {
                "node": node.public("monad-reader", idx + 1, len(manual.nodes)),
                "title": manual.title, "toc": manual.toc(),
                "order_prev": manual.nodes[idx-1].name if idx else None,
                "order_next": manual.nodes[idx+1].name if idx+1 < len(manual.nodes) else None,
            }

        async def exercise():
            async with async_playwright() as p:
                browser = await p.chromium.launch(executable_path=shutil.which("chromium"),
                    headless=True, args=["--no-sandbox", "--disable-dev-shm-usage"])
                try:
                    page = await browser.new_page(viewport={"width": 1360, "height": 830})
                    errors = []
                    page.on("pageerror", lambda e: errors.append(str(e)))
                    html = (ROOT / "info.html").read_text("utf8")
                    html = re.sub(r'<script\b[^>]*>.*?</script>', '', html, flags=re.I | re.S)
                    html = re.sub(r'<link\b[^>]*rel="stylesheet"[^>]*>', '', html, flags=re.I | re.S)
                    await page.set_content(html, wait_until="domcontentloaded")
                    await page.evaluate('''(pages)=>{
                      const storage=new Map();
                      Object.defineProperty(window,'localStorage',{configurable:true,
                        value:{getItem:key=>storage.get(key)||null,
                          setItem:(key,value)=>storage.set(key,String(value)),
                          removeItem:key=>storage.delete(key)}});
                      history.replaceState=()=>{};history.pushState=()=>{};
                      window.fetch=async path=>{
                        const uri=new URL(String(path),'http://localhost');
                        let data;
                        if(uri.pathname.includes('/__api/info/manuals'))
                          data={manuals:[{id:'monad-reader',title:'Monad Reader'}],has_dir:false};
                        else if(uri.pathname.includes('/__api/info/node'))
                          data=pages[uri.searchParams.get('node')||'Top']||{error:'No node'};
                        else if(uri.pathname.includes('/__api/wiki/status'))data={ready:false};
                        else data={error:'No fixture '+uri.pathname};
                        return {ok:!data.error,status:data.error?404:200,json:async()=>structuredClone(data)};
                      };
                    }''', pages)
                    for css in ("info-reader.css", "emacs-keys.css", "workspace-commands.css",
                                "buffer-workspace.css", "wiki-context.css", "emacs-help.css"):
                        await page.add_style_tag(content=(ROOT / css).read_text("utf8"))
                    for script in ("emacs-keymap.js", "workspace-commands.js", "info-windows.js","info-buffer-state.js",
                                   "info-window-layout.js", "info-rich-text.js", "info-reader.js",
                                   "wiki-core.js", "org-surface.js", "buffer-workspace.js",
                                   "wiki-context.js", "emacs-help.js", "info-fluent.js"):
                        await page.add_script_tag(content=(ROOT / script).read_text("utf8"))
                    await page.evaluate("MonadInfo.navigate({manual:'monad-reader',node:'Top'})")
                    await page.wait_for_timeout(180)
                    self.assertEqual(await page.locator("#info-node-title").inner_text(),
                                     "Monad Web Info Reader")
                    self.assertGreater(await page.locator(".info-text-link").count(), 3)
                    self.assertFalse(await page.locator("#info-library").is_visible())
                    self.assertEqual(await page.evaluate(
                        "document.documentElement.scrollWidth - innerWidth"), 0)
                    await page.keyboard.press("Control+c")
                    await page.keyboard.press("m")
                    self.assertEqual(await page.locator("#info-library").get_attribute("aria-hidden"), "false")
                    await page.keyboard.press("Escape")
                    self.assertEqual(await page.locator("#info-library").get_attribute("aria-hidden"), "true")
                    # A GNU menu xref, not a fabricated HTML page navigation.
                    first = page.locator('a.info-text-link[data-node="Reading Nodes"]').first
                    await first.hover()
                    await page.wait_for_timeout(450)
                    self.assertIn("Reading Nodes", await page.locator(".info-link-preview").inner_text())
                    await first.click()
                    await page.wait_for_timeout(130)
                    self.assertEqual(await page.locator("#info-current-node").inner_text(), "Reading Nodes")
                    await page.keyboard.press("l")
                    await page.wait_for_timeout(130)
                    self.assertEqual(await page.locator("#info-current-node").inner_text(), "Top")
                    await page.keyboard.press("Control+x")
                    await page.keyboard.press("3")
                    self.assertEqual(await page.locator(".info-window-pane").count(), 2)
                    await page.keyboard.press("Control+x")
                    await page.keyboard.press("1")
                    self.assertEqual(await page.locator(".info-window-pane").count(), 1)
                    await page.set_viewport_size({"width": 390, "height": 840})
                    width = await page.locator(".info-window-pane").evaluate("e=>e.getBoundingClientRect().width")
                    self.assertGreater(width, 380, "Only-window layout must fill mobile width")
                    self.assertEqual(await page.evaluate(
                        "document.documentElement.scrollWidth-innerWidth"), 0)
                    await page.keyboard.press("Control+s")
                    self.assertTrue(await page.locator(".info-findbar").is_visible())
                    await page.locator(".info-findbar input").fill("Info")
                    self.assertGreater(await page.locator("mark.info-find-hit").count(), 0)
                    await page.keyboard.press("Escape")
                    self.assertEqual(await page.locator("mark.info-find-hit").count(), 0)
                    await page.keyboard.press("Control+x")
                    await page.keyboard.press("r")
                    await page.keyboard.press("m")
                    bookmarks = await page.evaluate("MonadInfoFluent.readBookmarks()")
                    self.assertEqual(len(bookmarks), 1)
                    self.assertEqual(bookmarks[0]["node"], "Top")
                    self.assertFalse(errors, f"Browser runtime errors: {errors}")
                finally:
                    await browser.close()

        asyncio.run(exercise())
