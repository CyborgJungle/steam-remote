// Drives web/index.html in a mobile Chromium. Usage: node page_scenarios.js <url> <scenario>
// Prints a JSON result line (some scenarios report data); input events are checked by pytest.
const { chromium, devices } = require('playwright');

(async () => {
  const [url, scenario, deviceName = 'Pixel 7'] = process.argv.slice(2);
  const browser = await chromium.launch();
  // ':@nl' = a Dutch phone, ':@de' = a German one (no word list for it).
  const locale = scenario.includes(':@nl') ? 'nl-NL' : scenario.includes(':@de') ? 'de-DE' : 'en-US';
  // ':@ams' = an English phone in the Netherlands.
  const timezoneId = scenario.includes(':@ams') ? 'Europe/Amsterdam' : undefined;
  const ctx = await browser.newContext({ ...devices[deviceName], locale, ...(timezoneId ? { timezoneId } : {}) });
  // ':@off' = autocorrect was switched off with an older version of the app
  if (scenario.includes(':@off')) await ctx.addInitScript(() => localStorage.setItem('ac', '0'));
  const page = await ctx.newPage();
  page.setDefaultTimeout(5000);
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
  } else if (scenario === 'slowmove' || scenario === 'fastmove') {
    // Same 80 px finger path, slowly or as a quick swipe.
    const steps = scenario === 'slowmove' ? 40 : 2;
    await touch('touchStart', [[100, 300]]);
    for (let i = 1; i <= steps; i++) {
      await touch('touchMove', [[100 + i * 80 / steps, 300]]);
      if (scenario === 'slowmove') await page.waitForTimeout(25); else await frame();
    }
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
    await page.locator('#esc').tap();
  } else if (scenario === 'tools') {
    const visible = () => page.$$eval('#tools button', (bs) => bs.filter((b) => b.offsetParent).map((b) => b.id));
    const closed = await visible();
    const kbdHidden = await page.locator('#kbd').isHidden();
    const widths = await page.$$eval('#copy, #paste, #esc, #enter', (bs) => bs.map((b) => b.getBoundingClientRect().width));
    await page.locator('#toggle').tap();
    const open = await visible();
    const fullBox = await page.locator('#full').boundingBox();
    const toggleBox = await page.locator('#toggle').boundingBox();
    result = { closed, open, kbdHidden, maxQuickWidth: Math.max(...widths),
               fullNextToToggle: Math.abs(fullBox.x - (toggleBox.x + toggleBox.width)) < 12 };
  } else if (scenario === 'quick') {
    for (const id of ['copy', 'paste', 'esc', 'enter']) await page.locator('#' + id).tap();
  } else if (scenario === 'termquick') {
    // Hold Copy, then Paste: the terminal versions. A held finger that slides off does nothing.
    const center = async (id) => { const b = await page.locator('#' + id).boundingBox(); return [b.x + b.width / 2, b.y + b.height / 2]; };
    for (const id of ['copy', 'paste']) {
      await touch('touchStart', [await center(id)]);
      await page.waitForTimeout(700);
      await touch('touchEnd', []);
    }
    const [px, py] = await center('paste');
    await touch('touchStart', [[px, py]]);
    await touch('touchMove', [[px, py - 200]]);
    await page.waitForTimeout(150);
    await touch('touchEnd', []);
    await page.waitForTimeout(100);
  } else if (scenario === 'layouts') {
    // Row sizes and narrowest key, in simple and in full mode.
    const measure = () => page.$$eval('#kbd .row', (rows) => rows.map((r) => {
      const keys = [...r.querySelectorAll('button')];
      return { n: keys.length, min: Math.min(...keys.map((b) => b.getBoundingClientRect().width)),
               labels: keys.map((b) => b.dataset.label) };
    }));
    const circle = () => page.$eval('#full', (b) => ({
      pressed: b.getAttribute('aria-pressed'), fill: getComputedStyle(b.querySelector('circle')).fill }));
    await page.locator('#toggle').tap();
    const simple = await measure();
    const circleSimple = await circle();
    await page.locator('#full').tap();
    const full = await measure();
    const circleFull = await circle();
    const toolsAboveKbd = await page.evaluate(() =>
      document.getElementById('tools').getBoundingClientRect().bottom <= document.getElementById('kbd').getBoundingClientRect().top + 1);
    await page.locator('#kbd [data-key="F5"]').tap();
    await page.locator('#kbd [data-key="F12"]').tap();
    await page.locator('#full').tap();
    const backToSimple = await page.locator('#kbd [data-key="F5"]').count();
    await page.locator('#toggle').tap();
    result = { simple, full, toolsAboveKbd, backToSimple, circleSimple, circleFull,
               hiddenAfter: await page.locator('#kbd').isHidden() };
  } else if (scenario === 'symbols') {
    await page.locator('#toggle').tap();
    const lab = (l) => page.locator(`#kbd [data-label="${l.replace(/["\\]/g, '\\$&')}"]`).first().tap();
    await page.locator('#kbd [data-page="n123"]').tap();
    await lab('!'); await lab('7');
    await page.locator('#kbd [data-page="sym"]').tap();
    await lab('{'); await lab('\\');
    await page.locator('#kbd [data-page="abc"]').first().tap();
    await lab('a');
  } else if (scenario === 'sticky') {
    await page.locator('#toggle').tap();
    const k = (name) => page.locator(`#kbd [data-key="${name}"]`).first().tap();
    await k('SHIFT'); await k('A'); await k('A'); await k('CTRL'); await k('Z');
  } else if (scenario === 'capslock') {
    await page.locator('#toggle').tap();
    const k = (name) => page.locator(`#kbd [data-key="${name}"]`).first().tap();
    await k('SHIFT'); await k('SHIFT'); await k('A'); await k('B'); await k('SHIFT'); await k('C');
  } else if (scenario === 'fullkeys') {
    await page.locator('#toggle').tap();
    await page.locator('#full').tap();
    for (const key of ['TAB', 'ALT', 'SUPER', 'DELETE', 'LEFT', 'UP', 'DOWN', 'RIGHT']) {
      await page.locator(`#kbd [data-key="${key}"]`).first().tap();
    }
  } else if (scenario === 'fit') {
    // Does everything fit this screen, in every keyboard state?
    const check = () => page.evaluate(() => {
      const r = (el) => el.getBoundingClientRect();
      const vw = innerWidth, vh = innerHeight;
      const visible = (b) => b.offsetParent !== null;
      const dockBtns = [...document.querySelectorAll('#dock button')].filter(visible);
      const offscreen = dockBtns.filter((b) => { const q = r(b); return q.left < -0.5 || q.top < -0.5 || q.right > vw + 0.5 || q.bottom > vh + 0.5; }).length;
      const tools = [...document.querySelectorAll('#tools button')].filter(visible).map(r);
      const bar = r(document.getElementById('tools'));
      const gaps = tools.slice(1).map((q, i) => q.left - tools[i].right);
      const keys = [...document.querySelectorAll('#kbd button')].filter(visible).map(r);
      const pad = r(document.getElementById('pad')), wheel = r(document.getElementById('wheel'));
      return {
        overflowX: document.documentElement.scrollWidth > vw, overflowY: document.documentElement.scrollHeight > vh + 1,
        offscreen, padH: Math.round(pad.height),
        maxGap: Math.max(0, ...gaps), edgeL: tools[0].left - bar.left, edgeR: bar.right - tools[tools.length - 1].right,
        clipped: [...document.querySelectorAll('#tools button')].filter(visible)
          .filter((b) => b.scrollWidth > b.clientWidth + 1).map((b) => b.id),
        minToolW: Math.min(...tools.map((q) => q.width)),
        minKeyW: keys.length ? Math.min(...keys.map((q) => q.width)) : null,
        minKeyH: keys.length ? Math.min(...keys.map((q) => q.height)) : null,
        wheelInside: wheel.top >= pad.top && wheel.right <= pad.right && wheel.bottom <= pad.bottom,
      };
    });
    const closed = await check();
    await page.locator('#toggle').tap(); await page.waitForTimeout(250);
    const simple = await check();
    await page.locator('#full').tap(); await page.waitForTimeout(250);
    const full = await check();
    result = { closed, simple, full };
  } else if (scenario === 'markers') {
    result = await page.evaluate(() => {
      const pseudo = (id, which) => getComputedStyle(document.getElementById(id), which);
      const anyGlow = ['zl', 'zr', 'wheel'].some((id) => ['::before', '::after', null].some((w) =>
        (w ? pseudo(id, w) : getComputedStyle(document.getElementById(id))).backgroundImage.includes('radial')));
      const wheel = document.getElementById('wheel');
      return {
        left: document.getElementById('zl').textContent.trim(),
        right: document.getElementById('zr').textContent.trim(),
        arrows: wheel.querySelectorAll('.arrow').length,
        line: wheel.querySelectorAll('.line').length,
        anyGlow,
      };
    });
  } else if (scenario === 'wheelpos') {
    const p = await page.locator('#pad').boundingBox();
    const w = await page.locator('#wheel').boundingBox();
    const ridges = await page.evaluate(() => getComputedStyle(document.getElementById('wheel'), '::before').backgroundImage);
    result = { fromRight: p.x + p.width - (w.x + w.width), fromTop: w.y - p.y, width: w.width, ridges };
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
  } else if (scenario === 'offline') {
    // Connected first: no notice.
    const notice = () => page.evaluate(() => {
      const s = document.getElementById('status');
      return !!s && !s.hidden && getComputedStyle(s).display !== 'none';
    });
    await page.waitForTimeout(1800);
    const whileConnected = await notice();
    // Steam Machine off / asleep: reopen the app with no way to reach it.
    await ctx.setOffline(true);
    let opened = true;
    try { await page.goto(url, { timeout: 5000 }); } catch (e) { opened = false; }
    let shownWhenOff = false;
    if (opened) {
      await page.waitForSelector('#status:not([hidden])', { timeout: 5000 }).catch(() => {});
      shownWhenOff = await notice();
    }
    const text = opened ? await page.evaluate(() => document.getElementById('status')?.innerText || '') : '';
    // Steam Machine back: connects again by itself and the notice goes away.
    await ctx.setOffline(false);
    let recovered = false;
    if (opened) {
      recovered = await page.waitForSelector('#dot.on', { timeout: 8000 }).then(() => true, () => false);
      await page.waitForTimeout(200);
    }
    result = { whileConnected, opened, shownWhenOff, mentionsSteamMachine: /steam machine/i.test(text),
               recovered, shownAfterRecovery: opened ? await notice() : null };
  } else if (scenario.startsWith('type:')) {
    // type[:@nl]:KEY,KEY,...  Keys by data-key; PAGE=x, AUTO (autocorrect switch), FULL, WAIT,
    // PAD (tap the touchpad), SNAP (record the toolbar). A+B = fast thumbs: B is pressed while
    // the finger is still on A, then both lift. A@x/y = tap A off centre (x, y: share of the key's
    // width / height, from the middle; -0.4/0.4 = towards the bottom left corner).
    const keys = scenario.split(':').pop().split(',');
    await page.locator('#toggle').tap(); await page.waitForTimeout(150);
    await page.waitForFunction(() => !ac.on || ac.words, null, { timeout: 5000 });
    const snaps = [];
    const snap = () => page.evaluate(() => ({
      quick: ['copy', 'paste', 'esc', 'enter'].every((id) => document.getElementById(id).offsetParent !== null),
    }));
    const centre = async (k) => { const b = await page.locator(`#kbd [data-key="${k}"]`).boundingBox(); return { x: b.x + b.width / 2, y: b.y + b.height / 2 }; };
    const touch = (type, pts) => cdp.send('Input.dispatchTouchEvent', { type, touchPoints: pts });
    for (const k of keys) {
      if (k === 'SNAP') { snaps.push(await snap()); continue; }
      if (k === 'PAD') { await page.touchscreen.tap(60, 120); await page.waitForTimeout(400); continue; }
      if (k.includes('@')) {
        const [key, off] = k.split('@'), [ox, oy] = off.split('/').map(Number);
        const b = await page.locator(`#kbd [data-key="${key}"]`).boundingBox();
        await page.touchscreen.tap(b.x + b.width * (0.5 + ox), b.y + b.height * (0.5 + oy));
        await page.waitForTimeout(30);
        continue;
      }
      if (k.includes('+')) {
        const [a, b] = await Promise.all(k.split('+').map(centre));
        await touch('touchStart', [{ ...a, id: 0 }]); await page.waitForTimeout(40);
        await touch('touchStart', [{ ...a, id: 0 }, { ...b, id: 1 }]); await page.waitForTimeout(40);
        await touch('touchEnd', [{ ...a, id: 0 }]); await page.waitForTimeout(20);
        await touch('touchEnd', [{ ...b, id: 1 }]); await page.waitForTimeout(30);
        continue;
      }
      if (k === 'FULL') await page.locator('#full').tap();
      else if (k === 'AUTO') await page.locator('#kbd [data-toggle="ac"]').tap();
      else if (k === 'WAIT') await page.waitForTimeout(300);
      else if (k.startsWith('PAGE=')) await page.locator(`#kbd [data-page="${k.slice(5)}"]`).tap();
      else await page.locator(`#kbd [data-key="${k}"]`).tap();
      await page.waitForTimeout(30);
    }
    result = await page.evaluate(() => ({
      typed: [...document.querySelectorAll('#typed > span')].map((e) => e.textContent).join(''),
      fixed: document.querySelectorAll('#typed .fixed').length,
    }));
    result.snaps = snaps;
  } else if (scenario === 'acmulti') {
    // Game-like: w and d held together, then space. Nothing may be "corrected".
    await page.locator('#toggle').tap(); await page.waitForTimeout(150);
    await page.waitForFunction(() => ac.words, null, { timeout: 5000 });
    const c = async (sel) => { const b = await page.locator(sel).boundingBox(); return [b.x + b.width / 2, b.y + b.height / 2]; };
    const pt = ([x, y], id) => ({ x, y, id });
    const send = (type, pts) => cdp.send('Input.dispatchTouchEvent', { type, touchPoints: pts });
    const w = await c('#kbd [data-key="W"]'), a = await c('#kbd [data-key="A"]');
    await send('touchStart', [pt(w, 0)]); await page.waitForTimeout(400);   // walking forward...
    await send('touchStart', [pt(w, 0), pt(a, 1)]); await page.waitForTimeout(200);
    await send('touchEnd', [pt(a, 1)]); await send('touchEnd', [pt(w, 0)]);
    for (const k of ['S', 'D', 'SPACE']) await page.locator(`#kbd [data-key="${k}"]`).tap();
    await page.waitForTimeout(150);
  } else if (scenario === 'multikey') {
    // Hold w, press d too, let go of d, then of w: both held at once.
    await page.locator('#toggle').tap(); await page.waitForTimeout(150);
    const c = async (sel) => { const b = await page.locator(sel).boundingBox(); return [b.x + b.width / 2, b.y + b.height / 2]; };
    const w = await c('#kbd [data-key="W"]'), d = await c('#kbd [data-key="D"]');
    // Fixed finger ids: w = finger 0, d = finger 1. touchEnd lists the fingers that lift.
    const pt = ([x, y], id) => ({ x, y, id });
    const send = (type, pts) => cdp.send('Input.dispatchTouchEvent', { type, touchPoints: pts });
    await send('touchStart', [pt(w, 0)]); await page.waitForTimeout(150);
    await send('touchStart', [pt(w, 0), pt(d, 1)]); await page.waitForTimeout(150);
    await send('touchEnd', [pt(d, 1)]); await page.waitForTimeout(150);
    await send('touchEnd', [pt(w, 0)]); await page.waitForTimeout(150);
  } else if (scenario === 'fkeys') {
    await page.locator('#toggle').tap(); await page.waitForTimeout(150);
    await page.locator('#full').tap(); await page.waitForTimeout(150);
    for (let i = 1; i <= 12; i++) await page.locator(`#kbd [data-key="F${i}"]`).tap();
  } else if (scenario === 'typed') {
    const shown = () => page.$$eval('#typed > *', (els) => els.map((e) =>
      e.classList.contains('pill') ? '[' + e.textContent + ']' : e.textContent).join(''));
    const tapKey = (k) => page.locator(`#kbd [data-key="${k}"]`).tap();
    await page.locator('#toggle').tap(); await page.waitForTimeout(150);
    for (const k of ['H', 'I', 'SPACE', 'SHIFT', 'A']) await tapKey(k);
    const words = await shown();
    await tapKey('BACKSPACE');
    const afterBackspace = await shown();
    await tapKey('CTRL'); await tapKey('C');
    await page.locator('#full').tap(); await page.waitForTimeout(150);
    await tapKey('F5'); await tapKey('ENTER');
    const special = await shown();
    const fullyVisible = await page.$eval('#typed > *', (e) => Number(getComputedStyle(e).opacity) > 0.9);
    // Still there a few seconds later (slow fade), gone after the full fade time.
    await page.waitForTimeout(3000);
    const after3s = await shown();
    const fadeMs = await page.$eval('#typed > *', (e) => parseFloat(getComputedStyle(e).animationDuration) * 1000);
    await page.waitForTimeout(fadeMs - 3000 + 700);
    result = { words, after3s, fadeMs, afterBackspace, special, fullyVisible, afterPause: await shown() };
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
  }
  await page.waitForTimeout(300);
  console.log(JSON.stringify(result));
  await browser.close();
})().catch((e) => { console.error(e); process.exit(2); });
