const assert = require('node:assert/strict');
const { chromium } = require('playwright');

(async () => {
  const browser = await chromium.launch({
    executablePath: chromium.executablePath(),
    headless: true,
    args: ['--no-sandbox', '--disable-dev-shm-usage'],
  });
  const context = await browser.newContext({
    viewport: { width: 1203, height: 900 },
    permissions: ['clipboard-read', 'clipboard-write'],
  });
  try {
    const page = await context.newPage();
    const errors = [];
    page.on('pageerror', error => errors.push(error.message));
    page.on('console', message => {
      if (message.type() === 'error') errors.push(message.text());
    });
    page.on('response', response => {
      if (response.url().startsWith('http://127.0.0.1') && response.status() >= 400) {
        errors.push(`${response.status()} ${response.url()}`);
      }
    });

    await page.goto('http://127.0.0.1:8000/documentation/api.html', {
      waitUntil: 'domcontentloaded',
      timeout: 20_000,
    });
    const catalog = await page.evaluate(async () => (await fetch('/__api')).json());
    const totalRecords = catalog.endpoints.length + catalog.examples.length;
    await page.waitForFunction(count =>
      document.querySelectorAll('.api-request-card').length === count,
    totalRecords, { timeout: 10_000 });
    await page.locator('.monad-shell-more > summary').click();
    const apiDestination = page.locator('.monad-shell-more [data-destination="api"]');
    assert.equal(await apiDestination.getAttribute('href'), 'api.html');
    assert.equal(await apiDestination.getAttribute('aria-current'), 'page');
    await page.locator('.monad-shell-more > summary').click();

    await page.getByRole('button', { name: 'GET · Read' }).click();
    const getCount = catalog.endpoints.filter(endpoint => endpoint.method === 'GET').length;
    await page.waitForFunction(count =>
      document.querySelectorAll('.api-request-card').length === count,
    getCount);
    await page.getByRole('button', { name: 'POST · Write / action' }).click();
    const postCount = catalog.endpoints.filter(endpoint => endpoint.method === 'POST').length;
    await page.waitForFunction(count =>
      document.querySelectorAll('.api-request-card').length === count,
    postCount);

    await page.getByRole('button', { name: 'All requests' }).click();
    await page.locator('#api-request-search').fill('crdu');
    await page.waitForFunction(count =>
      document.querySelectorAll('.api-request-card').length === count,
    catalog.endpoints.length);
    await page.locator('#api-request-search').fill('culr');
    await page.waitForFunction(count =>
      document.querySelectorAll('.api-request-card').length === count,
    totalRecords);
    await page.locator('#api-request-search').fill('svae');
    await page.waitForFunction(() => document.querySelectorAll('.api-request-card').length === 1);
    assert.equal(await page.locator('.api-request-heading h2 code').innerText(), '/__api/save');
    await page.getByText('cURL template', { exact: true }).click();
    const saveTemplate = await page.locator('.api-request-curl pre').innerText();
    assert.match(saveTemplate, /Origin: \$BASE/);
    assert.match(saveTemplate, /"sha256":"\{sha256\}"/);
    await page.getByRole('button', { name: 'Copy cURL' }).click();
    await page.getByRole('status').filter({ hasText: 'Copied POST /__api/save.' }).waitFor();
    assert.equal(await page.evaluate(() => navigator.clipboard.readText()), saveTemplate);

    await page.locator('#api-request-search').fill('community');
    await page.getByRole('button', { name: 'POST · Write / action' }).click();
    await page.waitForFunction(() => document.querySelectorAll('.api-request-card').length === 1);
    const communityCard = page.locator('.api-request-card');
    assert.equal(await communityCard.locator('.api-method').innerText(), 'POST');
    assert.match(await communityCard.innerText(), /vote \| author \| body/);
    await communityCard.getByText('cURL template', { exact: true }).click();
    assert.match(await communityCard.locator('.api-request-curl pre').innerText(), /Origin: \$BASE/);

    await page.locator('#api-request-search').fill('unicode');
    await page.getByRole('button', { name: 'cURL examples' }).click();
    await page.waitForFunction(() => document.querySelectorAll('.api-request-card').length === 1);
    const unicodeExample = page.locator('.api-request-card--example');
    await unicodeExample.getByText('cURL command', { exact: true }).click();
    assert.match(await unicodeExample.locator('.api-request-curl pre').innerText(), /U\+03BB/);
    assert.deepEqual(errors, []);
    console.log(JSON.stringify({
      endpoints: catalog.endpoints.length,
      examples: catalog.examples.length,
      typoMatch: '/__api/save',
      getCount,
      postCount,
    }));
  } finally {
    await context.close();
    await browser.close();
  }
})().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
