// Renders web/icon.svg (as a full-bleed square) to the PNG icons phones need.
// Usage: node tools/make_icons.js
const { chromium } = require('playwright');
const fs = require('fs');
const path = require('path');
const web = path.join(__dirname, '..', 'web');
// Square, no rounded corners: iOS and Android launchers apply their own mask.
const svg = fs.readFileSync(path.join(web, 'icon.svg'), 'utf8').replace(/ rx="112"/, '');
(async () => {
  const b = await chromium.launch();
  const p = await b.newPage();
  for (const [name, size] of [['icon-192.png', 192], ['icon-512.png', 512], ['apple-touch-icon.png', 180]]) {
    await p.setViewportSize({ width: size, height: size });
    await p.setContent(`<style>*{margin:0}svg{display:block;width:${size}px;height:${size}px}</style>${svg}`);
    await p.screenshot({ path: path.join(web, name) });
  }
  await b.close();
})();
