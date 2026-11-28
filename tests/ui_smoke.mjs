/* Playwright smoke test for web/index.html at 1280px and 390px viewports. */
import { chromium } from 'playwright';
import AxeBuilder from '@axe-core/playwright';
import http from 'node:http';
import fs from 'node:fs';
import path from 'node:path';

const WEB_DIR = path.resolve('web');
const MIME = {
  '.html': 'text/html; charset=utf-8',
  '.js': 'text/javascript; charset=utf-8',
  '.css': 'text/css; charset=utf-8',
  '.json': 'application/json; charset=utf-8',
  '.geojson': 'application/json; charset=utf-8',
  '.png': 'image/png',
  '.svg': 'image/svg+xml',
};

const server = http.createServer((req, res) => {
  const urlPath = decodeURIComponent((req.url || '/').split('?')[0]);
  let filePath = path.join(WEB_DIR, urlPath === '/' ? 'index.html' : urlPath);
  if (!filePath.startsWith(WEB_DIR) || !fs.existsSync(filePath) || fs.statSync(filePath).isDirectory()) {
    res.writeHead(404);
    res.end('Not found');
    return;
  }
  const ext = path.extname(filePath);
  res.writeHead(200, { 'Content-Type': MIME[ext] || 'application/octet-stream' });
  fs.createReadStream(filePath).pipe(res);
});

await new Promise((r) => server.listen(0, '127.0.0.1', r));
const port = server.address().port;
const baseUrl = `http://127.0.0.1:${port}/`;

// Files a static server does not have: no forecast has been run and serve.py is not running.
const OPTIONAL = /\/(api\/status|data\/forecast\/|data\/scenarios\/today\/)/;

const browser = await chromium.launch();
const errors = [];

try {
  for (const width of [1280, 390]) {
    const context = await browser.newContext({ viewport: { width, height: 800 } });
    // No network beyond this server: map tiles, fonts and weather APIs would make the test depend on
    // other services (and their rate limits).
    await context.route((url) => url.hostname !== '127.0.0.1', (route) => route.fulfill({ status: 200, body: '' }));
    const page = await context.newPage();
    page.on('pageerror', (err) => errors.push(`[${width}] pageerror: ${err.message}`));
    page.on('console', (msg) => {
      const url = msg.location().url || '';
      if (msg.type() !== 'error' || (OPTIONAL.test(url) && msg.text().includes('404'))) return;
      errors.push(`[${width}] console.error: ${msg.text()} ${url}`);
    });

    await page.goto(`${baseUrl}#src=storm`, { waitUntil: 'networkidle' });
    await page.waitForSelector('#rank .v-row', { timeout: 10000 });
    const checks = await page.evaluate(async () => {
      const { state } = await import('/assets/state.js');
      const { dataCredits } = await import('/assets/credits.js');
      const { buildOsnmaTrack } = await import('/assets/map.js');
      const credits = dataCredits({provenance:{masts:{source:'OpenStreetMap; OpenCelliD file missing'}}});
      const ocid = dataCredits({provenance:{masts:{source:'OpenCelliD'}}});
      const track = buildOsnmaTrack({features:[{geometry:{type:'Point', coordinates:[24,54]}, properties:{osnma:'<b>bad</b>', t_utc:'<i>date</i>', source:'<img src=x>', simulated:true}}]});
      const popupLayer = track.getLayers().find((layer) => layer.getPopup?.());
      const markup = popupLayer.getPopup().getContent()();
      const visibleBefore = state.map.hasLayer(state.layers.masts);
      document.getElementById('langBtn').click();
      const translated = document.querySelector('.leaflet-control-layers').textContent.includes('Ryšio bokštai');
      const preserved = state.map.hasLayer(state.layers.masts) === visibleBefore;
      document.getElementById('langBtn').click();
      return { credits: !credits.includes('OpenCelliD') && ocid.includes('OpenCelliD'), safe: !markup.includes('<b>bad</b>') && !markup.includes('<img src=x>'), translated, preserved };
    });
    for (const [name, ok] of Object.entries(checks)) if (!ok) errors.push(`[${width}] ${name} regression`);

    for (const theme of ['light', 'dark']) {
      await page.evaluate((value) => { document.documentElement.dataset.theme = value; }, theme);
      const audit = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa']).analyze();
      for (const v of audit.violations) errors.push(`[${width}/${theme}] ${v.id}: ${v.nodes.length} element(s); ${v.nodes.slice(0, 2).map((n) => n.html).join(' | ')}`);
    }
    await page.locator('#slider').focus();
    await page.keyboard.press('ArrowRight');
    if (await page.locator('#slider').inputValue() !== '1') errors.push(`[${width}] timeline keyboard input failed`);
    await page.waitForTimeout(1100);
    if (!(await page.locator('#srLive').textContent()).trim()) errors.push(`[${width}] timeline live announcement missing`);

    if (width === 1280) {
      await page.click('#play');
      await page.waitForTimeout(500);
      await page.click('#play');
      await page.click('#planOn');
      await page.click('#langBtn');
      await page.click('#langBtn');
    } else if (await page.locator('#tabs').isVisible()) {
      await page.click('#tabs [data-tab="crews"]');
      await page.click('#tabs [data-tab="data"]');
      await page.click('#tabs [data-tab="villages"]');
    }

    await page.screenshot({ path: `tests/smoke_${width}.png`, fullPage: false });
    await context.close();
  }
} finally {
  await browser.close();
  server.close();
}

if (errors.length) {
  console.error(errors.join('\n'));
  process.exit(1);
}
console.log('UI smoke test passed (1280px & 390px, 0 console/page errors).');
