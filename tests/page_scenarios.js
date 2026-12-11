// Drives web/index.html in a mobile Chromium. Usage: node page_scenarios.js <url> <scenario>
// Prints a JSON result line (used by the "diff" scenario); events are checked by pytest.
const { chromium, devices } = require('playwright');

(async () => {
  const [url, scenario] = process.argv.slice(2);
  const browser = await chromium.launch();
  const ctx = await browser.newContext({ ...devices['Pixel 7'] });
  const page = await ctx.newPage();
  page.on('pageerror', (e) => { console.error('PAGEERROR', e.message); process.exitCode = 3; });
  let loads = 0;
  page.on('load', () => { loads++; });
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
  } else if (scenario === 'install') {
    const errs = await cdp.send('Page.getInstallabilityErrors');
    const man = await cdp.send('Page.getAppManifest');
    const touchIcon = await page.evaluate(() => document.querySelector('link[rel="apple-touch-icon"]').href);
    const iconOk = await page.evaluate(async (u) => {
      const r = await fetch(u); const b = await r.blob();
      const img = await createImageBitmap(b);
      return { type: b.type, w: img.width, h: img.height };
    }, touchIcon);
    result = {
      errors: errs.installabilityErrors.map((e) => e.errorId),
      manifestErrors: man.errors.map((e) => e.message),
      touchIcon: iconOk,
      standalone: JSON.parse(man.data).display,
      name: JSON.parse(man.data).name,
      shortName: JSON.parse(man.data).short_name,
      title: await page.title(),
      appleTitle: await page.evaluate(() => document.querySelector('meta[name="apple-mobile-web-app-title"]').content),
    };
  } else if (scenario === 'bar') {
    result = await page.$$eval('#bar button', (bs) => bs.map((b) => b.dataset.key || b.id));
  } else if (scenario === 'fkeys') {
    const hiddenBefore = await page.locator('[data-key="F5"]').isHidden();
    await page.locator('#fn').tap();
    await page.locator('[data-key="F5"]').tap();
    await page.locator('[data-key="F12"]').tap();
    const count = await page.locator('#fkeys button').count();
    await page.locator('#fn').tap();
    const hiddenAfter = await page.locator('[data-key="F5"]').isHidden();
    result = { hiddenBefore, hiddenAfter, count };
  } else if (scenario === 'barkeys') {
    for (const k of ['ENTER', 'BACKSPACE', 'LEFT', 'RIGHT', 'SUPER']) await page.locator(`#bar [data-key="${k}"]`).tap();
  } else if (scenario === 'stale' || scenario === 'fresh') {
    if (scenario === 'stale') {
      // Tell pytest we're loaded; it "updates" the Steam Machine, then we drop the connection.
      console.log('READY');
      await new Promise((r) => process.stdin.once('data', r));
      await page.evaluate(() => ws.close());
    }
    await page.waitForTimeout(2000);
    await page.waitForSelector('#dot.on');
    result = { loads, version: await page.evaluate(() => VERSION) };
  } else if (scenario === 'diff') {
    result = await page.evaluate(() => [diffText('helo', 'hello'), diffText('abc', 'abd'), diffText(' ', '')]);
  }
  await page.waitForTimeout(300);
  console.log(JSON.stringify(result));
  await browser.close();
})().catch((e) => { console.error(e); process.exit(2); });
