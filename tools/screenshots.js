const { chromium, devices } = require('playwright');
// Regenerates the README screenshots in docs/. Run from the repo root:
//   node tools/screenshots.js
// Needs Node.js with Playwright and Chromium. The connection is faked so the dot shows green.
const path = require('path');
const root = path.join(__dirname, '..');
const page_ = path.join(root, 'web', 'index.html');
const out = path.join(root, 'docs');
const SHOTS = [
  ['screenshot.png',           'iPhone 13',           'dark',  ['toggle']],
  ['screenshot-light.png',     'iPhone 13',           'light', []],
  ['screenshot-full.png',      'iPhone 13',           'dark',  ['toggle', 'full']],
  ['screenshot-landscape.png', 'iPhone 13 landscape', 'dark',  ['toggle', 'full']],
];
(async () => {
  const b = await chromium.launch();
  for (const [file, dev, scheme, taps] of SHOTS) {
    const ctx = await b.newContext({ ...devices[dev], colorScheme: scheme, deviceScaleFactor: 2 });
    await ctx.addInitScript(() => {
      window.WebSocket = class { constructor() { setTimeout(() => this.onopen && this.onopen(), 10); } send() {} close() {} };
    });
    const p = await ctx.newPage();
    await p.goto('file://' + page_ + '?k=x');
    for (const id of taps) { await p.locator('#' + id).tap(); await p.waitForTimeout(150); }
    if (file === 'screenshot.png') {  // show the typing preview
      for (const k of ['H', 'I', 'SPACE', 'T', 'H', 'E', 'R', 'E']) await p.locator(`#kbd [data-key="${k}"]`).tap();
    }
    await p.waitForTimeout(400);
    await p.screenshot({ path: out + '/' + file });
    await ctx.close();
  }
  await b.close();
})();
