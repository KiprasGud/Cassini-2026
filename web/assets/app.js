/* 112 Blackout Forecaster - Web Command Center (WP09) */
const { getInitialLang, saveLang, tr: i18nTr, fmtNum: i18nFmtNum } = window.I18N_API;
const colorToken = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();

const normText = (s) => String(s || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
const h = (tag, attrs = {}, ...children) => {
  const el = document.createElement(tag);
  for (const [key, value] of Object.entries(attrs)) {
    if (key === 'className') el.className = value;
    else if (key === 'onclick') el.addEventListener('click', value);
    else el.setAttribute(key, value);
  }
  el.append(...children.filter((child) => child !== null && child !== undefined));
  return el;
};
const popup = (...lines) => h('div', {}, ...lines.flatMap((line, i) => i ? [h('br'), String(line ?? '')] : [String(line ?? '')]));
const escapeHtml = (value) => String(value ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
let villageOps = new Map();
let lastRank = [];

const OP_COLOR = {
  Telia: colorToken('--palette-7b5ea7'),
  'Bitė': colorToken('--palette-c9a227'),
  Bite: colorToken('--palette-c9a227'),
  Tele2: colorToken('--palette-2b746e'),
  unknown: colorToken('--palette-8c8174'),
};

const getJson = async (url) => {
  try {
    const r = await fetch(url, { cache: 'no-store' });
    return r.ok ? await r.json() : null;
  } catch {
    return null;
  }
};

/* ---------- map icons (see Figma "Map icons & Report") ---------- */
const MAST_SVG = '<svg viewBox="0 0 40 40" aria-hidden="true"><rect class="ring" x="2" y="2" width="36" height="36" rx="11"/>'
  + '<rect class="bg" x="5" y="5" width="30" height="30" rx="8"/>'
  + '<path class="glyph" d="M20 12 L14.5 29 M20 12 L25.5 29 M16.4 23 H23.6 M17.6 19 H22.4M13 8.5 A9 9 0 0 0 13 14 M27 8.5 A9 9 0 0 1 27 14"/>'
  + '<circle class="dotg" cx="20" cy="11" r="1.8"/><path class="slash" d="M9 31 L31 9"/></svg>';
const DEPOT_SVG = '<svg viewBox="0 0 44 52" aria-hidden="true"><path d="M22 50 C22 50 5 33 5 21 A17 17 0 0 1 39 21 C39 33 22 50 22 50Z" fill="var(--palette-ffffff)"/>'
  + '<path d="M22 46 C22 46 8 32 8 21 A14 14 0 0 1 36 21 C36 32 22 46 22 46Z" fill="var(--palette-b8472f)"/>'
  + '<path d="M22 10 C25 15 29 17 29 22 A7 7 0 0 1 15 22 C15 19 17 17 18.5 15.5 C19 18 20.5 18.5 21.5 18 C21.5 15 21 12.5 22 10Z" fill="var(--palette-ffffff)"/></svg>';
const CREW_SVG = (c) => `<svg viewBox="0 0 40 40" aria-hidden="true"><circle cx="20" cy="20" r="17" fill="var(--palette-ffffff)"/><circle cx="20" cy="20" r="14" fill="${c}"/>`
  + '<path d="M22.5 9 L14 22 H20 L18 31 L27 17.5 H21Z" fill="var(--palette-ffffff)"/></svg>';
const NODE_SVG = (c) => `<svg viewBox="0 0 40 40" aria-hidden="true"><path d="M20 3 L35 11.5 V28.5 L20 37 L5 28.5 V11.5Z" fill="var(--palette-ffffff)"/>`
  + `<path d="M20 6.5 L32 13.3 V26.7 L20 33.5 L8 26.7 V13.3Z" fill="${c}"/>`
  + '<rect x="12.5" y="15.5" width="13" height="9" rx="2" fill="none" stroke="var(--palette-ffffff)" stroke-width="1.8"/><rect x="26" y="18" width="2" height="4" rx="1" fill="var(--palette-ffffff)"/><rect x="14.5" y="17.5" width="5" height="5" rx="1" fill="var(--palette-ffffff)"/></svg>';
const svgIcon = (html, cls, w, h, anchorY) => L.divIcon({
  className: cls, html, iconSize: [w, h], iconAnchor: [w / 2, anchorY === undefined ? h / 2 : anchorY], popupAnchor: [0, -h / 2],
});
const villageSize = (pop) => Math.round(Math.max(10, Math.min(24, Math.sqrt(pop) * 0.6 + 6)));
const ramp = (p) => colorToken(p >= 0.75 ? '--risk-5' : p >= 0.5 ? '--risk-4' : p >= 0.25 ? '--risk-3' : p >= 0.05 ? '--risk-2' : '--risk-1');
const fmtH = (h) => (h === null || h === undefined || Number.isNaN(h)) ? '–' : `${(+h).toFixed(1)} ${tr('hourUnit')}`;
const pick = (o, k) => (state.planOn && o[k + '_plan'] !== undefined) ? o[k + '_plan'] : o[k];

function formatStormLocal(h) {
  const raw = D.meta && D.meta.storm_start_utc;
  const base = raw ? new Date(/(?:Z|[+-]\d\d:\d\d)$/i.test(raw) ? raw : raw + 'Z') : null;
  if (!base || Number.isNaN(base.getTime())) return `T+${h} ${tr('hourUnit')}`;
  const d = new Date(base.getTime() + h * 3600_000);
  try {
    return new Intl.DateTimeFormat(state.lang === 'lt' ? 'lt-LT' : 'en-GB', {
      day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit',
      timeZone: 'Europe/Vilnius', timeZoneName: 'short', hour12: false,
    }).format(d);
  } catch {
    return d.toISOString().slice(5, 16).replace('T', ' ');
  }
}

const map = L.map('map', { preferCanvas: true });
const canvasRenderer = L.canvas({ padding: 0.5 });
const prefersReducedMotion = () => window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
  attribution: '© OpenStreetMap contributors',
  maxZoom: 18,
}).addTo(map);

let D = {};
let layers = {};
let layerControl = null;
let legendControl = null;
const state = { t: 0, planOn: false, tab: 'villages', lang: getInitialLang(), playing: null, story: null, villageQuery: '', villageSort: 'priority', villageMinProb: 0.05, villageOp: '', selectedVillageId: null, playbackSpeed: 1 };
let liveTimer = null;
try {
  const savedTheme = localStorage.getItem('theme');
  if (savedTheme === 'dark' || savedTheme === 'light') document.documentElement.dataset.theme = savedTheme;
} catch { /* storage may be blocked */ }
document.getElementById('themeBtn').addEventListener('click', () => {
  const dark = document.documentElement.dataset.theme === 'dark'
    || (!document.documentElement.dataset.theme && window.matchMedia('(prefers-color-scheme: dark)').matches);
  document.documentElement.dataset.theme = dark ? 'light' : 'dark';
  try { localStorage.setItem('theme', document.documentElement.dataset.theme); } catch { /* storage may be blocked */ }
});

function saveTimelineHash() {
  const params = new URLSearchParams(location.hash.slice(1));
  params.set('t', String(state.t));
  params.set('plan', state.planOn ? '1' : '0');
  history.replaceState(null, '', `${location.pathname}${location.search}#${params}`);
}

function renderKeyMoments() {
  const people = D.meta.expected_people_without_112 || [];
  const peak = people.length ? people.indexOf(Math.max(...people)) : 0;
  const first = D.villages.features.reduce((best, f) => {
    const index = (f.properties.p_series || []).findIndex((p) => p > 0.5);
    return index < 0 ? best : Math.min(best, index);
  }, Infinity);
  const batteries = D.masts.features.map((f) => Number(f.properties.battery_h)).filter((h) => Number.isFinite(h) && h >= 0);
  const moments = [['kmOnset', 0], ['kmFirstSilent', first], ['kmPeak', peak], ['kmBattery', batteries.length ? Math.round(Math.min(...batteries)) : Infinity]];
  const container = document.getElementById('keyMoments');
  const marks = document.getElementById('timelineMarks');
  container.replaceChildren(); marks.replaceChildren();
  moments.filter(([, h]) => Number.isFinite(h) && h <= Number(document.getElementById('slider').max)).forEach(([key, h]) => {
    const button = document.createElement('button');
    button.type = 'button'; button.className = 'km-btn';
    button.textContent = `${tr(key)} · T+${h}`;
    button.addEventListener('click', () => { stopStory(); stopPlay(); setT(h); });
    container.appendChild(button);
    const mark = document.createElement('option'); mark.value = h; mark.label = tr(key); marks.appendChild(mark);
  });
}

function tr(key, vars) {
  return i18nTr(key, state.lang, vars);
}

function fmtNum(n) {
  return i18nFmtNum(n, state.lang);
}

function setText(id, key) {
  const el = document.getElementById(id);
  if (el) el.textContent = tr(key || id);
}

function applyLang() {
  document.documentElement.lang = state.lang;
  document.title = tr('title');
  setText('skipLink');
  setText('titleText', 'title');
  ['tagline', 'introEyebrow', 'introTitle', 'introLead', 'step1h', 'step1d', 'step2h', 'step3h', 'step2d', 'step3d',
    'mapTitle', 'mapSub', 'chartTitle', 'rankSub', 'dispSub', 'provSub', 'ewssQ', 'ewssA', 'osnmaQ', 'osnmaA',
    'hRank', 'hDisp', 'hAlert', 'hProv', 'emptyHint', 'tabVillages', 'tabCrews', 'tabData', 'kbdHint'].forEach((k) => setText(k));
  setText('lblPeople', 'peopleLbl'); setText('lblVill', 'villLbl'); setText('lblMasts', 'mastsLbl'); setText('lblCrews', 'crewsLbl');
  setText('hintPeople'); setText('hintVill'); setText('hintMasts'); setText('hintCrews');
  setText('planOff'); setText('planOn');
  setText('lblPlanToggle', 'planToggle');
  setText('introClose', 'introHide'); setText('introOpen', 'introShow');
  setText('reportBtn');
  document.getElementById('storyBtn').textContent = state.story ? tr('storyStop') : tr('storyBtn');
  document.getElementById('play').textContent = state.playing ? tr('pauseBtn') : tr('playBtn');
  document.getElementById('villageSearch').placeholder = tr('searchPlaceholder');
  const sortSel = document.getElementById('villageSort');
  if (sortSel) {
    [['priority', 'sortPriority'], ['probability', 'sortProb'], ['population', 'sortPop'], ['silent_h', 'sortSilentH']]
      .forEach(([v, k]) => { const o = sortSel.querySelector(`option[value="${v}"]`); if (o) o.textContent = tr(k); });
  }
  const probSel = document.getElementById('villageMinProb');
  if (probSel) {
    [['0', 'filterProbAll'], ['0.05', 'filterProb5'], ['0.25', 'filterProb25'], ['0.5', 'filterProb50']]
      .forEach(([v, k]) => { const o = probSel.querySelector(`option[value="${v}"]`); if (o) o.textContent = tr(k); });
  }
  const opSel = document.getElementById('villageOp');
  if (opSel && opSel.options.length) opSel.options[0].textContent = tr('filterOpAll');
  const langBtn = document.getElementById('langBtn');
  langBtn.textContent = state.lang === 'en' ? 'LT' : 'EN';
  langBtn.title = tr('langBtnTitle');
  const liveBtn = document.getElementById('liveNodesBtn');
  liveBtn.title = tr('liveNodesTitle');
  if (!liveTimer) liveBtn.textContent = tr('liveBtn');
  document.getElementById('timelineSvg').setAttribute('aria-label', tr('chartAria'));
  setText('chartTableCap', 'chartAria');
  setText('srThHour'); setText('srThNoPlan'); setText('srThPlan');
  document.getElementById('stepBack').setAttribute('aria-label', tr('stepBackAria'));
  document.getElementById('stepFwd').setAttribute('aria-label', tr('stepFwdAria'));
  document.getElementById('speedBtn').setAttribute('aria-label', tr('speedAria'));
  if (D.villages) renderKeyMoments();
  document.querySelector('#bottomnav [data-nav="map"]').textContent = tr('navMap');
  [['villages', 'tabVillages'], ['crews', 'tabCrews'], ['data', 'tabData']].forEach(([k, kk]) => {
    document.querySelector(`#bottomnav [data-nav="${k}"]`).textContent = tr(kk);
  });
  updateFooter();
  renderSpaceChips();
  renderLegend();
  if (D.meta) {
    const m = D.meta;
    document.getElementById('scenario').title = `${fmtNum(m.simulations)} ${tr('scenarioRuns')} · ${fmtNum(m.villages)} ${tr('scenarioVillages')}, ${fmtNum(m.masts)} ${tr('scenarioMasts')}`;
    buildLayerControl();
    renderPlanBox();
    renderProvenance();
    renderTimelineChart();
    renderDispatch();
    if (D.villages) setT(state.t);
    if (state.selectedVillageId) showAlert(state.selectedVillageId);
    else document.getElementById('alert').textContent = tr('alertPrompt');
  }
}

function updateFooter() {
  const hasOcid = D.masts && D.masts.features.some(
    (f) => ['opencellid', 'merged'].includes(String(f.properties.source || '').toLowerCase()),
  );
  document.getElementById('footerText').textContent =
    tr('footerBase') + (hasOcid ? ' ' + tr('footerOcid') : '');
}

function renderSpaceChips(nodesOverride = null) {
  const el = document.getElementById('spaceChips');
  if (!el || !D.meta) return;
  const prov = D.meta.provenance || {};
  const dotColor = {
    REAL: colorToken('--palette-2b746e'),
    PARTIAL: colorToken('--palette-9a6200'),
    INFERRED: colorToken('--palette-9a6200'),
    SIMULATED: colorToken('--palette-a8352a'),
  };
  const nodeList = nodesOverride || D.nodes;
  const chips = [
    ['Sentinel-1', prov.s1_change ? prov.s1_change.status : 'SIMULATED'],
    ['DEM', prov.dem ? prov.dem.status : 'SIMULATED'],
    ['GHSL', prov.population ? prov.population.status : 'SIMULATED'],
    ['OSNMA', prov.osnma ? prov.osnma.status : 'SIMULATED'],
    ['EWSS', prov.ewss_alerts ? prov.ewss_alerts.status : 'SIMULATED'],
  ];
  if (Array.isArray(nodeList) && nodeList.length) {
    const anyReal = nodeList.some((n) => !n.simulated);
    chips.push([`Nodes (${nodeList.length})`, anyReal ? 'REAL' : 'SIMULATED']);
  }
  el.replaceChildren(...chips.map(([lbl, st]) => {
    const dot = h('span', { className: 'chip-dot', 'aria-hidden': 'true' });
    dot.style.background = dotColor[st] || colorToken('--palette-8c8174');
    return h('span', { className: 'chip', title: `${lbl}: ${st}` }, dot, lbl);
  }));
}

function renderLegend() {
  if (!legendControl) return;
  const el = legendControl.getContainer();
  if (!el) return;
  const hasOps = D.masts && D.masts.features.some((f) => f.properties.operator && f.properties.operator !== 'unknown');
  const row = (color, label) => {
    const dot = h('span', { className: 'dot', 'aria-hidden': 'true' });
    dot.style.background = color;
    return h('div', {}, dot, label);
  };
  const children = [h('b', {}, tr('legendTitle')),
    ...[[0, '<5%'], [0.1, '5–25%'], [0.3, '25–50%'], [0.6, '50–75%'], [0.8, '>75%']].map(([p, label]) => row(ramp(p), label)),
    h('div', {}, tr('lgMast')), h('div', {}, tr('lgDepot')), h('div', {}, tr('lgCrew'))];
  if (hasOps) children.push(h('b', {}, tr('lgOperators')), ...['Telia', 'Bitė', 'Tele2'].map((op) => row(OP_COLOR[op], op)));
  children.push(h('div', {}, '┅ ', tr('lgBlocked')));
  el.replaceChildren(...children);
}

function renderTimelineChart() {
  const svg = document.getElementById('timelineSvg');
  if (!svg || !D.meta || !D.meta.expected_people_without_112) return;
  const noPlan = D.meta.expected_people_without_112;
  const withPlan = D.meta.expected_people_without_112_plan;
  const n = noPlan.length;
  const maxY = Math.max(10, ...noPlan, ...(withPlan || [0]));
  const W = 360;
  const H = 120;
  const padL = 6;
  const padR = 6;
  const padT = 8;
  const padB = 14;
  const cw = W - padL - padR;
  const ch = H - padT - padB;
  const xAt = (i) => padL + (i / Math.max(1, n - 1)) * cw;
  const yAt = (v) => padT + ch - (v / maxY) * ch;

  const ptsNo = noPlan.map((v, i) => `${xAt(i).toFixed(1)},${yAt(v).toFixed(1)}`).join(' ');
  const curX = xAt(state.t).toFixed(1);
  const curY = yAt(pick(D.meta, 'expected_people_without_112')[state.t] || 0).toFixed(1);
  const svgEl = (tag, attrs, text) => {
    const element = document.createElementNS('http://www.w3.org/2000/svg', tag);
    Object.entries(attrs).forEach(([key, value]) => element.setAttribute(key, value));
    if (text !== undefined) element.textContent = text;
    return element;
  };
  const parts = [svgEl('desc', {}, tr('chartDesc')),
    svgEl('polygon', { points: `${xAt(0)},${padT + ch} ${ptsNo} ${xAt(n - 1)},${padT + ch}`, fill: 'var(--bad-soft)' }),
    svgEl('polyline', { fill: 'none', stroke: 'var(--bad)', 'stroke-width': 2.5, points: ptsNo })];
  if (withPlan && withPlan.length === n) parts.push(svgEl('polyline', { fill: 'none', stroke: 'var(--good)', 'stroke-width': 2.5, points: withPlan.map((v, i) => `${xAt(i).toFixed(1)},${yAt(v).toFixed(1)}`).join(' ') }));
  parts.push(svgEl('line', { x1: curX, y1: padT, x2: curX, y2: padT + ch, stroke: 'var(--muted)', 'stroke-dasharray': '3 2' }),
    svgEl('circle', { cx: curX, cy: curY, r: 3.5, fill: state.planOn ? 'var(--good)' : 'var(--bad)', stroke: 'var(--card)' }),
    svgEl('text', { x: padL, y: H - 2, fill: 'var(--muted)', 'font-size': 10 }, 'T+0'),
    svgEl('text', { x: W / 2 - 12, y: H - 2, fill: 'var(--muted)', 'font-size': 10 }, `T+${Math.floor((n - 1) / 2)}`),
    svgEl('text', { x: W - 36, y: H - 2, fill: 'var(--muted)', 'font-size': 10 }, `T+${n - 1} ${tr('hourUnit')}`));
  svg.replaceChildren(...parts);

  const tbody = document.querySelector('#timelineTable tbody');
  if (tbody) {
    tbody.replaceChildren(...noPlan.map((v, i) => h('tr', {}, h('td', {}, `T+${i}`), h('td', {}, String(v)), h('td', {}, String(withPlan ? withPlan[i] : '–')))));
  }

  const legend = [h('span', {}, h('span', { className: 'chart-no-plan' }, '━'), ` ${tr('chartNoPlan')} (${fmtNum(Math.max(...noPlan))})`)];
  if (withPlan) legend.push(h('span', {}, h('span', { className: 'chart-plan' }, '━'), ` ${tr('chartPlan')} (${fmtNum(Math.max(...withPlan))})`));
  document.getElementById('chartLegend').replaceChildren(...legend);
}

function buildLayerControl() {
  if (!D.meta) return;
  if (layerControl) map.removeControl(layerControl);
  const overlays = {
    [tr('ovLines')]: layers.lines,
    [tr('ovMasts')]: layers.masts,
    [tr('ovVillages')]: layers.villages,
  };
  if (layers.routes) overlays[tr('ovRoutes')] = layers.routes;
  if (layers.blocked) overlays[tr('ovBlocked')] = layers.blocked;
  if (layers.s1) overlays[tr('ovS1')] = layers.s1;
  if (layers.depots) overlays[tr('ovDepots')] = layers.depots;
  if (layers.osnmaTrack) {
    const demo = D.osnmaTrack.features.some((f) => f.properties && f.properties.simulated);
    overlays[tr('osnmaTitle') + (demo ? tr('osnmaDemo') : '')] = layers.osnmaTrack;
  }
  if (layers.s1Pre && D.meta.s1_images) {
    const [d0, d1] = D.meta.s1_images.dates;
    overlays[`${tr('ovS1Pre')} (${escapeHtml(d0)})`] = layers.s1Pre;
    overlays[`${tr('ovS1Post')} (${escapeHtml(d1)})`] = layers.s1Post;
  }
  if (layers.nodes) overlays[tr('nodesTitle')] = layers.nodes;
  layerControl = L.control.layers(null, overlays, { collapsed: true }).addTo(map);
}

function renderProvenance() {
  if (!D.meta) return;
  const rows = Object.entries(D.meta.provenance || {}).map(([k, v]) => {
    const status = ['REAL', 'PARTIAL', 'INFERRED', 'SIMULATED'].includes(v.status) ? v.status : 'SIMULATED';
    return h('div', { className: 'prov-row' },
      h('span', {}, k.replace(/_/g, ' '), h('span', { className: 'sub' }, `${v.source || ''}${v.detail ? ' – ' + v.detail : ''}`)),
      h('span', { className: `badge ${status}` }, tr('st' + status)));
  });
  document.getElementById('prov').replaceChildren(...rows);
}

function renderPlanBox() {
  const m = D.meta;
  if (!m) return;
  if (m.expected_people_without_112_plan && m.peak_people_without_112) {
    const pb = document.getElementById('planBox');
    pb.style.display = 'block';
    pb.replaceChildren(h('div', { className: 'l' }, tr('planBoxTitle'), ' ', h('span', { className: 'badge INFERRED' }, tr('stINFERRED'))),
      h('div', {}, `${tr('planBoxPeak')}: `, h('b', {}, fmtNum(m.peak_people_without_112.no_plan)), ' → ', h('b', {}, fmtNum(m.peak_people_without_112.plan))),
      h('div', {}, h('b', {}, fmtNum(m.people_kept_connected ?? 0)), ` ${tr('planBoxKept')} · ${fmtNum(m.people_hours_avoided_0_36 ?? 0)} ${tr('planBoxSaved')}`));
  } else {
    document.getElementById('planToggle').disabled = true;
  }
}

function renderNodesLayer(nodesList) {
  if (layers.nodes) {
    if (layerControl) layerControl.removeLayer(layers.nodes);
    map.removeLayer(layers.nodes);
    layers.nodes = null;
  }
  if (!Array.isArray(nodesList) || !nodesList.length) return;
  const grp = L.layerGroup();
  for (const n of nodesList) {
    if (typeof n.lat !== 'number' || typeof n.lon !== 'number') continue;
    const color = n.mains ? colorToken('--palette-2b746e') : (n.battery_pct <= 25 ? colorToken('--palette-a8352a') : colorToken('--palette-d9824f'));
    const icon = svgIcon(NODE_SVG(color), 'node-icon', 28, 28);
    const marker = L.marker([n.lat, n.lon], { icon });
    marker.bindPopup(() => {
      return popup(`${tr('popNode')} ${n.node_id} · ${n.simulated ? tr('stSIMULATED') : tr('stLIVE')}`,
        n.village_name ? `${n.village_name} (${n.village_id || ''})` : '',
        `${tr('popMains')}: ${n.mains ? tr('popMainsOn') : tr('popMainsOff')}`,
        `${tr('popBattery')}: ${n.battery_pct}% · ${n.ts_utc}`);
    });
    marker.addTo(grp);
  }
  layers.nodes = grp.addTo(map);
  if (layerControl) layerControl.addOverlay(layers.nodes, tr('nodesTitle'));
}

let srTimer = null;
function announceStatus(villCount, peopleVal) {
  const el = document.getElementById('srLive');
  if (!el) return;
  const msg = tr('srStatus', {
    h: state.t,
    time: formatStormLocal(state.t),
    vill: villCount,
    people: fmtNum(peopleVal),
    plan: state.planOn ? tr('srPlanOn') : tr('srPlanOff'),
  });
  if (state.playing) {
    if (!srTimer) srTimer = setTimeout(() => {
      srTimer = null;
      announceStatus.last && (el.textContent = announceStatus.last);
    }, 1000);
    announceStatus.last = msg;
  } else {
    if (srTimer) clearTimeout(srTimer);
    srTimer = null;
    el.textContent = msg;
  }
}

function setT(nt) {
  const maxH = (D.meta && D.meta.hours) ? D.meta.hours.length - 1 : 36;
  state.t = Math.max(0, Math.min(maxH, nt));
  render();
}

function render() {
  saveTimelineHash();
  document.getElementById('planToggle').checked = state.planOn;
  renderTabs();
  const slider = document.getElementById('slider');
  slider.value = state.t;
  slider.setAttribute('aria-valuetext', tr('sliderValueText', { h: state.t, time: formatStormLocal(state.t) }));
  document.getElementById('tlabel').textContent = `T+${state.t} ${tr('hourUnit')} · ${formatStormLocal(state.t)}`;
  if (state.t > 0) hideEmptyHint();

  if (layers.villages) {
    layers.villages.eachLayer((l) => {
      const f = l.feature;
      const c = (state.planOn ? f._colorsPlan : f._colors)[state.t] || colorToken('--palette-f3e3c3');
      const hi = (state.planOn ? f._hiPlan : f._hi)[state.t] || false;
      const z = (state.planOn ? f._zPlan : f._z)[state.t] || 0;
      const el = l.getElement && l.getElement();
      if (el) {
        const probability = (pick(f.properties, 'p_series') || [])[state.t] || 0;
        const label = `${f.properties.name}: ${(probability * 100).toFixed(0)}%`;
        el.setAttribute('aria-label', label);
        el.setAttribute('title', label);
        if (c !== l._prevColor) {
          el.style.setProperty('--c', c);
          l._prevColor = c;
        }
        if (hi !== l._prevHi) {
          el.classList.toggle('hi', hi);
          l._prevHi = hi;
        }
      }
      if (z !== l._prevZ && l.setZIndexOffset) {
        l.setZIndexOffset(z);
        l._prevZ = z;
      }
    });
  }
  if (layers.masts) {
    layers.masts.eachLayer((l) => {
      const f = l.feature;
      const st = (state.planOn ? f._statePlan : f._state)[state.t] || 0;
      if (st === l._prevState) return;
      const el = l.getElement && l.getElement();
      if (el) {
        el.classList.toggle('down', st === 2);
        el.classList.toggle('batt', st === 1);
        l._prevState = st;
      }
    });
  }

  const peopleVal = pick(D.meta, 'expected_people_without_112')[state.t] ?? 0;
  document.getElementById('sPeople').textContent = fmtNum(peopleVal);
  document.getElementById('sPeopleCard').classList.toggle('critical', peopleVal >= 500);
  const vs = D.villages.features.map((f) => f.properties);
  const villCutCount = vs.filter((p) => (pick(p, 'p_series')[state.t] || 0) > 0.5).length;
  document.getElementById('sVill').textContent = villCutCount;
  announceStatus(villCutCount, peopleVal);
  document.getElementById('sMasts').textContent =
    `${Math.round(D.masts.features.reduce((a, f) => a + (pick(f.properties, 'p_down_series')[state.t] || 0), 0))} / ${D.masts.features.length}`;

  const q = normText(state.villageQuery.trim());
  const minP = q && state.villageMinProb <= 0.05 ? 0 : state.villageMinProb;
  const pool = vs.filter((p) => {
    if (q && !normText(p.name).includes(q)) return false;
    if (minP > 0 && p.p_silent_24h < minP) return false;
    if (state.villageOp && !(villageOps.get(p.village_id) || new Set()).has(state.villageOp)) return false;
    return true;
  });
  const cmp = {
    priority: (a, b) => b.priority - a.priority || b.population - a.population,
    probability: (a, b) => b.p_silent_24h - a.p_silent_24h || b.priority - a.priority,
    population: (a, b) => b.population - a.population || b.priority - a.priority,
    silent_h: (a, b) => b.expected_silent_h - a.expected_silent_h || b.priority - a.priority,
  }[state.villageSort] || ((a, b) => b.priority - a.priority);
  const rank = pool.sort(cmp).slice(0, 50);
  lastRank = rank;
  const matchIds = new Set(rank.map((p) => p.village_id));
  if (layers.villages) {
    layers.villages.eachLayer((l) => {
      const el = l.getElement && l.getElement();
      if (el) el.classList.toggle('match', Boolean((q || state.villageOp) && matchIds.has(l.feature.properties.village_id)));
    });
  }
  const rankEl = document.getElementById('rank');
  const rows = rank.map((p) => {
    const riskBar = h('span', { className: 'risk-bar', 'aria-hidden': 'true' });
    riskBar.style.background = ramp(p.p_silent_24h);
    const name = h('b', {}, String(p.name || ''));
    if (p.vulnerability > 1) name.append(h('span', { className: 'care' }, tr('careTag')));
    const when = p.median_silent_start_h == null ? '–' : `T+${Math.round(p.median_silent_start_h)} ${tr('hourUnit')}`;
    return h('button', { type: 'button', className: 'v-row', onclick: () => zoomTo(p.village_id) },
      riskBar, h('span', { className: 'v-main' }, name,
        h('span', { className: 'sub' }, `${fmtNum(p.population)} ${tr('people')} · ${p.n_masts_covering} ${tr('mastsNear')}`)),
      h('span', { className: 'v-when' }, h('b', {}, when),
        h('span', { className: 'sub' }, `${(p.p_silent_24h * 100).toFixed(0)}% · ${tr('cutOffAt')}`)));
  });
  rankEl.replaceChildren(...(rows.length ? rows : [h('div', { className: 'sub' }, tr('noMatches'))]));
  syncPlanUI();
  renderTimelineChart();
}

function syncPlanUI() {
  const on = state.planOn;
  document.getElementById('planOn').setAttribute('aria-pressed', String(on));
  document.getElementById('planOff').setAttribute('aria-pressed', String(!on));
}

function hideEmptyHint() {
  const h = document.getElementById('emptyHint');
  if (h) h.style.display = 'none';
}

function setPlan(on) {
  const chk = document.getElementById('planToggle');
  if (chk.disabled) return;
  state.planOn = on;
  hideEmptyHint();
  setT(state.t);
}

function renderDispatch() {
  const legs = D.routes ? D.routes.features.map((f) => f.properties) : [];
  const cards = legs.map((p) => {
    const bad = String(p.osnma || '').startsWith('FAILED');
    const pct = Math.max(4, Math.min(100, (p.arrive_h / Math.max(p.deadline_h, 0.1)) * 100));
    const bar = h('i'); bar.style.width = `${pct.toFixed(0)}%`;
    return h('div', { className: 'crew-card' },
      h('div', { className: 'crew-head' }, h('b', {}, String(p.crew || '')),
        h('span', { className: `badge ${bad ? 'SIMULATED' : 'REAL'}`, title: p.osnma || '' }, bad ? tr('unverified') : tr('verified'))),
      h('div', { className: 'muted' }, `→ ${p.mast_id} `, h('span', { className: 'sub' }, `(${p.operator})`)),
      h('div', { className: `crew-bar ${p.on_time ? '' : 'late'}` }, bar),
      h('div', { className: 'sub' }, `${tr('arrives')} T+${p.arrive_h} ${tr('hourUnit')} · ${tr('batteryEnds')} T+${p.deadline_h} ${tr('hourUnit')} · ${p.on_time ? tr('onTime') + ' ✔' : tr('late') + ' ✖'}`));
  });
  document.getElementById('disp').replaceChildren(...(cards.length ? cards : [h('div', { className: 'sub' }, tr('noDispatch'))]));
}

function showTab(name) {
  state.tab = name;
  render();
}

function renderTabs() {
  document.querySelectorAll('.lower .panel').forEach((p) => p.classList.toggle('on', p.dataset.panel === state.tab));
  document.querySelectorAll('#tabs button').forEach((b) => {
    const active = b.dataset.tab === state.tab;
    b.setAttribute('aria-selected', String(active));
    b.setAttribute('tabindex', active ? '0' : '-1');
  });
  document.querySelectorAll('#bottomnav button').forEach((b) => b.setAttribute('aria-current', String(b.dataset.nav === state.tab)));
}

function zoomTo(id) {
  layers.villages.eachLayer((l) => {
    if (l.feature.properties.village_id === id) {
      map.setView(l.getLatLng(), 12, { animate: !prefersReducedMotion() });
      l.openPopup();
    }
  });
  showAlert(id, true);
}

function showAlert(id, focusAlert = false) {
  state.selectedVillageId = id;
  const a = (D.alerts || []).find((x) => x.area && x.area.village_id === id);
  const el = document.getElementById('alert');
  if (!a) {
    el.textContent = tr('noAlert');
    if (focusAlert) el.focus();
    return;
  }
  const content = [
    h('div', { className: 'ewss-phone-head' },
      h('span', {}, h('span', { className: 'badge SIMULATED' }, tr('stSIMULATED').toUpperCase()), ' ', h('b', {}, 'EWSS'), ` · ${String(a.severity || '').toUpperCase()}`),
      h('span', { className: 'sub' }, `${String(a.onset_utc || '').slice(0, 16).replace('T', ' ')} UTC`)),
    h('p', { className: 'alert-lt' }, `🇱🇹 ${a.instruction_lt || ''}`),
    h('p', { className: 'sub alert-en' }, `🇬🇧 ${a.instruction_en || ''}`),
  ];
  if (a.camf_hex) content.push(h('div', { className: 'camf-box' }, h('b', {}, tr('alertCamfLabel')), ` ${a.camf_hex}`));
  content.push(h('p', { className: 'sub alert-sender' }, `${tr('alertSenderLabel')} ${a.sender || ''}`));
  el.replaceChildren(...content);
  if (focusAlert) el.focus();
}

function stopPlay() {
  if (state.playing) {
    clearInterval(state.playing);
    state.playing = null;
    document.getElementById('play').textContent = tr('playBtn');
  }
}

function stopStory() {
  if (state.story) {
    clearTimeout(state.story);
    state.story = null;
  }
  document.getElementById('storyBanner').classList.remove('show');
  document.getElementById('storyBtn').textContent = tr('storyBtn');
  document.getElementById('storyBtn').classList.remove('active');
}

function startStory() {
  if (!D.meta) return;
  stopPlay();
  if (state.story) {
    stopStory();
    return;
  }
  const noPlan = D.meta.expected_people_without_112 || [];
  let peakH = 0;
  for (let i = 1; i < noPlan.length; i += 1) {
    if (noPlan[i] > noPlan[peakH]) peakH = i;
  }
  const peakNo = D.meta.peak_people_without_112 ? D.meta.peak_people_without_112.no_plan : (noPlan[peakH] || 0);
  const peakPlan = D.meta.peak_people_without_112 ? D.meta.peak_people_without_112.plan : 0;
  const kept = D.meta.people_kept_connected ?? 0;

  const steps = [
    { h: 0, plan: false, delay: 2200, label: tr('story1Label'), text: `${D.meta.area}: ${tr('story1Text', { villages: fmtNum(D.meta.villages), masts: fmtNum(D.meta.masts) })}` },
    { h: Math.min(6, peakH), plan: false, delay: 2600, label: tr('story2Label'), text: tr('story2Text', { n: fmtNum(noPlan[Math.min(6, peakH)] || 0) }) },
    { h: peakH, plan: false, delay: 3000, label: tr('story3Label', { h: peakH }), text: tr('story3Text', { n: fmtNum(peakNo) }) },
    { h: peakH, plan: true, delay: 4500, label: tr('story4Label'), text: tr('story4Text', { no: fmtNum(peakNo), plan: fmtNum(peakPlan), kept: fmtNum(kept) }) },
  ];

  const banner = document.getElementById('storyBanner');
  document.getElementById('storyBtn').textContent = tr('storyStop');
  document.getElementById('storyBtn').classList.add('active');
  banner.classList.add('show');

  let idx = 0;
  const runStep = () => {
    if (idx >= steps.length) {
      state.story = null;
      document.getElementById('storyBtn').textContent = tr('storyBtn');
      document.getElementById('storyBtn').classList.remove('active');
      return;
    }
    const st = steps[idx];
    state.planOn = st.plan;
    document.getElementById('planToggle').checked = state.planOn;
    setT(st.h);
    document.getElementById('storyStep').textContent = st.label;
    document.getElementById('storyText').textContent = st.text;
    idx += 1;
    state.story = setTimeout(runStep, st.delay);
  };
  if (prefersReducedMotion()) {
    const st = steps[steps.length - 1];
    state.planOn = st.plan;
    document.getElementById('planToggle').checked = state.planOn;
    setT(st.h);
    document.getElementById('storyStep').textContent = st.label;
    document.getElementById('storyText').textContent = st.text;
    document.getElementById('storyBtn').textContent = tr('storyBtn');
    document.getElementById('storyBtn').classList.remove('active');
    return;
  }
  runStep();
}

function toggleLiveNodes() {
  const btn = document.getElementById('liveNodesBtn');
  if (liveTimer) {
    clearInterval(liveTimer);
    liveTimer = null;
    btn.classList.remove('active');
    btn.textContent = tr('liveBtn');
    return;
  }
  btn.classList.add('active');
  const poll = async () => {
    const live = await getJson('http://127.0.0.1:8080/nodes');
    if (Array.isArray(live)) {
      renderNodesLayer(live);
      renderSpaceChips(live);
      btn.textContent = `${tr('liveBtn')} (${live.length})`;
    } else {
      btn.textContent = `${tr('liveBtn')} (${tr('offline')})`;
    }
  };
  poll();
  liveTimer = setInterval(poll, 2500);
}

(async () => {
  [D.meta, D.villages, D.masts, D.lines, D.routes, D.depots, D.blocked, D.s1, D.alerts, D.osnmaTrack, D.nodes] = await Promise.all([
    'meta.json',
    'villages.geojson',
    'masts.geojson',
    'lines.geojson',
    'routes.geojson',
    'depots.geojson',
    'blocked_roads.geojson',
    's1_change.geojson',
    'alerts.json',
    'osnma_track.geojson',
    'nodes.json',
  ].map((f) => getJson('data/' + f)));

  if (!D.meta || !D.villages || !D.masts) {
    document.getElementById('scenario').textContent = tr('noData');
    return;
  }

  for (const fc of [D.villages, D.masts]) {
    for (const f of fc.features) {
      for (const k of ['p_series', 'p_down_series', 'p_series_plan', 'p_down_series_plan']) {
        if (typeof f.properties[k] === 'string') f.properties[k] = JSON.parse(f.properties[k]);
      }
    }
  }
  for (const f of D.villages.features) {
    const ps = f.properties.p_series || [];
    const pp = f.properties.p_series_plan || ps;
    f._colors = ps.map(ramp);
    f._colorsPlan = pp.map(ramp);
    f._hi = ps.map((p) => p >= 0.5);
    f._hiPlan = pp.map((p) => p >= 0.5);
    f._z = ps.map((p) => Math.round(p * 1000));
    f._zPlan = pp.map((p) => Math.round(p * 1000));
  }
  const mastState = (p) => (p > 0.5 ? 2 : p > 0.1 ? 1 : 0);
  for (const f of D.masts.features) {
    const ps = f.properties.p_down_series || [];
    const pp = f.properties.p_down_series_plan || ps;
    f._state = ps.map(mastState);
    f._statePlan = pp.map(mastState);
  }

  const m = D.meta;
  document.getElementById('scenario').textContent =
    `${m.area} · ${m.storm}`;
  document.getElementById('scenario').title = `${m.simulations} Monte Carlo runs · ${m.villages} villages, ${m.masts} masts`;
  const [w, s, e, n] = m.bbox;
  map.fitBounds([[s, w], [n, e]]);

  if (D.lines) {
    layers.lines = L.geoJSON(D.lines, {
      renderer: canvasRenderer,
      style: (f) => ({
        color: f.properties.p_fail > 0.3 ? colorToken('--palette-a8352a') : f.properties.p_fail > 0.1 ? colorToken('--palette-d9824f') : colorToken('--palette-a89d8f'),
        weight: f.properties.p_fail > 0.1 ? 2.5 : 1.2,
        opacity: 0.85,
      }),
      onEachFeature: (f, l) => l.bindPopup(() => popup(tr('popLineTitle'), `P(fail) ${(f.properties.p_fail * 100).toFixed(0)}%`, `${tr('popForest')} ${(f.properties.forest * 100).toFixed(0)}% · ${tr('popGust')} ${f.properties.gust} m/s`, `${tr('popClass')} ${f.properties.vclass}`)),
    }).addTo(map);
  }

  if (D.blocked) {
    layers.blocked = L.geoJSON(D.blocked, { renderer: canvasRenderer, style: { color: colorToken('--palette-6b3fa0'), weight: 3, dashArray: '4 4' } }).addTo(map);
  }

  if (D.s1) {
    layers.s1 = L.geoJSON(D.s1, {
      renderer: canvasRenderer,
      pointToLayer: (f, ll) => L.circleMarker(ll, { renderer: canvasRenderer, radius: 1.8, color: colorToken('--palette-6b3fa0'), weight: 0, fillOpacity: 0.65 }),
    });
  }

  layers.masts = L.geoJSON(D.masts, {
    pointToLayer: (f, ll) => {
      const op = f.properties.operator;
      const opDot = op && op !== 'unknown' ? `<i class="op" style="background:${OP_COLOR[op] || OP_COLOR.unknown}"></i>` : '';
      return L.marker(ll, { icon: svgIcon(MAST_SVG + opDot, 'mast-icon', 28, 28) });
    },
    onEachFeature: (f, l) => l.bindPopup(() => {
      const p = f.properties;
      return popup(`${tr('popMast')} ${p.mast_id} (${p.operator})`, `${tr('popGridLoss')} ${(p.p_grid_loss * 100).toFixed(0)}% · ${tr('popBatterySim', { h: p.battery_h })}`, `${tr('popMedianOff')} ${fmtH(p.deadline_h)} · ${tr('popOffNow')} ${((pick(p, 'p_down_series')[state.t] || 0) * 100).toFixed(0)}%`);
    }),
  }).addTo(map);
  layers.masts.on('add', () => setTimeout(() => setT(state.t), 0));

  layers.villages = L.geoJSON(D.villages, {
    pointToLayer: (f, ll) => {
      const sz = villageSize(f.properties.population);
      const box = sz + 14; // room for the high-risk halo
      return L.marker(ll, { icon: svgIcon(`<span class="vdot" style="width:${sz}px;height:${sz}px"></span>`, 'village-icon', box, box) });
    },
    onEachFeature: (f, l) => {
      l.on('click', () => showAlert(f.properties.village_id, true));
      l.bindTooltip(() => h('span', {}, `${f.properties.name}: ${(((pick(f.properties, 'p_series') || [])[state.t] || 0) * 100).toFixed(0)}%`));
      l.bindPopup(() => {
        const p = f.properties;
        return popup(`${p.name} (${p.place})`, `${fmtNum(p.population)} ${tr('people')} · ${p.n_masts_covering} ${tr('popMastsCover')}`,
          p.baseline_no_coverage ? tr('popNoCovBaseline') : '',
          `${tr('popNo112Now')} ${((pick(p, 'p_series')[state.t] || 0) * 100).toFixed(0)}% · ${tr('popWithin24')} ${(pick(p, 'p_silent_24h') * 100).toFixed(0)}%${state.planOn ? ' ' + tr('popWithPlan') : ''}`,
          `${tr('popMedianSilentFrom')} ${fmtH(p.median_silent_start_h)} · ${tr('popExpectedSilent', { h: p.expected_silent_h })}`);
      });
    },
  }).addTo(map);
  layers.villages.on('add', () => setTimeout(() => setT(state.t), 0));
  try { map.fitBounds(layers.villages.getBounds().pad(0.08)); } catch { /* keep bbox view */ }

  if (D.routes) {
    const routeLines = L.geoJSON(D.routes, {
      style: (f) => ({
        color: String(f.properties.osnma || '').startsWith('FAILED') ? colorToken('--palette-9a6200') : colorToken('--palette-2b746e'),
        weight: 3,
        opacity: 0.9,
        dashArray: f.properties.on_time ? null : '6 6',
      }),
      onEachFeature: (f, l) => l.bindPopup(() => popup(`${f.properties.crew} ${tr('popJob')} ${f.properties.seq} → ${f.properties.mast_id}`, `${tr('arrives')} T+${f.properties.arrive_h} ${tr('hourUnit')} · ${tr('popDeadline')} T+${f.properties.deadline_h} ${tr('hourUnit')} ${f.properties.on_time ? '✔' : '✖ ' + tr('late')}`, `OSNMA: ${f.properties.osnma}`)),
    });
    const stops = D.routes.features.filter((f) => f.geometry && f.geometry.coordinates && f.geometry.coordinates.length).map((f) => {
      const cs = f.geometry.type === 'MultiLineString' ? f.geometry.coordinates[f.geometry.coordinates.length - 1] : f.geometry.coordinates;
      const [lon, lat] = cs[cs.length - 1];
      const bad = String(f.properties.osnma || '').startsWith('FAILED');
      return L.marker([lat, lon], { icon: svgIcon(CREW_SVG(bad ? colorToken('--palette-9a6200') : colorToken('--palette-2b746e')), 'crew-icon', 26, 26) })
        .bindTooltip(h('span', {}, `${f.properties.crew} → ${f.properties.mast_id}`));
    });
    layers.routes = L.featureGroup([routeLines, ...stops]).addTo(map);
  }

  if (D.depots) {
    layers.depots = L.geoJSON(D.depots, {
      pointToLayer: (f, ll) => L.marker(ll, { icon: svgIcon(DEPOT_SVG, 'depot-icon', 30, 36, 34) }),
      onEachFeature: (f, l) => l.bindTooltip(h('span', {}, String(f.properties.name || ''))),
    }).addTo(map);
  }

  if (D.osnmaTrack && Array.isArray(D.osnmaTrack.features) && D.osnmaTrack.features.length) {
    layers.osnmaTrack = L.geoJSON(D.osnmaTrack, {
      pointToLayer: (f, ll) => {
        const st = f.properties.osnma;
        const c = st === 'AUTHENTICATED' ? colorToken('--palette-2b746e') : st === 'FAILED' ? colorToken('--palette-a8352a') : colorToken('--palette-8c8174');
        return L.circleMarker(ll, { radius: 4, color: colorToken('--palette-ffffff'), weight: 1.5, fillColor: c, fillOpacity: 0.95 });
      },
      onEachFeature: (f, l) => {
        l.bindPopup(() => {
          const p = f.properties;
          return popup(`Galileo OSNMA · ${tr(p.simulated ? 'stSIMULATED' : 'stREAL')}`, `${tr('popOsnmaStatus')}: ${p.osnma} (${p.n_auth_sats} ${tr('popSats')})`, p.t_utc, p.source || '');
        });
      },
    }).addTo(map);
  }

  if (m.s1_images) {
    const b = m.s1_images.bounds;
    layers.s1Pre = L.imageOverlay('data/' + m.s1_images.pre, b, { opacity: 0.8 });
    layers.s1Post = L.imageOverlay('data/' + m.s1_images.post, b, { opacity: 0.8 });
  }
  buildLayerControl();

  if (D.nodes) renderNodesLayer(D.nodes);

  legendControl = L.control({ position: 'bottomleft' });
  legendControl.onAdd = () => L.DomUtil.create('div', 'legend');
  legendControl.addTo(map);

  renderProvenance();

  const legs = D.routes ? D.routes.features.map((f) => f.properties) : [];
  renderDispatch();
  document.getElementById('sCrews').textContent = legs.length ? `${legs.filter((p) => p.on_time).length}/${legs.length}` : '–';

  renderPlanBox();

  const slider = document.getElementById('slider');
  slider.max = String((m.hours ? m.hours.length : 37) - 1);
  document.getElementById('planOff').addEventListener('click', () => setPlan(false));
  document.getElementById('planOn').addEventListener('click', () => setPlan(true));
  document.getElementById('planToggle').addEventListener('change', (ev) => {
    state.planOn = ev.target.checked;
    setT(state.t);
  });
  document.getElementById('stepBack').addEventListener('click', () => { stopStory(); stopPlay(); setT(state.t - 1); });
  document.getElementById('stepFwd').addEventListener('click', () => { stopStory(); stopPlay(); setT(state.t + 1); });
  document.getElementById('speedBtn').addEventListener('click', (ev) => {
    state.playbackSpeed = state.playbackSpeed === 1 ? 2 : state.playbackSpeed === 2 ? 4 : 1;
    ev.currentTarget.textContent = `${state.playbackSpeed}×`;
    if (state.playing) { stopPlay(); document.getElementById('play').click(); }
  });
  renderKeyMoments();
  const tabBtns = [...document.querySelectorAll('#tabs button')];
  tabBtns.forEach((b) => b.addEventListener('click', () => showTab(b.dataset.tab)));
  document.getElementById('tabs').addEventListener('keydown', (ev) => {
    const idx = tabBtns.indexOf(document.activeElement);
    if (idx < 0) return;
    let next = -1;
    if (ev.key === 'ArrowRight') next = (idx + 1) % tabBtns.length;
    else if (ev.key === 'ArrowLeft') next = (idx - 1 + tabBtns.length) % tabBtns.length;
    else if (ev.key === 'Home') next = 0;
    else if (ev.key === 'End') next = tabBtns.length - 1;
    if (next >= 0) {
      ev.preventDefault();
      showTab(tabBtns[next].dataset.tab);
      tabBtns[next].focus();
    }
  });
  document.querySelectorAll('#bottomnav button').forEach((b) => b.addEventListener('click', () => {
    const k = b.dataset.nav;
    const beh = prefersReducedMotion() ? 'auto' : 'smooth';
    if (k === 'map') { window.scrollTo({ top: 0, behavior: beh }); document.querySelectorAll('#bottomnav button').forEach((x) => x.setAttribute('aria-current', String(x === b))); return; }
    showTab(k);
    document.querySelector('.lower').scrollIntoView({ behavior: beh, block: 'start' });
  }));
  const introEl = document.getElementById('intro');
  const introWrap = introEl.parentElement;
  const setIntro = (show) => {
    introWrap.hidden = !show;
    document.getElementById('introOpen').hidden = show;
    try { localStorage.setItem('introHidden', show ? '0' : '1'); } catch { /* storage may be blocked */ }
  };
  document.getElementById('introClose').addEventListener('click', () => setIntro(false));
  document.getElementById('introOpen').addEventListener('click', () => setIntro(true));
  let hidden = false;
  try { hidden = localStorage.getItem('introHidden') === '1'; } catch { /* ignore */ }
  setIntro(!hidden);
  window.addEventListener('resize', () => map.invalidateSize());
  let sliderRaf = null;
  let pendingT = null;
  slider.addEventListener('input', (ev) => {
    stopStory();
    pendingT = +ev.target.value;
    if (sliderRaf) return;
    sliderRaf = requestAnimationFrame(() => {
      sliderRaf = null;
      if (pendingT !== null) setT(pendingT);
    });
  });
  document.getElementById('play').addEventListener('click', () => {
    stopStory();
    if (state.playing) {
      stopPlay();
      return;
    }
    document.getElementById('play').textContent = tr('pauseBtn');
    hideEmptyHint();
    state.playing = setInterval(() => {
      const maxH = (D.meta.hours ? D.meta.hours.length : 37) - 1;
      setT((state.t + 1) % (maxH + 1));
    }, 450 / state.playbackSpeed);
  });
  document.getElementById('storyBtn').addEventListener('click', startStory);
  document.getElementById('storyClose').addEventListener('click', stopStory);
  document.getElementById('liveNodesBtn').addEventListener('click', toggleLiveNodes);
  document.getElementById('langBtn').addEventListener('click', () => {
    state.lang = state.lang === 'en' ? 'lt' : 'en';
    saveLang(state.lang);
    applyLang();
  });
  const opsSet = new Set();
  for (const vf of D.villages.features) {
    const [vlon, vlat] = vf.geometry.coordinates;
    const vll = L.latLng(vlat, vlon);
    const s = new Set();
    for (const mf of D.masts.features) {
      const op = mf.properties.operator;
      if (!op || op === 'unknown') continue;
      const [mlon, mlat] = mf.geometry.coordinates;
      if (vll.distanceTo([mlat, mlon]) <= (mf.properties.coverage_m || 5000)) {
        s.add(op);
        opsSet.add(op);
      }
    }
    villageOps.set(vf.properties.village_id, s);
  }
  const opSel = document.getElementById('villageOp');
  if (opSel && opsSet.size) {
    opSel.hidden = false;
    for (const op of [...opsSet].sort()) {
      const opt = document.createElement('option');
      opt.value = op;
      opt.textContent = op;
      opSel.appendChild(opt);
    }
  }

  document.getElementById('villageSearch').addEventListener('input', (ev) => {
    state.villageQuery = ev.target.value;
    setT(state.t);
  });
  document.getElementById('villageSearch').addEventListener('keydown', (ev) => {
    if (ev.key === 'Enter' && lastRank.length) {
      ev.preventDefault();
      zoomTo(lastRank[0].village_id);
    }
  });
  document.getElementById('villageSort').addEventListener('change', (ev) => {
    state.villageSort = ev.target.value;
    setT(state.t);
  });
  document.getElementById('villageMinProb').addEventListener('change', (ev) => {
    state.villageMinProb = Number(ev.target.value) || 0;
    setT(state.t);
  });
  document.getElementById('villageOp').addEventListener('change', (ev) => {
    state.villageOp = ev.target.value;
    setT(state.t);
  });

  document.getElementById('timelineSvg').addEventListener('click', (ev) => {
    const rect = ev.currentTarget.getBoundingClientRect();
    const frac = Math.max(0, Math.min(1, (ev.clientX - rect.left) / rect.width));
    const maxH = (D.meta.hours ? D.meta.hours.length : 37) - 1;
    stopStory();
    setT(Math.round(frac * maxH));
  });

  document.addEventListener('keydown', (ev) => {
    if (ev.key === 'Escape') {
      map.closePopup();
      stopStory();
      if (!introWrap.hidden) setIntro(false);
      return;
    }
    if (['INPUT', 'TEXTAREA', 'SELECT', 'BUTTON', 'A'].includes(ev.target.tagName) || ev.target.isContentEditable) return;
    if (ev.code === 'Space') { ev.preventDefault(); document.getElementById('play').click(); }
    if (ev.code === 'ArrowRight') { stopStory(); setT(state.t + 1); }
    if (ev.code === 'ArrowLeft') { stopStory(); setT(state.t - 1); }
    if (ev.key === 'p' || ev.key === 'P') {
      const chk = document.getElementById('planToggle');
      if (!chk.disabled) setPlan(!chk.checked);
    }
    if (ev.key === 's' || ev.key === 'S') startStory();
  });

  const initialHash = new URLSearchParams(location.hash.slice(1));
  const initialTime = Number(initialHash.get('t'));
  state.planOn = initialHash.get('plan') === '1' && !document.getElementById('planToggle').disabled;
  document.getElementById('planToggle').checked = state.planOn;
  applyLang();
  setT(Number.isFinite(initialTime) ? Math.round(initialTime) : 0);
  requestAnimationFrame(() => map.invalidateSize());
})();
