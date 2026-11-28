// Capture the committed demo data. Start `python -m http.server 8000 --directory web` first.
// Requires Node.js with WebSocket and a local Edge installation; set EDGE_PATH to override.
const { spawn } = require('node:child_process');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const assert = require('node:assert/strict');

const dir = path.join(__dirname, 'screenshots');
fs.mkdirSync(dir, { recursive: true });
const profile = fs.mkdtempSync(path.join(os.tmpdir(), 'cassini-capture-'));
const edge = process.env.EDGE_PATH || 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe';
const browser = spawn(edge, ['--headless', '--disable-gpu', '--no-sandbox', '--disable-extensions', '--remote-debugging-port=9237', `--user-data-dir=${profile}`, 'about:blank'], { windowsHide: true, stdio: 'ignore' });
const delay = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

(async () => {
  let page;
  for (let i = 0; i < 100; i++) {
    try { page = (await (await fetch('http://127.0.0.1:9237/json')).json()).find((p) => p.type === 'page'); if (page) break; } catch {}
    await delay(100);
  }
  assert.ok(page, 'Edge did not start');
  const socket = new WebSocket(page.webSocketDebuggerUrl);
  await new Promise((resolve, reject) => { socket.onopen = resolve; socket.onerror = reject; });
  const pending = new Map(); let seq = 0;
  socket.onmessage = ({ data }) => {
    const m = JSON.parse(data);
    if (m.id && pending.has(m.id)) { const p = pending.get(m.id); pending.delete(m.id); m.error ? p.reject(Error(m.error.message)) : p.resolve(m.result); }
  };
  const send = (method, params = {}) => new Promise((resolve, reject) => { const id = ++seq; pending.set(id, { resolve, reject }); socket.send(JSON.stringify({ id, method, params })); });
  const evaluate = async (expression) => {
    const r = await send('Runtime.evaluate', { expression, returnByValue: true, awaitPromise: true });
    if (r.exceptionDetails) throw Error(r.exceptionDetails.text);
    return r.result.value;
  };
  await send('Page.enable'); await send('Runtime.enable');
  await send('Emulation.setDeviceMetricsOverride', { width:1440, height:900, deviceScaleFactor:1, mobile:false });
  await send('Page.navigate', { url:'http://127.0.0.1:8000/index.html#t=0&plan=0&lang=en' });
  let loaded = false;
  for (let i = 0; i < 100; i++) { await delay(100); try { loaded = await evaluate("document.querySelectorAll('#rank .v-row').length > 0"); if (loaded) break; } catch {} }
  assert.ok(loaded, 'The demo did not load');
  for (const hour of [0, 6, 16]) for (const plan of [0, 1]) {
    await evaluate(`document.querySelector('#${plan ? 'planOn' : 'planOff'}').click(); document.querySelector('#slider').value='${hour}'; document.querySelector('#slider').dispatchEvent(new Event('input',{bubbles:true}))`);
    assert.deepEqual(await evaluate("[+document.querySelector('#slider').value,document.querySelector('#planToggle').checked]"), [hour, Boolean(plan)]);
    await evaluate("document.documentElement.dataset.theme='light'; document.querySelector('.main').scrollIntoView({block:'start'}); document.querySelector('#map').focus({preventScroll:true})");
    await delay(1200);
    const shot = await send('Page.captureScreenshot', { format:'png' });
    const target = path.join(dir, `t${String(hour).padStart(2, '0')}-plan${plan}.png`);
    fs.writeFileSync(target, Buffer.from(shot.data, 'base64'));
    console.log(target);
  }
  socket.close();
})().catch((error) => { console.error(error); process.exitCode = 1; }).finally(() => browser.kill());
