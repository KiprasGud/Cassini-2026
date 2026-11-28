/* Repair-crew list (dispatch plan) and the "crews arriving in time" stat. */
import { state } from './state.js';
import { tr } from './i18n.js';
import { h } from './dom.js';
import { renderResponseGantt } from './response.js';
import { clock } from './clock.js';

/** Crew plan as one compact table, tightest margin first (UI_PLAN §7.4); the Gantt chart above shows the timing. */
export function renderDispatch() {
  const { D } = state;
  const legs = D.routes ? D.routes.features.map((f) => f.properties) : [];
  renderResponseGantt();
  const el = document.getElementById('disp');
  if (!legs.length) { el.replaceChildren(h('div', { className:'sub' }, tr('noDispatch'))); return; }
  const fmt = (v) => (Number.isFinite(Number(v)) ? Number(v).toLocaleString(state.lang === 'lt' ? 'lt-LT' : 'en-GB', { maximumFractionDigits: 1 }) : '–');
  const margin = (p) => Number(p.deadline_h) - Number(p.arrive_h);
  const rows = [...legs].sort((a, b) => margin(a) - margin(b)).map((p) => {
    const bad = String(p.osnma || '').startsWith('FAILED');
    const m = margin(p);
    return h('tr', { className: p.on_time ? '' : 'late' },
      h('th', { scope:'row' }, String(p.crew || '')),
      h('td', {}, `${p.mast_id || ''}`, p.operator && p.operator !== 'unknown' ? h('span', { className:'sub' }, ` ${p.operator}`) : null),
      h('td', { className:'num' }, clock(p.arrive_h)),
      h('td', { className:'num' }, clock(p.deadline_h)),
      h('td', { className:`num ${m < 1 ? 'tight' : ''}` }, p.on_time ? `${fmt(m)} h` : tr('late')),
      // short mark in the table; the full wording is the tooltip and the accessible name
      h('td', {}, h('span', { className:`badge ${bad ? 'SIMULATED' : 'REAL'}`, title:`${bad ? tr('unverified') : tr('verified')} (${p.osnma || ''})`, 'aria-label': bad ? tr('unverified') : tr('verified') }, bad ? '✗' : '✓')));
  });
  const head = h('tr', {}, ...['colCrew', 'colMast', 'arrives', 'colBattery', 'colMargin', 'colGalileo'].map((k) => h('th', { scope:'col' }, tr(k))));
  el.replaceChildren(h('div', { className:'crew-table-wrap', tabindex:0 }, h('table', { className:'crew-table' }, h('thead', {}, head), h('tbody', {}, ...rows))));
}

export function renderCrewStat() {
  const { D } = state;
  const legs = D.routes ? D.routes.features.map((f) => f.properties) : [];
  document.getElementById('sCrews').textContent = legs.length ? `${legs.filter((p) => p.on_time).length}/${legs.length}` : '–';
}
