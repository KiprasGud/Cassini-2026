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
  assert.deepEqual(await evaluate("[+document.querySelector('#slider').value,document.querySelector('#planToggle').checked]"), [14, true]);
  await evaluate("document.querySelector('#stepFwd').click()");
  assert.equal(await evaluate("+document.querySelector('#slider').value"), 15);
  assert.ok((await evaluate('location.hash')).includes('t=15'));
  await evaluate("document.querySelector('#speedBtn').click()");
  assert.equal(await evaluate("document.querySelector('#speedBtn').textContent"), '2×');
  await evaluate("document.querySelector('#themeBtn').click()");
  assert.ok(['dark', 'light'].includes(await evaluate('document.documentElement.dataset.theme')));
  const injection = "<img src=x onerror=alert(1)>";
  await evaluate(`(async () => { const {state} = await import('/assets/state.js'); const {setT} = await import('/assets/panels.js'); state.D.villages.features[0].properties.name = ${JSON.stringify(injection)}; state.villageQuery = ${JSON.stringify(injection)}; setT(state.t); })()`);
  assert.equal(await evaluate("document.querySelector('#rank img') === null"), true);
  assert.ok((await evaluate("document.querySelector('#rank').textContent")).includes(injection));
  await evaluate("(async () => { const {state} = await import('/assets/state.js'); const {zoomTo} = await import('/assets/panels.js'); zoomTo(state.D.villages.features[0].properties.village_id); })()");
  assert.equal(await evaluate("document.querySelector('.leaflet-popup-content img') === null"), true);
  assert.ok((await evaluate("document.querySelector('.leaflet-popup-content').textContent")).includes(injection));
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
  assert.deepEqual(errors, [], `page errors: ${errors}`);
  console.log(`UI checks passed; screenshots: ${output}`);
  socket.close();
})().catch((error) => { console.error(error); process.exitCode = 1; }).finally(() => browser.kill());
