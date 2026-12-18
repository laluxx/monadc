// Requires the local docs server on 127.0.0.1:8000 and a Playwright Chromium.
const assert = require('node:assert/strict');
const { chromium } = require('playwright');

(async () => {
  const browser = await chromium.launch({
    executablePath: chromium.executablePath(),
    headless: true,
    args: ['--no-sandbox', '--disable-dev-shm-usage'],
  });
  try {
    const page = await browser.newPage({ viewport: { width: 1203, height: 1304 } });
    const errors = [];
    page.on('pageerror', error => errors.push(error.message));
    page.on('console', message => {
      if (message.type() === 'error') errors.push(message.text());
    });
    page.on('response', response => {
      if (response.status() >= 400) errors.push(`${response.status()} ${response.url()}`);
    });
    await page.goto('http://127.0.0.1:8000/documentation/index.html', {
      waitUntil: 'domcontentloaded',
      timeout: 20_000,
    });
    await page.waitForTimeout(3000);
    const navigation = await page.evaluate(() => ({
      route: Boolean(window.MonadNavigationRouting),
      opensSource: window.MonadNavigationRouting?.shouldOpenPane(
        '/documentation/editor.html?path=core%2FTest.mon',
        window.location.href,
      ),
      keepsPagesInBrowser: !window.MonadNavigationRouting?.shouldOpenPane(
        '/documentation/core.html',
        window.location.href,
      ),
      keys: Boolean(window.MonadNavigationKeys),
      search: Boolean(window.MonadSourceSearch),
      shell: window.MonadReactShell,
      bundle: performance.getEntriesByType('resource')
        .filter(entry => entry.name.includes('react-shell.js'))
        .map(entry => entry.name),
    }));
    assert.ok(navigation.route && navigation.opensSource && navigation.keepsPagesInBrowser && navigation.keys,
      JSON.stringify({navigation, errors}));
    await page.waitForFunction(() => {
      const cards = [...document.querySelectorAll('.dashboard-status-card')];
      return cards.length === 4 && cards.every(card => card.dataset.state !== 'checking');
    }, undefined, { timeout: 10_000 });
    assert.equal(await page.locator('[data-dashboard-copy-root] .dashboard-copy').count(), 3);
    await page.getByRole('button', { name: 'Refresh status' }).click();
    await page.waitForFunction(() =>
      [...document.querySelectorAll('.dashboard-status-card')].every(card => card.dataset.state !== 'checking'),
      undefined,
      { timeout: 10_000 },
    );
    const keyboardHints = await browser.newPage({ viewport: { width: 1203, height: 900 } });
    const hintErrors = [];
    keyboardHints.on('pageerror', error => hintErrors.push(error.message));
    keyboardHints.on('response', response => {
      if (response.status() >= 400) hintErrors.push(`${response.status()} ${response.url()}`);
    });
    await keyboardHints.goto('http://127.0.0.1:8000/documentation/changelog.html', {
      waitUntil: 'domcontentloaded',
      timeout: 20_000,
    });
    await keyboardHints.waitForFunction(() =>
      document.querySelector('.changelog-list')?.textContent.includes('Moved local Blog listing'),
      undefined,
      { timeout: 10_000 },
    );
    await keyboardHints.evaluate(() => {
      const selector = [
        'a[href]', 'area[href]', 'button', 'input:not([type="hidden"])', 'select',
        'textarea', 'summary', 'label[for]', 'iframe', 'audio[controls]', 'video[controls]',
        '[contenteditable="true"]', '[role="button"]', '[role="link"]', '[role="menuitem"]',
        '[role="tab"]', '[role="checkbox"]', '[role="radio"]', '[role="switch"]', '[onclick]',
        '[tabindex]:not([tabindex="-1"])',
      ].join(',');
      for (const element of document.querySelectorAll(selector)) {
        element.style.display = 'none';
      }
      const panel = document.createElement('div');
      panel.style.cssText = 'position:fixed;top:74px;left:8px;z-index:1;display:grid;grid-template-columns:repeat(7,100px);gap:8px';
      for (let index = 0; index < 28; index += 1) {
        const button = document.createElement('button');
        button.type = 'button';
        button.textContent = `Target ${index}`;
        button.addEventListener('click', () => {
          window.__linkHintTestActivated = button.textContent;
        });
        panel.append(button);
      }
      document.body.append(panel);
    });
    await keyboardHints.keyboard.press('f');
    await keyboardHints.waitForSelector('[data-link-hints-active="true"]');
    assert.equal(await keyboardHints.locator('.monad-link-hint').count(), 28);
    assert.equal(await keyboardHints.locator('.monad-link-hint[aria-label="Hint a to activate Target 0"]').count(), 1);
    assert.equal(await keyboardHints.locator('.monad-link-hint[aria-label="Hint z to activate Target 25"]').count(), 1);
    assert.equal(await keyboardHints.locator('.monad-link-hint[aria-label="Hint aa to activate Target 26"]').count(), 1);
    await keyboardHints.keyboard.type('aa');
    await keyboardHints.waitForFunction(() => window.__linkHintTestActivated === 'Target 26');
    assert.equal(await keyboardHints.locator('[data-link-hints-active="true"]').count(), 0);
    await keyboardHints.keyboard.press('f');
    await keyboardHints.keyboard.press('Escape');
    assert.equal(await keyboardHints.locator('[data-link-hints-active="true"]').count(), 0);
    assert.deepEqual(hintErrors, []);
    await keyboardHints.close();
    await page.evaluate(() => {
      const frame = document.createElement('iframe');
      frame.id = 'toolbar-smoke-frame';
      frame.style.cssText = 'display:block;width:100vw;height:100dvh;border:0';
      frame.src = '/documentation/editor.html?path=core%2Fprelude%2FData%2FFunctor.mon&line=1&mode=read';
      document.body.append(frame);
    });
    await page.waitForFunction(() => {
      const doc = document.querySelector('#toolbar-smoke-frame')?.contentDocument;
      return doc?.body?.classList.contains('is-embedded') &&
        doc.querySelector('#source-text')?.value.length > 0 &&
        (doc.defaultView.MonadCommentHeadings?.status().sections ?? 0) > 0;
    }, undefined, { timeout: 20_000 });

    const inspect = async () => page.evaluate(() => {
      const doc = document.querySelector('#toolbar-smoke-frame').contentDocument;
      const toolbar = doc.querySelector('.editor-toolbar');
      const list = doc.querySelector('#source-comment-headings-list');
      return {
        toolbar: { width: toolbar.clientWidth, scrollWidth: toolbar.scrollWidth },
        groups: [...toolbar.querySelectorAll('.editor-toolbar-group')].map(group => ({
          label: group.getAttribute('aria-label'),
          width: group.clientWidth,
          scrollWidth: group.scrollWidth,
        })),
        outline: {
          width: list.clientWidth,
          scrollWidth: list.scrollWidth,
          cards: [...list.querySelectorAll('.source-outline-entry')].map(card => ({
            width: card.clientWidth,
            scrollWidth: card.scrollWidth,
          })),
        },
      };
    });
    const wide = await inspect();
    assert.ok(wide.toolbar.width > 0);
    assert.ok(wide.toolbar.scrollWidth <= wide.toolbar.width, JSON.stringify(wide));
    assert.equal(wide.groups.length, 4, JSON.stringify(wide));
    assert.ok(wide.groups.every(group => group.scrollWidth <= group.width), JSON.stringify(wide));
    assert.ok(wide.outline.width > 0);
    assert.ok(wide.outline.scrollWidth <= wide.outline.width, JSON.stringify(wide));
    assert.ok(wide.outline.cards.every(card => card.scrollWidth <= card.width), JSON.stringify(wide));
    await page.setViewportSize({ width: 420, height: 900 });
    await page.waitForTimeout(250);
    const narrow = await inspect();
    assert.ok(narrow.toolbar.scrollWidth <= narrow.toolbar.width, JSON.stringify(narrow));
    assert.ok(narrow.groups.every(group => group.scrollWidth <= group.width), JSON.stringify(narrow));
    assert.ok(narrow.outline.scrollWidth <= narrow.outline.width, JSON.stringify(narrow));
    assert.ok(narrow.outline.cards.every(card => card.scrollWidth <= card.width), JSON.stringify(narrow));
    assert.deepEqual(errors, []);
    const changelog = await browser.newPage();
    const changelogErrors = [];
    changelog.on('pageerror', error => changelogErrors.push(error.message));
    changelog.on('response', response => {
      if (response.status() >= 400) changelogErrors.push(`${response.status()} ${response.url()}`);
    });
    await changelog.goto('http://127.0.0.1:8000/documentation/changelog.html', {
      waitUntil: 'domcontentloaded',
      timeout: 20_000,
    });
    await changelog.waitForFunction(() => {
      const content = document.querySelector('.changelog-list')?.textContent ?? '';
      return content.includes('Ported the full Source Desk workspace to typed React') &&
        content.includes('Moved changelog source loading') &&
        content.includes('Moved local Blog listing');
    }, undefined, { timeout: 10_000 });
    assert.ok(await changelog.locator('.changelog-list code').count() > 0);
    assert.deepEqual(changelogErrors, []);
    await changelog.close();
    const blog = await browser.newPage({ viewport: { width: 1000, height: 900 } });
    const blogErrors = [];
    blog.on('pageerror', error => blogErrors.push(error.message));
    blog.on('response', response => {
      if (response.status() >= 400) blogErrors.push(`${response.status()} ${response.url()}`);
    });
    await blog.goto('http://127.0.0.1:8000/documentation/blog.html', {
      waitUntil: 'domcontentloaded',
      timeout: 20_000,
    });
    await blog.waitForFunction(() => document.querySelector('.blog-post-card'), undefined, { timeout: 10_000 });
    const firstPost = blog.locator('.blog-post-card').first();
    await firstPost.locator('.post-comment-toggle').click();
    const discussion = firstPost.locator('.post-discussion');
    await blog.waitForFunction(() =>
      document.querySelector('.blog-post-card .post-discussion')?.getAttribute('aria-busy') === 'false',
      undefined,
      { timeout: 10_000 },
    );
    assert.equal(await firstPost.locator('.post-comment-toggle').getAttribute('aria-expanded'), 'true');
    assert.ok(await discussion.locator('.post-comment-form textarea').isVisible());
    await blog.getByText('Write a post', { exact: true }).click();
    const postTitle = blog.getByLabel('Title');
    assert.ok(await postTitle.isVisible());
    await postTitle.press('f');
    assert.equal(await postTitle.inputValue(), 'f');
    assert.equal(await blog.locator('[data-link-hints-active="true"]').count(), 0);
    assert.deepEqual(blogErrors, []);
    await blog.close();
    const downloadsContext = await browser.newContext({
      viewport: { width: 1100, height: 900 },
      permissions: ['clipboard-read', 'clipboard-write'],
    });
    const downloads = await downloadsContext.newPage();
    const downloadErrors = [];
    downloads.on('pageerror', error => downloadErrors.push(error.message));
    downloads.on('response', response => {
      if (response.url().startsWith('http://127.0.0.1') && response.status() >= 400) {
        downloadErrors.push(`${response.status()} ${response.url()}`);
      }
    });
    await downloads.goto('http://127.0.0.1:8000/documentation/downloads.html', {
      waitUntil: 'domcontentloaded',
      timeout: 20_000,
    });
    await downloads.waitForFunction(() =>
      document.querySelector('.downloads-release-list')?.getAttribute('aria-busy') === 'false',
      undefined,
      { timeout: 12_000 },
    );
    assert.notEqual(await downloads.locator('.downloads-release-count').innerText(), 'Checking releases');
    await downloads.getByRole('button', { name: 'Copy commands' }).click();
    await downloads.waitForFunction(() => {
      const status = document.querySelector('.downloads-copy-status')?.textContent;
      return status === 'Build commands copied.' ||
        status === 'Clipboard unavailable; select the commands to copy them.';
    });
    const copyStatus = await downloads.locator('.downloads-copy-status').innerText();
    if (copyStatus === 'Build commands copied.') {
      assert.equal(await downloads.evaluate(() => navigator.clipboard.readText()), './make deps\n./make all');
    }
    assert.deepEqual(downloadErrors, []);
    await downloadsContext.close();
    console.log(JSON.stringify({ wide, narrow }));
  } finally {
    await browser.close();
  }
})().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
