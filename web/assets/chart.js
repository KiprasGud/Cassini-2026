/* Timeline chart with an accessible data table. */
import { fmtN } from './labels.js';
import { state, pick } from './state.js';
import { tr } from './i18n.js';
import { h } from './dom.js';
import { clock } from './clock.js';

// The series, axes and accessible table change when the dataset or language changes.
// Playback and plan toggles only move the cursor over those same series.
let moveCursor;
export function updateTimelineCursor() {
  moveCursor?.();
}

export function renderTimelineChart() {
  const { D } = state;
  moveCursor = null;
  const svg = document.getElementById('timelineSvg');
  const noPlan = D.meta && D.meta.expected_people_without_112;
  if (!svg || !Array.isArray(noPlan) || !noPlan.length) return;
  const withPlan = D.meta.expected_people_without_112_plan;
  const max = Math.max(10, ...noPlan, ...(withPlan || [0]));
  const x = (i) => 6 + i / Math.max(1, noPlan.length - 1) * 348;
  const y = (v) => 106 - Number(v) / max * 98;
  const points = (values) => values.map((v, i) => `${x(i).toFixed(1)},${y(v).toFixed(1)}`).join(' ');
  const node = (tag, attrs, text) => { const e = document.createElementNS('http://www.w3.org/2000/svg', tag); Object.entries(attrs).forEach(([k,v]) => e.setAttribute(k, v)); if (text != null) e.textContent = text; return e; };
  const els = [node('desc', {}, state.lang === 'lt' ? 'Gyventojų be mobiliojo ryšio prognozė, su planu ir be jo.' : 'Expected people without mobile signal, with and without the plan.'),
    node('polyline', { points:points(noPlan), fill:'none', stroke:'var(--bad)', 'stroke-width':2.5 })];
  if (withPlan && withPlan.length === noPlan.length) els.push(node('polyline', { points:points(withPlan), fill:'none', stroke:'var(--good)', 'stroke-width':2.5 }));
  const line = node('line', { y1:8, y2:106, stroke:'var(--muted)', 'stroke-dasharray':'3 2' });
  const dot = node('circle', { r:3.5 });
  moveCursor = () => {
    const cx = x(state.t);
    line.setAttribute('x1', cx);
    line.setAttribute('x2', cx);
    dot.setAttribute('cx', cx);
    dot.setAttribute('cy', y(pick(D.meta, 'expected_people_without_112')[state.t] ?? 0));
    dot.setAttribute('fill', state.usePlan ? 'var(--good)' : 'var(--bad)');
  };
  updateTimelineCursor();
  els.push(line, dot, node('text', { x:6, y:118, fill:'var(--muted)', 'font-size':10 }, clock(0, 0)), node('text', { x:354, y:118, fill:'var(--muted)', 'font-size':10, 'text-anchor':'end' }, clock(noPlan.length - 1, 0)));
  svg.replaceChildren(...els);
  const tbody = document.querySelector('#timelineTable tbody');
  if (tbody) tbody.replaceChildren(...noPlan.map((v, i) => h('tr', {}, h('td', {}, clock(i, 0)), h('td', {}, String(v)), h('td', {}, String(withPlan ? withPlan[i] : '–')))));
  const legend = [h('span', {}, h('span', { className:'chart-no-plan', 'aria-hidden':'true' }, '━ '), `${tr('chartNoPlan')} (${fmtN(Math.max(...noPlan))})`)];
  if (withPlan) legend.push(h('span', {}, h('span', { className:'chart-plan', 'aria-hidden':'true' }, '━ '), `${tr('chartPlan')} (${fmtN(Math.max(...withPlan))})`));
  document.getElementById('chartLegend').replaceChildren(...legend);
}
