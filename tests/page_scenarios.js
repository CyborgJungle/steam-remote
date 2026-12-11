// Drives web/index.html in a mobile Chromium. Usage: node page_scenarios.js <url> <scenario>
// Prints a JSON result line (used by the "diff" scenario); events are checked by pytest.
const { chromium, devices } = require('playwright');

(async () => {
  const [url, scenario] = process.argv.slice(2);
  const browser = await chromium.launch();
  const ctx = await browser.newContext({ ...devices['Pixel 7'] });
  const page = await ctx.newPage();
  page.on('pageerror', (e) => { console.error('PAGEERROR', e.message); process.exitCode = 3; });
  await page.goto(url);
  await page.waitForSelector('#dot.on', { timeout: 5000 });
  const cdp = await ctx.newCDPSession(page);
  const touch = (type, pts) => cdp.send('Input.dispatchTouchEvent', {
    type, touchPoints: pts.map(([x, y], id) => ({ x, y, id })),
  });
  const frame = () => page.evaluate(() => new Promise((r) => requestAnimationFrame(() => r())));
  let result = null;

  if (scenario === 'drag') {
    await touch('touchStart', [[150, 300]]);
    for (let i = 1; i <= 10; i++) { await touch('touchMove', [[150 + i * 5, 300 - i * 2]]); await frame(); }
    await touch('touchEnd', []);
  } else if (scenario === 'tap') {
    await page.touchscreen.tap(150, 300);
  } else if (scenario === 'twofinger') {
    await touch('touchStart', [[150, 300], [200, 300]]);
    await touch('touchEnd', []);
  } else if (scenario === 'scroll') {
    await touch('touchStart', [[150, 300], [200, 300]]);
    for (let i = 1; i <= 10; i++) { await touch('touchMove', [[150, 300 - i * 10], [200, 300 - i * 10]]); await frame(); }
    await touch('touchEnd', []);
  } else if (scenario === 'esc') {
    await page.locator('[data-key="ESC"]').tap();
  } else if (scenario === 'type') {
    await page.locator('#kb').tap();
    await page.keyboard.type('Hi');
    await page.keyboard.press('Backspace');
    await page.keyboard.press('Enter');
  } else if (scenario === 'diff') {
    result = await page.evaluate(() => [diffText('helo', 'hello'), diffText('abc', 'abd'), diffText(' ', '')]);
  }
  await page.waitForTimeout(300);
  console.log(JSON.stringify(result));
  await browser.close();
})().catch((e) => { console.error(e); process.exit(2); });
