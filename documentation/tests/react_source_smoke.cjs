/* Cycle 25 isolated browser smoke. Requires npm dependencies, no network or
 * localhost navigation: the Python HTTP server can be checked separately. */
const { chromium } = require('playwright');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const root = path.resolve(__dirname, '..');
const cssFiles = [
  'site.css', 'portal.css', 'ui-foundation.css',
  'src/styles/monad-shell.css',
  'src/features/workspace/pane-workspace.css',
  'src/features/source/source-desk.css',
  'assets/react-shell.css',
];
async function verify(page, width) {
  const errors = [];
  page.on('pageerror', e => errors.push(e.message));
  await page.setViewportSize({ width, height: 840 });
  await page.setContent('<!doctype html><html><head><meta name="viewport" content="width=device-width, initial-scale=1"></head><body class="source-react-page" data-page="source-desk"><header class="portal-header monad-shell-header"></header><div id="source-react-root"></div></body></html>');
  await page.evaluate(() => {
    window.history.pushState = () => {};
    window.history.replaceState = () => {};
    window.testWrites = [];
    window.fetch = async (request, options = {}) => {
      const url = String(request);
      let payload;
      if (url.startsWith('/__api/files')) payload = {
        files: ['core/Test.mon'], entries: [{ path: 'core/Test.mon', kind: 'text', suffix: '.mon', modified: 1, size: 100 }],
      };
      else if (url.startsWith('/__api/source')) payload = {
        kind: 'text', path: 'core/Test.mon', content: 'module Test where\nnot : Bool → Bool\nnot x = x\n',
        editable: true, sha256: 'initial-sha', modified: 1, size: 75,
      };
      else if (url.startsWith('/__api/save')) {
        window.testWrites.push(JSON.parse(options.body));
        payload = { path: 'core/Test.mon', sha256: 'new-sha', size: 80 };
      }
      else if (url.startsWith('/__api/diff')) payload = { path: 'core/Test.mon', added: 1, removed: 0, baseline: 'opened source', binary: false };
      else if (url.startsWith('/__api/format')) payload = { path: 'core/Test.mon', content: 'module Test where\n', changed: true };
      else return new Response(JSON.stringify({ error: `Unmocked endpoint ${url}` }), { status: 404 });
      return new Response(JSON.stringify(payload), { status: 200, headers: { 'Content-Type': 'application/json' } });
    };
  });
  for (const file of cssFiles) await page.addStyleTag({ content: fs.readFileSync(path.join(root, file), 'utf8') });
  await page.addScriptTag({ content: fs.readFileSync(path.join(root, 'assets/react-shell.js'), 'utf8'), type: 'module' });
  await page.waitForSelector('.source-app', { timeout: 10000 });
  assert.equal(await page.locator('.monad-shell-header nav').count() > 0, true, 'React shell renders');
  assert.equal(await page.locator('[data-source-filter]').count(), width < 741 ? 0 : 1, 'Explorer responsive default');
  if (width < 741) await page.getByRole('button', { name: 'Toggle file explorer' }).click();
  await page.locator('[data-source-filter]').fill('Test.mon');
  await page.getByRole('treeitem').last().click();
  await page.waitForSelector('.source-file-title strong');
  assert.equal((await page.locator('.source-file-title strong').textContent()).trim(), 'Test.mon');
  if (width < 741) assert.equal(await page.locator('.source-tree').count(), 0, 'Mobile explorer closes on selection');
  await page.getByRole('button', { name: 'Edit', exact: true }).click();
  await page.getByRole('textbox', { name: /Edit core\/Test\.mon/ }).fill('module Test where\nnot x = x\n');
  assert.equal(await page.locator('.source-badge--warning').count(), 1, 'Dirty draft visible');
  await page.getByRole('button', { name: 'Save', exact: true }).click();
  await page.waitForFunction(() => window.testWrites?.length === 1);
  assert.equal((await page.evaluate(() => window.testWrites[0])).sha256, 'initial-sha', 'Conflict-safe save uses initial hash');
  await page.waitForFunction(() => document.querySelectorAll('.source-badge--warning').length === 0);
  assert.equal(await page.locator('.source-badge--warning').count(), 0, 'Save clears draft status');
  await page.getByRole('button', { name: 'Find in file' }).click();
  assert.equal(await page.getByRole('searchbox', { name: 'Find in source' }).count(), 1);
  assert.deepEqual(errors, [], 'No JavaScript runtime exceptions');
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth > innerWidth + 1);
  assert.equal(overflow, false, 'No horizontal viewport overflow');
}
(async () => {
  const browser = await chromium.launch({ executablePath: process.env.CHROMIUM_PATH || chromium.executablePath(), headless: true, args: ['--no-sandbox', '--disable-dev-shm-usage'] });
  try {
    for (const width of [1500, 390]) {
      const page = await browser.newPage();
      await verify(page, width);
      await page.close();
      console.log(`React Source Desk ${width}px: PASS`);
    }
  } finally { await browser.close(); }
})().catch(error => { console.error(error); process.exitCode = 1; });
