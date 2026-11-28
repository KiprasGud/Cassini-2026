/* Operations server (serve.py): resources editor + re-plan, the server half of "Forecast now" (app.js), and the
   before/after comparison. On static hosting (no /api/status) a hint says how to start the server. */
import { state, getJson } from './state.js';
import { tr } from './i18n.js';
import { h } from './dom.js';
import { go } from './source.js';

const num = (v, d = 0) => (Number.isFinite(Number(v)) ? Number(v).toLocaleString(state.lang === 'lt' ? 'lt-LT' : 'en-GB', { maximumFractionDigits: d }) : '–');
const JOBS_PER_CREW = 3; // blackout/dispatch.py MAX_JOBS_PER_CREW: default generators per crew
const JOB_TIMEOUT_MS = 45 * 60000; // a national refresh takes about 5 min; give up waiting (not the job) after this

/** Ask the local server who it is; sets state.server (null on static hosting). */
export async function detectServer() {
  try {
    // static hosting answers 404 here; that is expected and not an error worth logging
    const r = await fetch('api/status', { cache: 'no-store' });
    const j = r.ok && (r.headers.get('content-type') || '').includes('json') ? await r.json() : null;
    state.server = j && j.server === 'mobile-signal-ops' ? j : null;
  } catch {
    state.server = null;
  }
  return state.server;
}

async function post(path, body) {
  const r = await fetch(path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body || {}) });
  const j = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(j.error || `HTTP ${r.status}`);
  return j;
}

/** Poll a job until it ends; onTick gets the last log line. */
async function waitJob(id, onTick) {
  const until = Date.now() + JOB_TIMEOUT_MS;
  for (;;) {
    await new Promise((res) => setTimeout(res, 2000));
    if (Date.now() > until) throw new Error(tr('opsTimeout'));
    const j = await getJson(`api/jobs/${id}`);
    if (!j) throw new Error('job lost');
    const last = String(j.log_tail || '').trim().split('\n').pop() || '';
    onTick(last.slice(0, 120));
    if (j.state !== 'running') return j;
  }
}

/** Depots of this area, one row per name (dispatch keys the inventory by name), with current values. */
async function depotRows() {
  const inv = state.mode === 'plan' ? await getJson(`${state.base}inventory.json`) : null;
  const given = new Map(((inv && inv.depots) || []).map((d) => [d.name, d]));
  const rows = new Map();
  for (const f of ((state.D.depots || {}).features || [])) {
    const p = f.properties;
    const name = String(p.name);
    if (rows.has(name)) continue;
    const crews = Number.isFinite(Number(p.crews)) ? Number(p.crews) : 1;
    const g = given.get(name);
    rows.set(name, { name, kind: p.kind, crews: g ? g.crews : crews, generators: g ? g.generators : crews * JOBS_PER_CREW });
  }
  return [...rows.values()];
}

/** Server half of "Forecast now": run_forecast.py --all, then reload on the new run. Throws on failure. */
export async function refreshOnServer(onTick) {
  const job = await post('api/refresh');
  const end = await waitJob(job.id, onTick);
  if (end.state !== 'done') throw new Error(tr('opsFailed'));
  go({ src: 'live', m: state.muni || '' });
}

/** A job already running when the page loaded (another tab, cron is not visible here): re-enable when it ends. */
async function watchRunning(job) {
  try { await waitJob(job.id, (line) => setBusy(true, `${tr('opsBusy')} (${job.kind}) ${line}`)); } catch { /* keep the hint */ }
  setBusy(false, '');
}

function setBusy(on, msg = '') {
  for (const id of ['opsReplan', 'fcNowBtn']) { const b = document.getElementById(id); if (b) b.disabled = on; }
  const s = document.getElementById('opsProgress');
  if (s) { s.hidden = !on && !msg; s.textContent = msg; }
}

export async function renderOps() {
  const box = document.getElementById('opsBox');
  if (!box) return;
  if (box.dataset.built && state.server) { retitleOps(box); return; } // a language switch must not drop the edits
  if (!state.server) {
    box.replaceChildren(h('p', { className: 'sub ops-hint' }, tr('opsNoServer')), h('code', { className: 'ops-cmd' }, 'python serve.py'));
    return;
  }
  const rows = await depotRows();
  const pa = (state.D.meta || {}).plan_assumptions || {};
  const mob = state.planInfo?.inputs?.mobilise_h ?? pa.mobilise_h ?? 2;
  const fuel = state.planInfo?.inputs?.fuel_h ?? pa.fuel_h ?? 12;
  const inp = (val, max, label, step = 1) => h('input', { type: 'number', min: '0', max: String(max), step: String(step), value: String(val), 'aria-label': label, className: 'ops-num' });
  const body = rows.map((r) => {
    const c = inp(r.crews, 20, `${r.name}: ${tr('opsCrews')}`);
    const g = inp(r.generators, 20, `${r.name}: ${tr('opsGens')}`);
    c.dataset.name = r.name; c.dataset.k = 'crews';
    g.dataset.name = r.name; g.dataset.k = 'generators';
    return h('tr', {}, h('th', { scope: 'row' }, r.name), h('td', {}, c), h('td', {}, g));
  });
  const mobIn = inp(mob, 12, tr('opsMobilise'), 0.5); mobIn.id = 'opsMob';
  const fuelIn = inp(fuel, 72, tr('opsFuel'), 1); fuelIn.id = 'opsFuel'; fuelIn.min = '1';
  const replan = h('button', { type: 'button', id: 'opsReplan', className: 'primary' }, tr('opsReplan'));
  const err = h('p', { className: 'ops-err', id: 'opsErr', role: 'alert' });
  box.replaceChildren(
    h('div', { className: 'ops-table-wrap' }, h('table', { className: 'crew-table ops-table' },
      h('thead', {}, h('tr', {}, h('th', { scope: 'col', 'data-k': 'opsDepot' }, tr('opsDepot')), h('th', { scope: 'col', 'data-k': 'opsCrews' }, tr('opsCrews')), h('th', { scope: 'col', 'data-k': 'opsGens' }, tr('opsGens')))),
      h('tbody', {}, ...body))),
    h('div', { className: 'ops-params' },
      h('label', {}, h('span', { 'data-k': 'opsMobilise' }, tr('opsMobilise')), ' ', mobIn), h('label', {}, h('span', { 'data-k': 'opsFuel' }, tr('opsFuel')), ' ', fuelIn)),
    h('div', { className: 'export-row' }, replan),
    h('p', { className: 'sub', id: 'opsProgress', hidden: true }), err);
  replan.onclick = async () => {
    err.textContent = '';
    const depots = [...box.querySelectorAll('input[data-name]')].reduce((acc, el) => {
      const d = acc.find((x) => x.name === el.dataset.name) || (acc.push({ name: el.dataset.name }), acc[acc.length - 1]);
      d[el.dataset.k] = Math.max(0, Math.min(20, Math.round(Number(el.value) || 0)));
      return acc;
    }, []);
    try {
      setBusy(true, tr('opsRunning'));
      const job = await post('api/plan', { base: state.base, depots, mobilise_h: Number(mobIn.value), fuel_h: Number(fuelIn.value) });
      const end = await waitJob(job.id, (line) => setBusy(true, `${tr('opsRunning')} ${line}`));
      if (end.state !== 'done') throw new Error(tr('opsFailed'));
      go({ src: 'plan', op: job.id, tab: 'orders' });
    } catch (e) {
      setBusy(false);
      err.textContent = String(e.message || e);
    }
  };
  replan.dataset.k = 'opsReplan';
  box.dataset.built = '1';
  if (state.allLt) replan.disabled = true; // re-planning needs one municipality's depots
  if (state.server.job) { setBusy(true, `${tr('opsBusy')} (${state.server.job.kind})`); watchRunning(state.server.job); }
}

function retitleOps(box) {
  box.querySelectorAll('[data-k]').forEach((el) => { el.textContent = tr(el.dataset.k); });
}

/** Viewing a saved plan: compare with the data it was made from. */
export async function renderPlanCompare() {
  const el = document.getElementById('opsCompare');
  if (!el) return;
  if (state.mode !== 'plan' || !state.planInfo) { el.hidden = true; return; }
  const base = await getJson(`${state.planInfo.origin}meta.json`);
  const routes = await getJson(`${state.planInfo.origin}routes.geojson`);
  const m = state.D.meta || {};
  const onTime = (fc) => { const f = (fc && fc.features) || []; return `${f.filter((x) => x.properties.on_time).length}/${f.length}`; };
  const row = (label, a, b) => h('tr', {}, h('th', { scope: 'row' }, label), h('td', { className: 'num' }, a), h('td', { className: 'num' }, b));
  el.replaceChildren(
    h('h3', {}, tr('opsCompareTitle')),
    h('p', { className: 'sub' }, tr('opsCompareSub').replace('{t}', state.planInfo.created_utc || '')),
    h('table', { className: 'crew-table' },
      h('thead', {}, h('tr', {}, h('th', {}, ''), h('th', { scope: 'col' }, tr('opsBefore')), h('th', { scope: 'col' }, tr('opsAfter')))),
      h('tbody', {},
        row(tr('opsKept'), num(base && base.people_kept_connected), num(m.people_kept_connected)),
        row(tr('opsPeak'), num(base && (base.peak_people_without_112 || {}).plan), num((m.peak_people_without_112 || {}).plan)),
        row(tr('opsOnTime'), onTime(routes), onTime(state.D.routes)),
        row(tr('opsCrewsUsed'), num(base && (base.crews || []).length), num((m.crews || []).length)))),
    h('button', { type: 'button', className: 'btn-link', onclick: () => {
      const o = state.planInfo.origin;
      const mm = o.match(/^data\/forecast\/[^/]+\/m\/([^/]+)\/$/) || o.match(/^data\/m\/([^/]+)\/$/);
      go({ src: o.startsWith('data/forecast/') ? 'live' : o === 'data/scenarios/today/' ? 'today' : 'storm', m: mm ? mm[1] : '' });
    } }, tr('opsBack')));
  el.hidden = false;
}
