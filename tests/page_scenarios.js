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
    await page.locator('#toggle').tap();
    await page.locator('#kbd [data-key="ESC"]').tap();
  } else if (scenario === 'type') {
    await page.locator('#type').tap();
    await page.keyboard.type('Hi');
    await page.keyboard.press('Backspace');
    await page.keyboard.press('Enter');
  } else if (scenario === 'tools') {
    result = {
      ids: await page.$$eval('#tools button', (bs) => bs.map((b) => b.id)),
      kbdHidden: await page.locator('#kbd').isHidden(),
    };
  } else if (scenario === 'quick') {
    for (const id of ['copy', 'paste', 'prtsc']) await page.locator('#' + id).tap();
  } else if (scenario === 'fkeys') {
    await page.locator('#toggle').tap();
    const firstRow = await page.$$eval('#kbd .row:first-child button', (bs) => bs.map((b) => b.dataset.key));
    const toolsAboveKbd = await page.evaluate(() =>
      document.getElementById('tools').getBoundingClientRect().bottom <= document.getElementById('kbd').getBoundingClientRect().top + 1);
    await page.locator('#kbd [data-key="F5"]').tap();
    await page.locator('#kbd [data-key="F12"]').tap();
    await page.locator('#toggle').tap();
    result = { firstRow, toolsAboveKbd, hiddenAfter: await page.locator('#kbd').isHidden() };
  } else if (scenario === 'sticky') {
    await page.locator('#toggle').tap();
    const k = (name) => page.locator(`#kbd [data-key="${name}"]`).first().tap();
    await k('SHIFT'); await k('A'); await k('A'); await k('CTRL'); await k('Z');
  } else if (scenario === 'tapopen') {
    await page.locator('#toggle').tap();
    const r = await page.locator('#pad').boundingBox();
    await page.touchscreen.tap(r.x + r.width / 2, r.y + r.height / 2);
  } else if (scenario === 'wheel') {
    const r = await page.locator('#wheel').boundingBox();
    const x = r.x + r.width / 2, y = r.y + 10;
    await touch('touchStart', [[x, y]]);
    for (let i = 1; i <= 10; i++) { await touch('touchMove', [[x, y + i * 10]]); await frame(); }
    await touch('touchEnd', []);
  } else if (scenario === 'cornerdrag' || scenario === 'cornerright') {
    const r = await page.locator('#pad').boundingBox();
    const corner = scenario === 'cornerdrag' ? [r.x + 15, r.y + r.height - 15] : [r.x + r.width - 15, r.y + r.height - 15];
    const mid = [r.x + r.width / 2, r.y + r.height / 2];
    await touch('touchStart', [corner]);
    const glow = await page.evaluate(() => document.querySelectorAll('.corner.on').length);
    await touch('touchStart', [corner, mid]);
    for (let i = 1; i <= 10; i++) { await touch('touchMove', [corner, [mid[0] + i * 5, mid[1]]]); await frame(); }
    await touch('touchEnd', [corner]);
    await touch('touchEnd', []);
    result = { glow };
  } else if (scenario === 'theme') {
    const bg = () => page.evaluate(() => getComputedStyle(document.body).backgroundColor);
    await page.emulateMedia({ colorScheme: 'light' });
    const light = await bg();
    await page.emulateMedia({ colorScheme: 'dark' });
    result = { light, dark: await bg() };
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
