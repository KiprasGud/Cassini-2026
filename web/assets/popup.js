/* One popup component for every map entity: title, one big number, key/value rows, provenance badge, action button.
   Popups are bound as functions, so their text is rebuilt (in the current language and hour) each time they open
   and when refreshOpenPopups() runs after a language or hour change. */
import { state, pick } from './state.js';
import { tr } from './i18n.js';
import { showAlert, showTab, zoomTo } from './panels.js';
import { clock } from './clock.js';

const esc = (s) => String(s ?? '').replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));

/** Number in the UI language (decimal comma in LT), with `d` decimals. */
export const num = (x, d = 0) => (x === null || x === undefined || Number.isNaN(+x)) ? '–'
  : (+x).toLocaleString(state.lang === 'lt' ? 'lt-LT' : 'en-GB', { minimumFractionDigits: d, maximumFractionDigits: d });
const pct = (p) => `${num((p || 0) * 100)} %`;
const hours = (h, d = 1) => (h === null || h === undefined || Number.isNaN(+h)) ? '–' : `${num(h, d)} ${tr('unitH')}`;
const atHour = (h) => clock(h);

/** Status badge for a provenance key in meta.json (or a literal status). */
function badge(status, title) {
  const st = ['REAL', 'PARTIAL', 'INFERRED', 'SIMULATED'].includes(status) ? status : 'INFERRED';
  return `<span class="badge ${st}" title="${esc(title || '')}">${tr('st' + st)}</span>`;
}
const provBadge = (key) => {
  const p = (state.D.meta && state.D.meta.provenance && state.D.meta.provenance[key]) || {};
  return badge(p.status, p.source ? `${p.source}${p.detail ? ' – ' + p.detail : ''}` : key);
};

/**
 * @param {{title: string, kind: string, big: {value: string, label: string}, rows: Array<[string, string]>,
 *          badge: string, note?: string, action?: {label: string, name: string, arg?: string}}} c
 */
export function popupHtml(c) {
  return `<div class="pop">`
    + `<div class="pop-head"><div><div class="pop-kind">${esc(c.kind)}</div><div class="pop-title">${esc(c.title)}</div></div>${c.badge}</div>`
    + (c.lead ? `<p class="pop-lead">${esc(c.lead)}</p>` : '') // one plain sentence before the numbers (UI_PLAN §7.3)
    + `<div class="pop-big"><b>${c.big.value}</b><span>${esc(c.big.label)}</span></div>`
    + `<dl class="pop-rows">${c.rows.map(([k, v]) => `<dt>${esc(k)}</dt><dd>${v}</dd>`).join('')}</dl>`
    + (c.note ? `<div class="pop-note">${esc(c.note)}</div>` : '')
    + (c.noteHtml ? `<div class="pop-note">${c.noteHtml}</div>` : '') // built from numbers and tr() strings only
    + (c.action ? `<button type="button" class="pop-action" data-pop-action="${c.action.name}" data-pop-arg="${esc(c.action.arg || '')}">${esc(c.action.label)}</button>` : '')
    + `</div>`;
}

const placeName = (place) => tr('place_' + place) === 'place_' + place ? place : tr('place_' + place);
export const depotName = (name) => (!name || name === 'fire_station') ? tr('lgDepot') : name;
const osnmaOk = (s) => !String(s || '').startsWith('FAILED');

export function villagePopup(p) {
  const now = pick(p, 'p_series')[state.t] || 0;
  return popupHtml({
    kind: `${tr('popVillage')} · ${placeName(p.place)}`,
    title: p.name,
    badge: provBadge('calibration'),
    lead: p.baseline_no_coverage || !(Number(p.n_masts_covering) >= 1) ? '' : tr(Number(p.n_masts_covering) === 1 ? 'popLeadOne' : 'popLeadMany').replaceAll('{n}', num(p.n_masts_covering)),
    big: { value: pct(now), label: `${tr('popNo112At')} T+${state.t} ${tr('unitH')}${state.usePlan ? ' · ' + tr('popWithPlan') : ''}` },
    rows: [
      [tr('popResidents'), `${num(p.population)} ${tr('unitPeople')}`],
      [tr('popMastsCover'), num(p.n_masts_covering)],
      [tr('popWithin24'), pct(pick(p, 'p_silent_24h'))],
      [tr('popSilentFrom'), atHour(p.median_silent_start_h)],
      [tr('popExpectedSilent'), hours(p.expected_silent_h)],
    ],
    note: p.baseline_no_coverage ? tr('popNoCoverage') : '',
    action: { label: tr('popShowWarning'), name: 'alert', arg: p.village_id },
  });
}

export function mastPopup(p, latlng) {
  const now = pick(p, 'p_down_series')[state.t] || 0;
  return popupHtml({
    kind: tr('lgMast'),
    title: p.mast_id,
    badge: provBadge('masts'),
    big: { value: pct(now), label: `${tr('popOffAirAt')} T+${state.t} ${tr('unitH')}` },
    rows: [
      [tr('popOperator'), esc(!p.operator || p.operator === 'unknown' ? tr('popUnknown') : p.operator)],
      [tr('popGridLoss'), pct(p.p_grid_loss)],
      [tr('popBattery'), `${hours(p.battery_h)} ${provBadge('battery')}`],
      [tr('popOffAirFrom'), atHour(p.deadline_h)],
      [tr('popCoverage'), p.coverage_m ? `${num(p.coverage_m / 1000, 1)} km` : '–'],
    ],
    action: { label: tr('popZoom'), name: 'zoom', arg: `${latlng.lat},${latlng.lng}` },
  });
}

export function depotPopup(props) {
  const p = typeof props === 'string' ? { name: props } : props;
  const name = p.name;
  const legs = state.D.routes ? state.D.routes.features.map((f) => f.properties).filter((r) => r.depot === name) : [];
  const crews = new Set(legs.map((r) => r.crew));
  return popupHtml({
    kind: tr('lgDepot'),
    title: depotName(name),
    badge: provBadge('depots'),
    big: { value: num(legs.length), label: tr('popJobs') },
    rows: [
      ...(p.kind ? [[tr('popKind'), tr('kind' + p.kind)]] : []),
      ...(p.crews !== undefined && p.crews !== null ? [[tr('popCrewsAvail'), num(p.crews)]] : []),
      ...(p.source ? [[tr('popSource'), esc(p.source)]] : []),
      [tr('popCrews'), num(crews.size)],
      [tr('popOnTime'), legs.length ? `${num(legs.filter((r) => r.on_time).length)} / ${num(legs.length)}` : '–'],
      [tr('popFirstDepart'), legs.length ? atHour(Math.min(...legs.map((r) => +r.depart_h))) : '–'],
    ],
    action: legs.length ? { label: tr('popShowCrews'), name: 'crews' } : undefined,
  });
}

export function crewPopup(p) {
  const ok = osnmaOk(p.osnma);
  return popupHtml({
    kind: `${tr('cCrew')} · ${tr('popJob')} ${num(p.seq)}`,
    title: `${p.crew} → ${p.mast_id}`,
    badge: provBadge('dispatch_effect'),
    big: { value: atHour(p.arrive_h), label: tr('popArrives') },
    rows: [
      [tr('popDepot'), esc(depotName(p.depot))],
      [tr('popBatteryUntil'), atHour(p.deadline_h)],
      [tr('popStatus'), p.on_time ? `${tr('onTime')} ✔` : `${tr('late')} ✖`],
      [tr('popLocation'), `<span title="${esc(p.osnma)}">${ok ? tr('popVerified') : tr('popUnverified')}</span>`],
    ],
    action: { label: tr('popShowCrews'), name: 'crews' },
  });
}

export function nodePopup(n) {
  return popupHtml({
    kind: tr('popNode'),
    title: n.node_id,
    badge: badge(n.simulated ? 'SIMULATED' : 'REAL'),
    big: { value: `${num(n.battery_pct)} %`, label: tr('popNodeBattery') },
    rows: [
      [tr('popMains'), n.mains ? tr('popMainsOn') : tr('popMainsOff')],
      [tr('cVillage'), n.village_name ? `${esc(n.village_name)}${n.village_id ? ` (${esc(n.village_id)})` : ''}` : '–'],
      [tr('popUpdated'), esc(n.ts_utc)],
    ],
    action: n.village_id ? { label: tr('popShowVillage'), name: 'village', arg: n.village_id } : undefined,
  });
}

const isNum = (v) => v !== null && v !== undefined && v !== '' && Number.isFinite(+v);
const isTrue = (v) => v === true || v === 'true' || v === 1;

/** Bar of the logit contributions (trees, wind, soil, terrain, line age, ESO forest list) of a segment. */
function contribBar(p) {
  const parts = [['c_forest', '#2B746E', 'cTrees'], ['c_gust', '#2F5DA8', 'cWind'], ['c_soil', '#9A6200', 'cSoil'],
    ['c_elev', '#8C8174', 'cTerrain'], ['c_age', '#7B5EA7', 'cAge'], ['c_eso', '#A8352A', 'cEso']]
    .filter(([k]) => isNum(p[k]));
  if (!parts.length) return '';
  const tot = parts.reduce((s, [k]) => s + Math.abs(+p[k]), 0) || 1;
  const seg = parts.map(([k, c, lbl]) => `<span title="${tr(lbl)}: ${num(+p[k], 2)}" style="display:inline-block;height:8px;`
    + `width:${(100 * Math.abs(+p[k]) / tot).toFixed(1)}%;background:${c};opacity:${+p[k] < 0 ? 0.35 : 1}"></span>`).join('');
  const key = parts.map(([k, c, lbl]) => `<span style="color:${c}">■</span> ${tr(lbl)} ${num(+p[k], 1)}`).join(' · ');
  return `<div class="contrib"><div class="sub">${tr('popWhy')}</div>`
    + `<div style="display:flex;width:100%;border-radius:3px;overflow:hidden">${seg}</div>`
    + `<div class="sub" style="font-size:11px">${key}</div></div>`;
}

export function linePopup(p) {
  const band = isNum(p.p_fail_p10) && isNum(p.p_fail_p90) ? [[tr('popBand'), `${pct(p.p_fail_p10)} – ${pct(p.p_fail_p90)}`]] : [];
  const flags = [isTrue(p.age_old) ? tr('cAge') : null, isTrue(p.eso_flag) ? tr('cEso') : null].filter(Boolean);
  return popupHtml({
    kind: tr('popLine'),
    title: `${tr('popSegment')} ${p.seg_id ?? ''}`.trim(),
    badge: provBadge('power_lines'),
    big: { value: pct(p.p_fail), label: tr('popFailChance') },
    rows: [
      ...band,
      [tr('popForest'), pct(p.forest)],
      [tr('popGust'), `${num(p.gust, 1)} m/s`],
      [tr('popVoltage'), esc(p.vclass) + (isTrue(p.class_inferred) ? ` (${tr('popInferred')})` : '')],
      ...(p.feeder_id ? [[tr('popFeeder'), esc(p.feeder_id)]] : []),
      ...(flags.length ? [[tr('popFlags'), flags.join(', ')]] : []),
    ],
    noteHtml: contribBar(p),
  });
}

export function blockedPopup(p) {
  const kind = p.kind || 'blocked';
  return popupHtml({
    kind: tr('lgBlocked'),
    title: tr('bk_' + kind),
    badge: provBadge(kind === 's1_candidate' ? 'road_blockage_s1' : 'road_blockage'),
    big: kind === 'forecast' ? { value: pct(p.p_block), label: tr('popBlockChance') }
      : { value: isTrue(p.blocked) ? tr('popClosed') : tr('popCheck'), label: tr('popRouting') },
    rows: [
      ...(isNum(p.cleared_by_h) ? [[tr('popCleared'), hours(p.cleared_by_h)]] : []),
      ...(p.reason ? [[tr('popReason'), esc(p.reason)]] : []),
      [tr('popNote'), tr('bkNote_' + kind)],
    ],
  });
}

export function osnmaPopup(p) {
  return popupHtml({
    kind: 'Galileo OSNMA',
    title: tr('osnma_' + p.osnma) === 'osnma_' + p.osnma ? p.osnma : tr('osnma_' + p.osnma),
    badge: badge(p.simulated ? 'SIMULATED' : 'REAL'),
    big: { value: num(p.n_auth_sats), label: tr('popAuthSats') },
    rows: [
      [tr('popTime'), esc(p.t_utc)],
      [tr('popSource'), esc(p.source || '–')],
    ],
  });
}

/** Rebuild the content of any open popup (after a language or hour change). */
export function refreshOpenPopups() {
  if (!state.map) return;
  state.map.eachLayer((l) => {
    if (l.isPopupOpen && l.isPopupOpen()) l.getPopup().update();
  });
}

/** Action buttons inside popups, delegated from the map container. */
export function wirePopupActions() {
  state.map.getContainer().addEventListener('click', (ev) => {
    const b = ev.target.closest('[data-pop-action]');
    if (!b) return;
    const arg = b.dataset.popArg;
    if (b.dataset.popAction === 'alert') {
      showAlert(arg);
      showTab('villages');
      document.getElementById('alert').scrollIntoView({ behavior: 'smooth', block: 'center' });
    } else if (b.dataset.popAction === 'crews') {
      showTab('crews');
      document.querySelector('.lower').scrollIntoView({ behavior: 'smooth', block: 'start' });
    } else if (b.dataset.popAction === 'zoom') {
      const [lat, lng] = arg.split(',').map(Number);
      state.map.setView([lat, lng], Math.max(state.map.getZoom(), 14));
    } else if (b.dataset.popAction === 'village') {
      zoomTo(arg);
    }
  });
}
