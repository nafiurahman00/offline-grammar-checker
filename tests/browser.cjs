// Optional end-to-end smoke test. Run against a disposable editor project that
// contains main.tex and other.tex. Requires Playwright and a Chromium install.
const assert = require('node:assert/strict');
const { chromium } = require('playwright');

(async () => {
  const browser = await chromium.launch({ headless: true,
    ...(process.env.CHROMIUM_PATH ? { executablePath: process.env.CHROMIUM_PATH } : {}) });
  try {
    const page = await browser.newPage({ viewport: { width: 1440, height: 1000 } });
    const errors = [], grammarResponses = [], external = [];
    // Poll through DevTools evaluation; older Playwright waitForFunction builds
    // predicates with eval(), which the editor correctly forbids through CSP.
    const wait = async (predicate, arg) => {
      for (let attempt = 0; attempt < 100; attempt++) {
        if (await page.evaluate(predicate, arg)) return;
        await new Promise(resolve => setTimeout(resolve, 100));
      }
      throw new Error(`Timed out: ${predicate}`);
    };
    const url = process.env.GRAMMAR_TEST_URL || 'http://127.0.0.1:8979';
    page.on('pageerror', error => errors.push(error.message));
    page.on('response', response => { if (response.url().endsWith('/api/grammar/check')) grammarResponses.push(response.status()); });
    page.on('request', request => { if (!request.url().startsWith(url) && /^https?:/.test(request.url())) external.push(request.url()); });
    await page.goto(url);
    await wait(async () => (await import('/static/util.js')).state.current === 'main.tex');
    await page.locator('.grammar-toggle').click();
    await wait(() => document.querySelector('.grammar-status').textContent.includes('suggestion'));

    const source = '😀 They is ready.\n\\textbf{A example} works.\n% They is hidden.\n$x$ and \\cite{they is} are untouched.';
    const setSource = text => page.evaluate(async value => {
      const { cm } = await import('/static/editor.js'); cm.setValue(value);
    }, text);
    const getSource = () => page.evaluate(async () => (await import('/static/editor.js')).cm.getValue());
    const check = async count => {
      await page.getByRole('button', { name: 'Check now', exact: true }).click();
      await wait(n => document.querySelectorAll('.grammar-issue').length === n &&
        !document.querySelector('.grammar-status').textContent.includes('Checking'), count);
    };
    await setSource(source);
    await check(2);
    assert.equal(await page.locator('.grammar-mark').count(), 2);
    await page.getByRole('button', { name: 'are', exact: true }).click();
    await wait(() => document.querySelectorAll('.grammar-issue').length === 1);
    assert.equal(await getSource(), source.replace('They is', 'They are'));
    await page.evaluate(async () => (await import('/static/editor.js')).cm.undo());
    assert.equal(await getSource(), source);
    assert.equal(await page.locator('.grammar-mark').count(), 0);
    await check(2);
    await page.getByRole('button', { name: 'An', exact: true }).click();
    await wait(() => document.querySelectorAll('.grammar-issue').length === 1);
    assert.equal(await getSource(), source.replace('A example', 'An example'));

    await setSource(source);
    await check(2);
    await page.getByRole('button', { name: 'Dismiss', exact: true }).first().click();
    assert.equal(await page.locator('.grammar-issue').count(), 1);
    await page.getByRole('button', { name: 'Ignore rule', exact: true }).click();
    await wait(() => document.querySelector('.grammar-status').textContent.startsWith('No issues'));
    await page.getByRole('button', { name: 'Reset ignored rules', exact: true }).click();
    await wait(() => document.querySelectorAll('.grammar-issue').length === 2);

    await page.getByRole('checkbox', { name: 'Check as I write' }).check();
    await setSource('They is ready.');
    await wait(() => document.querySelectorAll('.grammar-issue').length === 1);
    await setSource('They are ready.');
    assert.equal(await page.locator('.grammar-mark').count(), 0);
    await wait(() => document.querySelector('.grammar-status').textContent.startsWith('No issues'));

    // Hold a check until the user switches tabs; its old result must never render.
    let release;
    const held = new Promise(resolve => { release = resolve; });
    let notify;
    const requested = new Promise(resolve => { notify = resolve; });
    await page.route('**/api/grammar/check', async route => {
      const response = await route.fetch();
      notify();
      await held;
      await route.fulfill({ response }).catch(() => {});
    });
    await setSource('They is ready.');
    await requested;
    await page.evaluate(async () => (await import('/static/util.js')).app.openFile('other.tex'));
    release();
    await page.unroute('**/api/grammar/check');
    await wait(() => document.querySelector('.grammar-status').textContent.startsWith('No issues'));
    assert.equal(await page.locator('.grammar-mark').count(), 0);
    assert.deepEqual(errors, []);
    assert.deepEqual(external, []);
    assert.ok(grammarResponses.length >= 8);
    assert.ok(grammarResponses.every(code => code === 200));
    if (process.env.GRAMMAR_SCREENSHOT) await page.screenshot({ path: process.env.GRAMMAR_SCREENSHOT });
    console.log(`Browser passed: Unicode highlights, fixes, undo, dismissal, ignores, automatic checks, stale tab responses; ${grammarResponses.length} local API responses, no external requests or script errors.`);
  } finally {
    await browser.close();
  }
})().catch(error => { console.error(error); process.exitCode = 1; });
