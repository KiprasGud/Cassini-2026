/* Action plan: the dispatch plan as orders a duty officer can hand out - one card per crew, its jobs in
   sequence with clock times (forecast) or T+h (past case), what each job protects and which roads to watch.
   Built from routes.geojson only; print, copy and CSV (export.js) work offline. */
import { state } from './state.js';
import { tr } from './i18n.js';
import { h } from './dom.js';
import { clock, hoursFromNow } from './clock.js';
import { isForecast } from './source.js';

const num = (v, d = 0) => (Number.isFinite(Number(v)) ? Number(v).toLocaleString(state.lang === 'lt' ? 'lt-LT' : 'en-GB', { maximumFractionDigits: d }) : '–');
const ids = (s) => String(s || '').split(',').filter(Boolean);

/** Legs grouped by crew, crews ordered by their first departure. */
export function crewOrders() {
  const legs = ((state.D.routes || {}).features || []).map((f) => f.properties);
  const by = new Map();
  for (const p of legs) {
    if (!by.has(p.crew)) by.set(p.crew, []);
    by.get(p.crew).push(p);
  }
  const crews = [...by.entries()].map(([crew, jobs]) => {
    jobs.sort((a, b) => (a.seq ?? 0) - (b.seq ?? 0) || a.depart_h - b.depart_h);
    const info = ((state.D.meta || {}).crews || []).find((c) => c.crew === crew) || {};
    return { crew, depot: jobs[0].depot, osnma: jobs[0].osnma || info.osnma, return_h: info.return_h, jobs,
      people: jobs.reduce((s, j) => s + (Number(j.people_value) || 0), 0) };
  });
  return crews.sort((a, b) => a.jobs[0].depart_h - b.jobs[0].depart_h);
}

/** Latest departure from the previous stop that still beats the battery: deadline - drive time. */
const latestLeave = (j) => Number(j.deadline_h) - (Number(j.arrive_h) - Number(j.depart_h));

function leaveChip(h0) {
  const d = hoursFromNow(h0);
  if (d === null) return null;
  const cls = d < 0 ? 'past' : d < 3 ? 'soon' : '';
  const txt = d < 0 ? tr('ordPast') : d < 1 ? tr('ordWithinHour') : tr('ordInHours').replace('{n}', num(d, 0));
  return h('span', { className: `ord-chip ${cls}` }, txt);
}

function jobRow(j, i) {
  const crossed = ids(j.crossed_ids).length;
  const watch = [];
  if (Number(j.avoided_blocks) > 0) watch.push(tr('ordDetour').replace('{n}', num(j.avoided_blocks)).replace('{m}', num(j.detour_min, 1)));
  if (crossed) watch.push(tr('ordCrossed').replace('{n}', num(crossed)));
  const late = !j.on_time;
  return h('li', { className: `ord-job ${late ? 'late' : ''}` },
    h('div', { className: 'ord-step' }, String(i + 1)),
    h('div', { className: 'ord-main' },
      h('div', { className: 'ord-line' },
        h('b', {}, `${tr('ordGoTo')} ${j.mast_id}`), j.operator && j.operator !== 'unknown' ? h('span', { className: 'sub' }, ` · ${j.operator}`) : null,
        h('span', { className: 'ord-people' }, `${num(j.people_value)} ${tr('people')}`)),
      h('div', { className: 'ord-times' },
        h('span', {}, `${tr('ordDepart')} ${clock(j.depart_h)}`), ' → ',
        h('span', {}, `${tr('ordArrive')} ${clock(j.arrive_h)}`), ' · ',
        h('span', { className: late ? 'bad' : '' }, `${tr('ordBattery')} ${clock(j.deadline_h)}`),
        late ? h('b', { className: 'bad' }, ` · ${tr('late')}`) : h('span', { className: 'sub' }, ` · ${tr('ordLatest')} ${clock(latestLeave(j))}`)),
      watch.length ? h('div', { className: 'ord-watch' }, '⛔ ', watch.join(' · ')) : null));
}

export function renderOrders() {
  const el = document.getElementById('orders');
  if (!el) return;
  const crews = crewOrders();
  const sum = document.getElementById('ordSummary');
  if (!crews.length) {
    el.replaceChildren(h('div', { className: 'sub' }, tr(isForecast() ? 'ordNoneForecast' : 'noDispatch')));
    if (sum) sum.textContent = '';
    return;
  }
  const legs = crews.flatMap((c) => c.jobs);
  const first = Math.min(...legs.map((j) => Number(j.depart_h)));
  if (sum) {
    sum.textContent = tr('ordSummaryText').replace('{c}', num(crews.length)).replace('{j}', num(legs.length))
      .replace('{o}', num(legs.filter((j) => j.on_time).length)).replace('{t}', clock(first))
      .replace('{k}', num((state.D.meta || {}).people_kept_connected));
  }
  el.replaceChildren(...crews.map((c) => {
    const bad = String(c.osnma || '').startsWith('FAILED');
    return h('article', { className: 'ord-card' },
      h('header', { className: 'ord-head' },
        h('b', {}, c.crew), h('span', { className: 'sub' }, ` · ${c.depot}`),
        leaveChip(c.jobs[0].depart_h),
        h('span', { className: `badge ${bad ? 'SIMULATED' : 'REAL'}`, title: c.osnma || '' }, bad ? tr('unverified') : tr('verified'))),
      h('ol', { className: 'ord-jobs' }, ...c.jobs.map(jobRow)),
      c.return_h != null ? h('div', { className: 'sub ord-return' }, `${tr('ordReturn')} ${clock(c.return_h)}`) : null);
  }));
}

/** Plain-text orders (copy to a message or radio log). */
export function ordersText() {
  const m = state.D.meta || {};
  const lines = [`${tr('ordTitle')} - ${m.area || ''} - ${m.storm || ''}`, tr('ordFooter'), ''];
  for (const c of crewOrders()) {
    lines.push(`${c.crew} (${c.depot})`);
    c.jobs.forEach((j, i) => lines.push(`  ${i + 1}. ${tr('ordGoTo')} ${j.mast_id}: ${tr('ordDepart')} ${clock(j.depart_h)}, ${tr('ordArrive')} ${clock(j.arrive_h)}, `
      + `${tr('ordBattery')} ${clock(j.deadline_h)}${j.on_time ? '' : ` (${tr('late')})`}, ${num(j.people_value)} ${tr('people')}`));
  }
  return lines.join('\n');
}

export function wireOrders() {
  const print = document.getElementById('ordPrint');
  const copy = document.getElementById('ordCopy');
  if (print) print.onclick = () => {
    document.body.classList.add('print-orders');
    const done = () => { document.body.classList.remove('print-orders'); window.removeEventListener('afterprint', done); };
    window.addEventListener('afterprint', done);
    window.print();
    setTimeout(done, 1000);
  };
  if (copy) copy.onclick = async () => {
    try { await navigator.clipboard.writeText(ordersText()); copy.textContent = tr('ordCopied'); } catch { copy.textContent = tr('ordCopyFail'); }
    setTimeout(() => { copy.textContent = tr('ordCopy'); }, 1800);
  };
}
