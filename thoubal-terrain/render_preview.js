// Renders the high-resolution PNG previews with headless Chromium (Playwright).
//   node thoubal-terrain/render_preview.js
const { chromium } = require('playwright');
const path = require('path');
const url = 'file://' + path.join(__dirname, 'index.html') + '?preview';
const shots = [
  { file: 'preview.png', run: '' },
  { file: 'preview-zones.png', run: `const t = window.thoubalTerrain, c = {'north-bank':'#8aa37a', wangmataba:'#b59a6a', bazar:'#c07a5a', 'mi-road':'#7f93a8', river:'#6f93ad'};
      for (const z of t.zones) t.setZoneColor(z.id, c[z.id], 0.55); t.highlightZone('bazar');` },
];
(async () => {
  const browser = await chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'] });
  for (const s of shots) {
    const page = await browser.newPage({ viewport: { width: 1600, height: 1000 }, deviceScaleFactor: 2 });
    page.on('pageerror', (e) => console.error(e.message));
    await page.goto(url, { waitUntil: 'domcontentloaded', timeout: 120000 });
    await page.waitForFunction(() => document.body.classList.contains('ready'), null, { timeout: 180000 });
    if (s.run) await page.evaluate(s.run);
    await page.waitForTimeout(3000);
    await page.screenshot({ path: path.join(__dirname, s.file) });
    console.log('wrote', s.file);
    await page.close();
  }
  await browser.close();
})();
