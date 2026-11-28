/* Repair-crew list (dispatch plan) and the "crews arriving in time" stat. */
import { state } from './state.js';
import { tr } from './i18n.js';
import { h } from './dom.js';
import { renderResponseGantt } from './response.js';

export function renderDispatch() {
  const { D } = state;
  const legs = D.routes ? D.routes.features.map((f) => f.properties) : [];
  const cards = legs.map((p) => {
    const bad = String(p.osnma || '').startsWith('FAILED');
    const pct = Math.max(4, Math.min(100, (p.arrive_h / Math.max(p.deadline_h, 0.1)) * 100));
    const bar = h('i'); bar.style.width = `${pct.toFixed(0)}%`;
    return h('div', { className:'crew-card' }, h('div', { className:'crew-head' }, h('b', {}, String(p.crew || '')), h('span', { className:`badge ${bad ? 'SIMULATED' : 'REAL'}`, title:p.osnma || '' }, bad ? tr('unverified') : tr('verified'))), h('div', { className:'muted' }, `→ ${p.mast_id} (${p.operator})`), h('div', { className:`crew-bar ${p.on_time ? '' : 'late'}` }, bar), h('div', { className:'sub' }, `${tr('arrives')} T+${p.arrive_h} h · ${tr('batteryEnds')} T+${p.deadline_h} h · ${p.on_time ? tr('onTime') : tr('late')}`));
  });
  renderResponseGantt();
  document.getElementById('disp').replaceChildren(...(cards.length ? cards : [h('div', { className:'sub' }, tr('noDispatch'))]));
}

export function renderCrewStat() {
  const { D } = state;
  const legs = D.routes ? D.routes.features.map((f) => f.properties) : [];
  document.getElementById('sCrews').textContent = legs.length ? `${legs.filter((p) => p.on_time).length}/${legs.length}` : '–';
}
