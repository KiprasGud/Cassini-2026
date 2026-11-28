// Run with a local server on port 8765 and Microsoft Edge installed.
// Uses the Chrome DevTools protocol, without third-party dependencies.
const { spawn } = require('node:child_process');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const assert = require('node:assert/strict');

const edge = process.env.EDGE_PATH || 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe';
const output = fs.mkdtempSync(path.join(os.tmpdir(), 'cassini-ui-'));
const browser = spawn(edge, ['--headless', '--disable-gpu', '--no-sandbox', '--disable-extensions', '--remote-debugging-port=9228', `--user-data-dir=${path.join(output, 'profile')}`, 'about:blank'], { windowsHide: true, stdio: 'ignore' });
const delay = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

(async () => {
  let target;
  for (let i = 0; i < 100; i++) {
    try { target = (await (await fetch('http://127.0.0.1:9228/json')).json()).find((p) => p.type === 'page'); if (target) break; } catch {}
    await delay(100);
  }
  assert.ok(target, 'Edge debugging endpoint did not start');
  const socket = new WebSocket(target.webSocketDebuggerUrl);
  await new Promise((resolve, reject) => { socket.onopen = resolve; socket.onerror = reject; });
  let sequence = 0;
  const pending = new Map();
  const errors = [];
  socket.onmessage = ({ data }) => {
    const message = JSON.parse(data);
    if (message.method === 'Runtime.exceptionThrown') errors.push(message.params.exceptionDetails.text);
    if (message.id && pending.has(message.id)) {
      const { resolve, reject } = pending.get(message.id); pending.delete(message.id);
      message.error ? reject(Error(message.error.message)) : resolve(message.result);
    }
  };
  const send = (method, params = {}) => new Promise((resolve, reject) => { const id = ++sequence; pending.set(id, { resolve, reject }); socket.send(JSON.stringify({ id, method, params })); });
  const evaluate = async (expression) => {
    const result = await send('Runtime.evaluate', { expression, returnByValue: true, awaitPromise: true });
    if (result.exceptionDetails) throw Error(result.exceptionDetails.text);
    return result.result.value;
  };
  await send('Page.enable'); await send('Runtime.enable');
  await send('Page.navigate', { url: 'http://127.0.0.1:8765/index.html#t=14&plan=1' });
  let ready = false;
  for (let i = 0; i < 100; i++) { await delay(100); try { ready = await evaluate("document.querySelectorAll('#rank .v-row').length > 0"); if (ready) break; } catch {} }
  assert.ok(ready, 'application failed to load');
  const intervalFixture = { peak_no_plan:{p10:1,p50:2,p90:3}, peak_plan:{p10:0,p50:1,p90:2}, people_hours_avoided_0_36:{p10:0,p50:1,p90:2}, people_kept_connected:{p10:0,p50:1,p90:2} };
  await evaluate(`(async () => { const {state} = await import('/assets/state.js'); const {renderPlanBox} = await import('/assets/panels.js'); state.D.meta.headline_intervals = ${JSON.stringify(intervalFixture)}; renderPlanBox(state.D.meta); })()`);
  assert.ok((await evaluate("document.querySelector('#planBox').textContent")).includes('1 / 2 / 3'));
  await evaluate("(async () => { const {state} = await import('/assets/state.js'); delete state.D.meta.headline_intervals; })()");
  const meta = await (await fetch('http://127.0.0.1:8765/data/meta.json')).json();
  const peaks = meta.peak_people_without_112;
  assert.ok((await evaluate("document.querySelector('#planBox').textContent")).includes(peaks.no_plan.toLocaleString()));
  assert.ok((await evaluate("document.querySelector('#planBox').textContent")).includes(peaks.plan.toLocaleString()));
  for (const [label, key] of [['Sentinel-1','s1_change'], ['DEM','dem'], ['GHSL','population'], ['OSNMA','osnma'], ['EWSS','ewss_alerts']]) {
    const title = await evaluate(`Array.from(document.querySelectorAll('#spaceChips .chip')).find(x => x.textContent === ${JSON.stringify(label)}).title`);
    assert.equal(title, `${label}: ${meta.provenance[key].status}`);
  }
  assert.deepEqual(await evaluate("[+document.querySelector('#slider').value,document.querySelector('#planToggle').checked]"), [14, true]);
  await evaluate("document.querySelector('#stepFwd').click()");
  assert.equal(await evaluate("+document.querySelector('#slider').value"), 15);
  assert.ok((await evaluate('location.hash')).includes('t=15'));
  await evaluate("document.querySelector('#speedBtn').click()");
  assert.equal(await evaluate("document.querySelector('#speedBtn').textContent"), '2×');
  await evaluate("document.querySelector('#planOff').click()");
  assert.equal(await evaluate("document.querySelector('#planToggle').checked"), false);
  await evaluate("document.querySelector('#planOn').click()");
  assert.equal(await evaluate("document.querySelector('#planToggle').checked"), true);
  await evaluate("document.querySelector('#slider').value='0'; document.querySelector('#slider').dispatchEvent(new Event('input',{bubbles:true}))");
  const before = await evaluate("Array.from(document.querySelectorAll('.village-icon')).map(x=>x.style.getPropertyValue('--c')).join(',')");
  await evaluate("document.querySelector('#slider').value='36'; document.querySelector('#slider').dispatchEvent(new Event('input',{bubbles:true}))");
  const after = await evaluate("Array.from(document.querySelectorAll('.village-icon')).map(x=>x.style.getPropertyValue('--c')).join(',')");
  assert.notEqual(before, after, 'village colours must change as the storm progresses');
  await evaluate("document.querySelector('#play').click()"); await delay(650);
  assert.notEqual(await evaluate("+document.querySelector('#slider').value"), 36);
  await evaluate("document.querySelector('#play').click()");
  for (const id of ['tabCrews','tabData','tabVillages']) {
    await evaluate(`document.getElementById('${id}').click()`);
    assert.equal(await evaluate(`document.getElementById('${id}').getAttribute('aria-selected')`), 'true');
  }
  const alertData = await evaluate("(async () => (await import('/assets/state.js')).state.D.alerts[0])()");
  await evaluate(`(async () => { const {zoomTo} = await import('/assets/panels.js'); zoomTo(${JSON.stringify(alertData.area.village_id)}); })()`);
  const alertText = await evaluate("document.querySelector('#alert').textContent");
  assert.ok(alertText.includes(alertData.instruction_lt) && alertText.includes(alertData.instruction_en));
  assert.ok(!alertData.camf_hex || alertText.includes(alertData.camf_hex));
  await evaluate("document.querySelector('#langBtn').click()");
  assert.equal(await evaluate('document.documentElement.lang'), 'lt');
  await evaluate("document.querySelector('#langBtn').click()");
  await evaluate("window.__qaFetch=window.fetch; window.fetch=(url,...args) => String(url).includes('127.0.0.1:8080/nodes') ? Promise.resolve(new Response('[]',{status:200,headers:{'Content-Type':'application/json'}})) : window.__qaFetch(url,...args); document.querySelector('#liveNodesBtn').click()");
  await delay(100);
  assert.ok((await evaluate("document.querySelector('#liveNodesBtn').textContent")).includes('no nodes'));
  await evaluate("document.querySelector('#liveNodesBtn').click(); window.fetch=window.__qaFetch");
  await evaluate("document.querySelector('#storyBtn').click()");
  let storyDone = false;
  for (let i = 0; i < 160; i++) { await delay(100); storyDone = await evaluate("document.querySelector('#storyStep').textContent.startsWith('4/4')"); if (storyDone) break; }
  assert.ok(storyDone, 'story did not reach its final step');
  const storyText = await evaluate("document.querySelector('#storyText').textContent");
  assert.ok(storyText.includes(peaks.no_plan.toLocaleString()) && storyText.includes(peaks.plan.toLocaleString()));
  assert.equal(await evaluate("document.querySelector('#planToggle').checked"), true);
  await delay(4600);
  assert.equal(await evaluate("(async () => (await import('/assets/state.js')).state.storyTimer === null)()"), true);
  await evaluate("document.querySelector('#storyClose').click()");
  await evaluate("document.querySelector('#themeBtn').click()");
  assert.ok(['dark', 'light'].includes(await evaluate('document.documentElement.dataset.theme')));
  const injection = "<img src=x onerror=alert(1)>";
  await evaluate(`(async () => { const {state} = await import('/assets/state.js'); const {setT} = await import('/assets/panels.js'); state.D.villages.features[0].properties.name = ${JSON.stringify(injection)}; state.villageQuery = ${JSON.stringify(injection)}; setT(state.t); })()`);
  assert.equal(await evaluate("document.querySelector('#rank img') === null"), true);
  assert.ok((await evaluate("document.querySelector('#rank').textContent")).includes(injection));
  await evaluate("(async () => { const {state} = await import('/assets/state.js'); const {zoomTo} = await import('/assets/panels.js'); zoomTo(state.D.villages.features[0].properties.village_id); })()");
  for (let i = 0; i < 30; i++) {
    if (await evaluate(`Array.from(document.querySelectorAll('.leaflet-popup-content')).some(x => x.textContent.includes(${JSON.stringify(injection)}))`)) break;
    await delay(100);
  }
  assert.equal(await evaluate("document.querySelector('.leaflet-popup-content img') === null"), true);
  assert.ok(await evaluate(`Array.from(document.querySelectorAll('.leaflet-popup-content')).some(x => x.textContent.includes(${JSON.stringify(injection)}))`));
  await evaluate("(async () => { const {state} = await import('/assets/state.js'); const {setT} = await import('/assets/panels.js'); state.villageQuery = ''; setT(state.t); })()");
  await evaluate("document.querySelector('#tabVillages').focus(); document.querySelector('#tabVillages').dispatchEvent(new KeyboardEvent('keydown',{key:'ArrowRight',bubbles:true}))");
  assert.equal(await evaluate("document.activeElement.id"), 'tabCrews');
  for (const [width, height] of [[360, 640], [390, 844], [768, 1024], [844, 390], [1366, 768], [1920, 1080]]) {
    await send('Emulation.setDeviceMetricsOverride', { width, height, deviceScaleFactor: 1, mobile: width < 700 });
    await delay(200);
    const size = await evaluate('({scroll:document.documentElement.scrollWidth, viewport:document.documentElement.clientWidth})');
    assert.ok(size.scroll <= size.viewport, `${width}x${height} overflows: ${JSON.stringify(size)}`);
    for (const theme of ['light', 'dark']) {
      await evaluate(`document.documentElement.dataset.theme = '${theme}'`);
      const shot = await send('Page.captureScreenshot', { format: 'png' });
      fs.writeFileSync(path.join(output, `${width}x${height}-${theme}.png`), Buffer.from(shot.data, 'base64'));
    }
    console.log(`${width}x${height}: no horizontal overflow`);
  }
  await send('Page.navigate', { url:'http://127.0.0.1:8765/report.html' });
  let reportReady = false;
  for (let i = 0; i < 100; i++) { await delay(100); try { reportReady = await evaluate("document.querySelectorAll('#villList .v-row').length > 0"); if (reportReady) break; } catch {} }
  assert.ok(reportReady, 'report failed to load');
  assert.ok((await evaluate("document.querySelector('#summaryText').textContent")).includes(peaks.no_plan.toLocaleString()));
  assert.ok((await evaluate("document.querySelector('#summaryText').textContent")).includes(peaks.plan.toLocaleString()));
  // exports (issue #111): full ranked list, UTF-8 BOM, provenance travels with GeoJSON
  await send('Page.navigate', { url:'http://127.0.0.1:8765/index.html' });
  for (let i = 0; i < 100; i++) { await delay(100); try { if (await evaluate("document.querySelectorAll('#rank .v-row').length > 0")) break; } catch {} }
  const exp = JSON.parse(await evaluate("(async () => { const m = await import('/assets/export.js'); const rows = m.rankedVillageRows(); return JSON.stringify({ n: rows.length, first: rows[0].village_id, name: rows[0].name, bom: m.toCsv(['a'], []).charCodeAt(0) === 0xfeff, geoProv: Object.keys(JSON.parse(m.villagesGeoJson())).includes('provenance') }); })()"));
  assert.equal(exp.n, meta.villages, 'villages export must list every village');
  assert.ok(exp.bom && exp.geoProv, 'CSV needs a UTF-8 BOM and GeoJSON needs provenance');
  for (const id of ['exportVillCsv', 'exportVillGeo', 'exportCrewCsv', 'exportCrewGeo']) {
    assert.equal(await evaluate(`document.getElementById('${id}') && !document.getElementById('${id}').disabled`), true, `${id} must be enabled`);
  }
  // one-page briefing (report.html#v=ID): shows village figures and hides the district summary
  await send('Page.navigate', { url:`http://127.0.0.1:8765/report.html#v=${exp.first}&lang=lt` });
  let briefReady = false;
  for (let i = 0; i < 100; i++) { await delay(100); try { briefReady = await evaluate("document.getElementById('bfHeadline').textContent.length > 0"); if (briefReady) break; } catch {} }
  assert.ok(briefReady, 'briefing failed to load');
  assert.equal(await evaluate("document.getElementById('briefing').hidden"), false);
  assert.equal(await evaluate("document.getElementById('districtView').hidden"), true);
  assert.ok((await evaluate("document.getElementById('bfHeadline').textContent")).includes(exp.name));
  assert.deepEqual(errors, [], `page errors: ${errors}`);
  console.log(`UI checks passed; screenshots: ${output}`);
  socket.close();
})().catch((error) => { console.error(error); process.exitCode = 1; }).finally(() => browser.kill());
