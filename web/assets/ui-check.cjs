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
  await send('Page.navigate', { url: 'http://127.0.0.1:8765/index.html#src=storm&t=14&plan=1' });
  let ready = false;
  for (let i = 0; i < 100; i++) { await delay(100); try { ready = await evaluate("document.querySelectorAll('#rank .v-row').length > 0"); if (ready) break; } catch {} }
  assert.ok(ready, 'application failed to load');
  const authCases = await evaluate(`(async () => {
    const { crewAuth } = await import('/assets/crew-auth.js');
    return [
      ['AUTHENTICATED', 'REAL'], ['AUTHENTICATED (OSNMAlib sample recording, not crew device)', 'PARTIAL'],
      ['AUTHENTICATED (simulated)', 'SIMULATED'], ['FAILED - simulated spoofing (demo scenario)', 'REAL'],
      ['NOT AUTHENTICATED', 'PARTIAL'], [null, 'REAL']
    ].map(([raw, source]) => { const a = crewAuth(raw, source); return [a.verified, a.badge]; });
  })()`);
  assert.deepEqual(authCases, [[true, 'REAL'], [false, 'PARTIAL'], [false, 'SIMULATED'], [false, 'SIMULATED'], [false, 'PARTIAL'], [false, 'UNKNOWN']]);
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
  await evaluate("window.qaRow = document.querySelector('#timelineTable tbody tr'); window.qaCurve = document.querySelector('#timelineSvg polyline'); window.qaX = document.querySelector('#timelineSvg circle').getAttribute('cx')");
  await evaluate("document.querySelector('#stepFwd').click()");
  assert.ok(await evaluate("window.qaRow === document.querySelector('#timelineTable tbody tr') && window.qaCurve === document.querySelector('#timelineSvg polyline') && window.qaX !== document.querySelector('#timelineSvg circle').getAttribute('cx')"), 'moving the cursor preserves the table and curves');
  assert.equal(await evaluate("+document.querySelector('#slider').value"), 15);
  assert.ok((await evaluate('location.hash')).includes('t=15'));
  await evaluate("document.querySelector('#speedBtn').click()");
  assert.equal(await evaluate("document.querySelector('#speedBtn').textContent"), '2×');
  await evaluate("document.querySelector('#planOff').click()");
  assert.equal(await evaluate("document.querySelector('#timelineSvg circle').getAttribute('fill')"), 'var(--bad)');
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
  const translations = await evaluate("Object.fromEntries([...document.querySelectorAll('#alert p[lang]')].map(p => [p.lang, p.textContent]))");
  for (const lang of ['lt', 'en', 'pl', 'ru']) {
    if (alertData['instruction_' + lang]) assert.equal(translations[lang], alertData['instruction_' + lang]);
  }
  assert.ok(!alertData.camf_hex || alertText.includes(alertData.camf_hex));
  const halfHour = await evaluate(`(async () => {
    const { state } = await import('/assets/state.js');
    const { setT } = await import('/assets/panels.js');
    const village = state.D.villages.features[0].properties;
    const saved = { ...village };
    const query = state.villageQuery;
    try {
      Object.assign(village, { name: 'Half-hour fixture', median_silent_start_h: 4.5 });
      state.villageQuery = village.name;
      setT(state.t);
      return document.querySelector('#rank .v-when b').textContent;
    } finally {
      Object.assign(village, saved);
      state.villageQuery = query;
      setT(state.t);
    }
  })()`);
  assert.equal(halfHour, 'T+4.5 h', 'ranking preserves half-hour outage estimates');
  await evaluate("document.querySelector('#langBtn').click()");
  assert.equal(await evaluate('document.documentElement.lang'), 'lt');
  await evaluate("document.querySelector('#langBtn').click()");
  await evaluate("window.__qaFetch=window.fetch; window.fetch=(url,...args) => String(url).includes('127.0.0.1:8080/nodes') ? Promise.resolve(new Response('[]',{status:200,headers:{'Content-Type':'application/json'}})) : window.__qaFetch(url,...args); document.querySelector('#liveNodesBtn').click()");
  await delay(100);
  assert.ok((await evaluate("document.querySelector('#liveNodesBtn').textContent")).includes('no nodes'));
  await evaluate("document.querySelector('#liveNodesBtn').click(); window.fetch=window.__qaFetch");
  await evaluate("document.querySelector('#storyBtn').click()");
  let storyDone = false;
  // 5 steps since the crew replay (step 4/5, about 20 s) was added
  for (let i = 0; i < 450; i++) { await delay(100); storyDone = await evaluate("document.querySelector('#storyStep').textContent.startsWith('5/5')"); if (storyDone) break; }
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
  assert.equal(await evaluate("document.activeElement.id"), 'tabOrders'); // tab order: villages, action plan, crews, data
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
  await send('Page.navigate', { url:'http://127.0.0.1:8765/index.html#src=storm' });
  for (let i = 0; i < 100; i++) { await delay(100); try { if (await evaluate("document.querySelectorAll('#rank .v-row').length > 0")) break; } catch {} }
  const exp = JSON.parse(await evaluate("(async () => { const m = await import('/assets/export.js'); const rows = m.rankedVillageRows(); return JSON.stringify({ n: rows.length, first: rows[0].village_id, name: rows[0].name, bom: m.toCsv(['a'], []).charCodeAt(0) === 0xfeff, geoProv: Object.keys(JSON.parse(m.villagesGeoJson())).includes('provenance') }); })()"));
  assert.equal(exp.n, meta.villages, 'villages export must list every village');
  assert.ok(exp.bom && exp.geoProv, 'CSV needs a UTF-8 BOM and GeoJSON needs provenance');
  for (const id of ['exportVillCsv', 'exportVillGeo', 'exportCrewCsv', 'exportCrewGeo']) {
    assert.equal(await evaluate(`document.getElementById('${id}') && !document.getElementById('${id}').disabled`), true, `${id} must be enabled`);
  }
  // map views and presentation mode (UI_PLAN §4.1, §5.2): keys 1-4, hash key `view`, crew panel only in view 3
  await send('Page.navigate', { url:'http://127.0.0.1:8765/index.html?check=views#src=storm&t=12&view=why&present=1' });
  for (let i = 0; i < 100; i++) { await delay(100); try { if (await evaluate("document.querySelectorAll('#rank .v-row').length > 0")) break; } catch {} }
  await delay(300);
  assert.equal(await evaluate("(async () => (await import('/assets/state.js')).state.view)()"), 'why', 'hash view=why must open the Why view');
  assert.equal(await evaluate("document.body.classList.contains('present')"), true, 'hash present=1 must open presentation mode');
  assert.equal(await evaluate("document.querySelector('.lower').offsetParent === null"), true, 'presentation mode hides the lower panels');
  assert.equal(await evaluate("(async () => { const {state} = await import('/assets/state.js'); return state.map.hasLayer(state.layers.masts); })()"), false, 'Why view hides masts');
  const pressKey = (k) => evaluate(`document.dispatchEvent(new KeyboardEvent('keydown', { key: '${k}', bubbles: true }))`);
  await pressKey('3'); await delay(300);
  assert.equal(await evaluate("location.hash.includes('view=crews')"), true, 'key 3 opens the crew view');
  assert.equal(await evaluate("document.querySelector('#planToggle').checked"), true, 'the crew view switches the plan on');
  assert.equal(await evaluate("document.querySelector('.rs-hud').hidden"), false, 'crew panel shows in the crew view');
  await pressKey('1'); await delay(300);
  assert.equal(await evaluate("document.querySelector('.rs-hud').hidden"), true, 'crew panel is hidden outside the crew view');
  assert.ok((await evaluate("document.querySelector('.legend').textContent")).includes('Phone mast on air'), 'legend lists visible masts');
  await pressKey('F'); await delay(200);
  assert.equal(await evaluate("document.body.classList.contains('present') || location.hash.includes('present=1')"), false, 'F leaves presentation mode');
  console.log('views and presentation mode: ok');
  // wording (mobile signal), roadblocks on crew routes, hands-free tour with subtitles
  assert.equal(await evaluate("document.body.innerText.includes('112 Blackout')"), false, 'old product name must be gone');
  await pressKey('3'); await delay(400);
  assert.ok(await evaluate("document.querySelectorAll('.rb-icon').length > 0"), 'crew view shows roadblock markers');
  await pressKey('T'); await delay(1500);
  assert.equal(await evaluate("document.getElementById('subtitle').hidden"), false, 'tour shows subtitles');
  const sub1 = await evaluate("document.querySelector('#subtitle .sub-text').textContent");
  assert.ok(sub1.length > 20, 'subtitle has text');
  await delay(9500);
  assert.notEqual(await evaluate("document.querySelector('#subtitle .sub-text').textContent"), sub1, 'tour moves on by itself');
  await pressKey('Escape'); await delay(300);
  assert.equal(await evaluate("document.getElementById('subtitle').hidden"), true, 'Esc stops the tour');
  console.log('wording, roadblocks and tour: ok');
  // operations: action plan cards from the dispatch plan; resources editor hidden without serve.py (hint instead)
  await send('Page.navigate', { url:'http://127.0.0.1:8765/index.html?check=ops#src=storm&tab=orders' });
  for (let i = 0; i < 100; i++) { await delay(100); try { if (await evaluate("document.querySelectorAll('.ord-card').length > 0")) break; } catch {} }
  const ord = await evaluate(`(async () => { const routes = await (await fetch('data/routes.geojson')).json();
    return { cards: document.querySelectorAll('.ord-card').length, jobs: document.querySelectorAll('.ord-job').length, legs: routes.features.length,
      crews: new Set(routes.features.map((f) => f.properties.crew)).size, hint: document.querySelector('#opsBox .ops-cmd') !== null,
      inputs: document.querySelectorAll('#opsBox input').length, pill: document.getElementById('opsStatus').hidden,
      server: await fetch('api/status').then((r) => r.ok).catch(() => false) }; })()`);
  assert.equal(ord.jobs, ord.legs, 'action plan lists every crew job');
  assert.equal(ord.cards, ord.crews, 'one action-plan card per crew');
  if (ord.server) assert.ok(!ord.hint && ord.inputs > 0, 'with serve.py the resources editor lists the stations');
  else assert.ok(ord.hint && ord.inputs === 0, 'without serve.py the resources editor shows the start hint only');
  // live forecast landing (only where run_forecast.py has published a run; web/data/forecast/ is not committed)
  if (await evaluate("fetch('data/forecast/latest.json').then((r) => r.ok)")) {
    await send('Page.navigate', { url:'http://127.0.0.1:8765/index.html?check=live' });
    for (let i = 0; i < 100; i++) { await delay(100); try { if (await evaluate("!document.getElementById('opsStatus').hidden")) break; } catch {} }
    assert.ok(/^(Calm|Watch|Warning)/.test(await evaluate("document.getElementById('opsStatus').textContent")), 'live forecast shows a storm status');
    assert.equal(await evaluate("location.hash.includes('src=live')"), true, 'the live forecast is the default');
    assert.equal(await evaluate("document.getElementById('forecastBanner').hidden"), false, 'forecast banner says forecast, not observed');
    console.log('live forecast landing: ok');
    // a municipality that was not modelled falls back to All Lithuania instead of the "files missing" error
    await send('Page.navigate', { url:'http://127.0.0.1:8765/index.html?check=fallback#src=live&m=not-a-municipality' });
    for (let i = 0; i < 100; i++) { await delay(100); try { if (await evaluate("document.body.classList.contains('all-lt')")) break; } catch {} }
    assert.equal(await evaluate("document.getElementById('statusBanner').hidden"), true, 'no error banner on the fallback');
    assert.ok((await evaluate("location.hash")).includes('m=lt'), 'fallback is All Lithuania');
  }
  // All Lithuania: no municipality loaded, the national view and a 7-day weather row per municipality
  await send('Page.navigate', { url:'http://127.0.0.1:8765/index.html?check=alllt#src=storm&m=lt' });
  for (let i = 0; i < 100; i++) { await delay(100); try { if (await evaluate("document.body.classList.contains('all-lt') && document.getElementById('muniPicker').options.length > 1")) break; } catch {} }
  const allLt = await evaluate(`({ picker: document.getElementById('muniPicker').value, first: document.getElementById('muniPicker').options[0].value,
    view: document.querySelector('#viewSeg [aria-pressed=true]').dataset.view, wx: !document.getElementById('wxBox').hidden,
    status: document.getElementById('statusBanner').hidden, stats: getComputedStyle(document.querySelector('.stats')).display })`);
  assert.deepEqual([allLt.picker, allLt.first, allLt.view, allLt.wx, allLt.status, allLt.stats], ['lt', 'lt', 'lt', true, true, 'none'], 'All Lithuania view');
  const rainTotals = await evaluate(`(async () => {
    const { state } = await import('/assets/state.js');
    const { renderWeather } = await import('/assets/live.js');
    const day = precip_mm => ({ date: '2026-11-29', hours: 24, gust_max: 10, precip_mm });
    state.wx = { municipalities: [[], [null], [3, null], [0, 0], [1, 2]].map((rain, i) => ({
      slug: 'test-' + i, name: 'Rain fixture ' + i, daily: rain.map(day)
    })) };
    renderWeather();
    return [...document.querySelectorAll('.wx-lt tbody tr')]
      .filter(row => row.cells[0].textContent.startsWith('Rain fixture'))
      .map(row => row.cells[4].textContent);
  })()`);
  assert.deepEqual(rainTotals, ['–', '–', '–', '0', '3'], 'rainfall totals preserve missing values and measured zero');
  // browser "Forecast now" mirrors download/get_forecast.py (tests/test_forecast_window.py vectors)
  const rules = await evaluate(`(async () => { const W = await import('/assets/weather.js');
    const H = 3600000, t0 = Date.UTC(2026, 11, 1), times = Array.from({ length: 168 }, (_, i) => t0 + i * H);
    const g = times.map((_, i) => (i >= 30 && i < 36 ? 25 : 8));
    const win = W.stormWindow(times, g, t0), keep = win.keep.reduce((a, k, i) => (k ? a.concat(i) : a), []);
    const members = Array.from({ length: 10 }, (_, m) => times.map((_, i) => (m < 3 && i >= 50 && i < 55 ? 22 : m === 3 && i === 150 ? 21 : 10)));
    const k2 = times.map((_, i) => i >= 44 && i < 92);
    const days = W.dailySummary(times.slice(0, 48), times.slice(0, 48).map((_, i) => (i === 22 ? 30 : 10)));
    return [W.stormStatus(12, 0.8, 0.9), W.stormStatus(12, null, null), W.stormStatus(12, 0.3, 0.4), W.stormStatus(null, null, 0.05),
      win.onset, keep[0], keep.length, W.memberShare(members, k2).join(), W.ensembleOnset(members), days[1].gust_max, days[0].partial]; })()`);
  assert.deepEqual(rules, ['warning', 'warning', 'watch', 'calm', 30, 24, 48, '0.3,0.4', 50, 30, true], 'weather.js rules match get_forecast.py');
  console.log('all lithuania + weather rules: ok');
  console.log('action plan: ok');
  // one-page briefing (report.html#v=ID): shows village figures and hides the district summary
  await send('Page.navigate', { url:`http://127.0.0.1:8765/report.html#v=${exp.first}&lang=lt` });
  let briefReady = false;
  for (let i = 0; i < 100; i++) { await delay(100); try { briefReady = await evaluate("document.getElementById('bfHeadline').textContent.length > 0"); if (briefReady) break; } catch {} }
  assert.ok(briefReady, 'briefing failed to load');
  assert.equal(await evaluate("document.getElementById('briefing').hidden"), false);
  assert.equal(await evaluate("document.getElementById('districtView').hidden"), true);
  assert.ok((await evaluate("document.getElementById('bfHeadline').textContent")).includes(exp.name));
  const municipalBase = 'data/m/akmenes-r/';
  const reportArea = await evaluate(`fetch('${municipalBase}meta.json').then(r => r.json()).then(m => m.area)`);
  await evaluate(`location.hash = new URLSearchParams({ base: '${municipalBase}', lang: 'en' }).toString()`);
  let areaChanged = false;
  for (let i = 0; i < 100; i++) {
    await delay(100);
    try { areaChanged = await evaluate(`document.querySelector('#metaSub').textContent.includes(${JSON.stringify(reportArea)})`); } catch {}
    if (areaChanged) break;
  }
  assert.ok(areaChanged, 'changing report area reloads its data');
  await evaluate("document.querySelector('#langBtn').click()");
  const back = new URL(await evaluate("document.querySelector('#backBtn').href"));
  assert.deepEqual(Object.fromEntries(new URLSearchParams(back.hash.slice(1))), { src: 'storm', lang: 'lt', m: 'akmenes-r' });
  assert.ok(await evaluate("location.hash.includes('lang=lt')"), 'language survives a report reload');
  assert.deepEqual(errors, [], `page errors: ${errors}`);
  console.log(`UI checks passed; screenshots: ${output}`);
  socket.close();
})().catch((error) => { console.error(error); process.exitCode = 1; }).finally(() => browser.kill());
