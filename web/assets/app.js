/* 112 Blackout Forecaster - Web Command Center (WP09) */
const { getInitialLang, saveLang, tr: i18nTr, fmtNum: i18nFmtNum } = window.I18N_API;

const normText = (s) => String(s || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
let villageQuery = '';
let villageSort = 'priority';
let villageMinProb = 0.05;
let villageOp = '';
let villageOps = new Map();
let lastRank = [];

const OP_COLOR = {
  Telia: '#7B5EA7',
  'Bitė': '#C9A227',
  Bite: '#C9A227',
  Tele2: '#2B746E',
  unknown: '#8C8174',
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
const DEPOT_SVG = '<svg viewBox="0 0 44 52" aria-hidden="true"><path d="M22 50 C22 50 5 33 5 21 A17 17 0 0 1 39 21 C39 33 22 50 22 50Z" fill="#FFFFFF"/>'
  + '<path d="M22 46 C22 46 8 32 8 21 A14 14 0 0 1 36 21 C36 32 22 46 22 46Z" fill="#B8472F"/>'
  + '<path d="M22 10 C25 15 29 17 29 22 A7 7 0 0 1 15 22 C15 19 17 17 18.5 15.5 C19 18 20.5 18.5 21.5 18 C21.5 15 21 12.5 22 10Z" fill="#FFFFFF"/></svg>';
const CREW_SVG = (c) => `<svg viewBox="0 0 40 40" aria-hidden="true"><circle cx="20" cy="20" r="17" fill="#FFFFFF"/><circle cx="20" cy="20" r="14" fill="${c}"/>`
  + '<path d="M22.5 9 L14 22 H20 L18 31 L27 17.5 H21Z" fill="#FFFFFF"/></svg>';
const NODE_SVG = (c) => `<svg viewBox="0 0 40 40" aria-hidden="true"><path d="M20 3 L35 11.5 V28.5 L20 37 L5 28.5 V11.5Z" fill="#FFFFFF"/>`
  + `<path d="M20 6.5 L32 13.3 V26.7 L20 33.5 L8 26.7 V13.3Z" fill="${c}"/>`
  + '<rect x="12.5" y="15.5" width="13" height="9" rx="2" fill="none" stroke="#FFFFFF" stroke-width="1.8"/><rect x="26" y="18" width="2" height="4" rx="1" fill="#FFFFFF"/><rect x="14.5" y="17.5" width="5" height="5" rx="1" fill="#FFFFFF"/></svg>';
const svgIcon = (html, cls, w, h, anchorY) => L.divIcon({
  className: cls, html, iconSize: [w, h], iconAnchor: [w / 2, anchorY === undefined ? h / 2 : anchorY], popupAnchor: [0, -h / 2],
});
const villageSize = (pop) => Math.round(Math.max(10, Math.min(24, Math.sqrt(pop) * 0.6 + 6)));

const ramp = (p) => (
  p >= 0.75 ? '#7E2A20'
    : p >= 0.5 ? '#B8472F'
      : p >= 0.25 ? '#D9824F'
        : p >= 0.05 ? '#EBC27E'
          : '#F3E3C3'
);
const fmtH = (h) => (h === null || h === undefined || Number.isNaN(h)) ? '–' : `${(+h).toFixed(1)} ${tr('hourUnit')}`;
const pick = (o, k) => (usePlan && o[k + '_plan'] !== undefined) ? o[k + '_plan'] : o[k];

const map = L.map('map', { preferCanvas: true });
const canvasRenderer = L.canvas({ padding: 0.5 });
L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
  attribution: '© OpenStreetMap contributors',
  maxZoom: 18,
}).addTo(map);

let D = {};
let layers = {};
let layerControl = null;
let legendControl = null;
let t = 0;
let playTimer = null;
let storyTimer = null;
let liveTimer = null;
let usePlan = false;
let lang = getInitialLang();
let selectedVillageId = null;

function tr(key, vars) {
  return i18nTr(key, lang, vars);
}

function fmtNum(n) {
  return i18nFmtNum(n, lang);
}

function setText(id, key) {
  const el = document.getElementById(id);
  if (el) el.textContent = tr(key || id);
}

function applyLang() {
  document.documentElement.lang = lang;
  document.title = tr('title');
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
  document.getElementById('storyBtn').textContent = storyTimer ? tr('storyStop') : tr('storyBtn');
  document.getElementById('play').textContent = playTimer ? tr('pauseBtn') : tr('playBtn');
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
  langBtn.textContent = lang === 'en' ? 'LT' : 'EN';
  langBtn.title = tr('langBtnTitle');
  const liveBtn = document.getElementById('liveNodesBtn');
  liveBtn.title = tr('liveNodesTitle');
  if (!liveTimer) liveBtn.textContent = tr('liveBtn');
  document.getElementById('timelineSvg').setAttribute('aria-label', tr('chartAria'));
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
    if (D.villages) setT(t);
    if (selectedVillageId) showAlert(selectedVillageId);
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
    REAL: '#2B746E',
    PARTIAL: '#9A6200',
    INFERRED: '#9A6200',
    SIMULATED: '#A8352A',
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
  el.innerHTML = chips.map(([lbl, st]) => (
    `<span class="chip" title="${lbl}: ${st}"><span class="chip-dot" style="background:${dotColor[st] || '#8C8174'}"></span>${lbl}</span>`
  )).join('');
}

function renderLegend() {
  if (!legendControl) return;
  const el = legendControl.getContainer();
  if (!el) return;
  const hasOps = D.masts && D.masts.features.some((f) => f.properties.operator && f.properties.operator !== 'unknown');
  const opHtml = hasOps
    ? `<br><b>${tr('lgOperators')}</b><br>`
      + ['Telia', 'Bitė', 'Tele2'].map((op) => `<span class="dot" style="background:${OP_COLOR[op]}"></span>${op}`).join(' · ')
    : '';
  const ic = (svg, w) => `<span class="lg-ic" style="width:${w}px">${svg}</span>`;
  el.innerHTML =
    `<b>${tr('legendTitle')}</b><br>`
    + [[0, '<5%'], [0.1, '5–25%'], [0.3, '25–50%'], [0.6, '50–75%'], [0.8, '>75%']]
      .map(([p, s]) => `<span class="dot" style="background:${ramp(p)}"></span>${s}`).join('<br>')
    + `<br>${ic(MAST_SVG.replace('<svg', '<svg class="lg-mast"'), 16)}${tr('lgMast')}`
    + `<br>${ic(DEPOT_SVG, 14)}${tr('lgDepot')}`
    + `<br>${ic(CREW_SVG('#2B746E'), 16)}${tr('lgCrew')}`
    + opHtml
    + `<br><span style="color:#6B3FA0">┅</span> ${tr('lgBlocked')}`;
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
  let areaHtml = `<polygon points="${xAt(0).toFixed(1)},${(padT + ch).toFixed(1)} ${ptsNo} ${xAt(n - 1).toFixed(1)},${(padT + ch).toFixed(1)}" fill="#F6DAD6" />`;
  let planHtml = '';
  if (withPlan && withPlan.length === n) {
    const ptsPlan = withPlan.map((v, i) => `${xAt(i).toFixed(1)},${yAt(v).toFixed(1)}`).join(' ');
    planHtml = `<polyline fill="none" stroke="#2B746E" stroke-width="2.5" points="${ptsPlan}" />`;
  }
  const curX = xAt(t).toFixed(1);
  const curY = yAt(pick(D.meta, 'expected_people_without_112')[t] || 0).toFixed(1);

  svg.innerHTML =
    areaHtml
    + `<polyline fill="none" stroke="#A8352A" stroke-width="2.5" points="${ptsNo}" />`
    + planHtml
    + `<line x1="${curX}" y1="${padT}" x2="${curX}" y2="${padT + ch}" stroke="#6E645A" stroke-width="1" stroke-dasharray="3 2" />`
    + `<circle cx="${curX}" cy="${curY}" r="3.5" fill="${usePlan ? '#2B746E' : '#A8352A'}" stroke="#FFFFFF" stroke-width="1.5" />`
    + `<text x="${padL}" y="${H - 2}" fill="#6E645A" font-size="10">T+0</text>`
    + `<text x="${(W / 2 - 12).toFixed(0)}" y="${H - 2}" fill="#6E645A" font-size="10">T+18</text>`
    + `<text x="${(W - 36).toFixed(0)}" y="${H - 2}" fill="#6E645A" font-size="10">T+${n - 1} ${tr('hourUnit')}</text>`;

  document.getElementById('chartLegend').innerHTML =
    `<span><span style="color:#A8352A">━</span> ${tr('chartNoPlan')} (${fmtNum(Math.max(...noPlan))})</span>`
    + (withPlan ? `<span><span style="color:#2B746E">━</span> ${tr('chartPlan')} (${fmtNum(Math.max(...withPlan))})</span>` : '');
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
    overlays[`${tr('ovS1Pre')} (${d0})`] = layers.s1Pre;
    overlays[`${tr('ovS1Post')} (${d1})`] = layers.s1Post;
  }
  if (layers.nodes) overlays[tr('nodesTitle')] = layers.nodes;
  layerControl = L.control.layers(null, overlays, { collapsed: true }).addTo(map);
}

function renderProvenance() {
  if (!D.meta) return;
  document.getElementById('prov').innerHTML = Object.entries(D.meta.provenance || {}).map(([k, v]) => (
    `<div class="prov-row"><span>${k.replace(/_/g, ' ')}<span class="sub">${v.source}${v.detail ? ' – ' + v.detail : ''}</span></span>`
    + `<span class="badge ${v.status}">${tr('st' + v.status)}</span></div>`
  )).join('');
}

function renderPlanBox() {
  const m = D.meta;
  if (!m) return;
  if (m.expected_people_without_112_plan && m.peak_people_without_112) {
    const pb = document.getElementById('planBox');
    pb.style.display = 'block';
    pb.innerHTML =
      `<div class="l">${tr('planBoxTitle')} <span class="badge INFERRED">${tr('stINFERRED')}</span></div>`
      + `<div>${tr('planBoxPeak')}: <b>${fmtNum(m.peak_people_without_112.no_plan)}</b> → <b>${fmtNum(m.peak_people_without_112.plan)}</b></div>`
      + `<div><b>${fmtNum(m.people_kept_connected ?? 0)}</b> ${tr('planBoxKept')} · ${fmtNum(m.people_hours_avoided_0_36 ?? 0)} ${tr('planBoxSaved')}</div>`;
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
    const color = n.mains ? '#2B746E' : (n.battery_pct <= 25 ? '#A8352A' : '#D9824F');
    const icon = svgIcon(`<span title="${n.node_id}">${NODE_SVG(color)}</span>`, 'node-icon', 28, 28);
    const marker = L.marker([n.lat, n.lon], { icon });
    marker.bindPopup(() => {
      const badge = n.simulated
        ? `<span class="badge SIMULATED">${tr('stSIMULATED').toUpperCase()}</span>`
        : `<span class="badge REAL">${tr('stLIVE')}</span>`;
      return `<b>${tr('popNode')} ${n.node_id}</b> ${badge}<br>`
        + (n.village_name ? `${n.village_name} (${n.village_id || ''})<br>` : '')
        + `${tr('popMains')}: <b>${n.mains ? tr('popMainsOn') : tr('popMainsOff')}</b><br>`
        + `${tr('popBattery')}: <b>${n.battery_pct}%</b> · ${n.ts_utc}`;
    });
    marker.addTo(grp);
  }
  layers.nodes = grp.addTo(map);
  if (layerControl) layerControl.addOverlay(layers.nodes, tr('nodesTitle'));
}

function setT(nt) {
  const maxH = (D.meta && D.meta.hours) ? D.meta.hours.length - 1 : 36;
  t = Math.max(0, Math.min(maxH, nt));
  document.getElementById('slider').value = t;
  document.getElementById('tlabel').textContent = `T+${t} ${tr('hourUnit')}`;
  if (t > 0) hideEmptyHint();

  if (layers.villages) {
    layers.villages.eachLayer((l) => {
      const f = l.feature;
      const c = (usePlan ? f._colorsPlan : f._colors)[t] || '#F3E3C3';
      const hi = (usePlan ? f._hiPlan : f._hi)[t] || false;
      const z = (usePlan ? f._zPlan : f._z)[t] || 0;
      const el = l.getElement && l.getElement();
      if (el) {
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
      const st = (usePlan ? f._statePlan : f._state)[t] || 0;
      if (st === l._prevState) return;
      const el = l.getElement && l.getElement();
      if (el) {
        el.classList.toggle('down', st === 2);
        el.classList.toggle('batt', st === 1);
        l._prevState = st;
      }
    });
  }

  const peopleVal = pick(D.meta, 'expected_people_without_112')[t] ?? 0;
  document.getElementById('sPeople').textContent = fmtNum(peopleVal);
  document.getElementById('sPeopleCard').classList.toggle('critical', peopleVal >= 500);
  const vs = D.villages.features.map((f) => f.properties);
  document.getElementById('sVill').textContent = vs.filter((p) => (pick(p, 'p_series')[t] || 0) > 0.5).length;
  document.getElementById('sMasts').textContent =
    `${Math.round(D.masts.features.reduce((a, f) => a + (pick(f.properties, 'p_down_series')[t] || 0), 0))} / ${D.masts.features.length}`;

  const q = normText(villageQuery.trim());
  const minP = q && villageMinProb <= 0.05 ? 0 : villageMinProb;
  const pool = vs.filter((p) => {
    if (q && !normText(p.name).includes(q)) return false;
    if (minP > 0 && p.p_silent_24h < minP) return false;
    if (villageOp && !(villageOps.get(p.village_id) || new Set()).has(villageOp)) return false;
    return true;
  });
  const cmp = {
    priority: (a, b) => b.priority - a.priority || b.population - a.population,
    probability: (a, b) => b.p_silent_24h - a.p_silent_24h || b.priority - a.priority,
    population: (a, b) => b.population - a.population || b.priority - a.priority,
    silent_h: (a, b) => b.expected_silent_h - a.expected_silent_h || b.priority - a.priority,
  }[villageSort] || ((a, b) => b.priority - a.priority);
  const rank = pool.sort(cmp).slice(0, 50);
  lastRank = rank;
  const matchIds = new Set(rank.map((p) => p.village_id));
  if (layers.villages) {
    layers.villages.eachLayer((l) => {
      const el = l.getElement && l.getElement();
      if (el) el.classList.toggle('match', Boolean((q || villageOp) && matchIds.has(l.feature.properties.village_id)));
    });
  }
  document.getElementById('rank').innerHTML = rank.map((p) => (
    `<button type="button" class="v-row" data-id="${p.village_id}">
      <span class="risk-bar" style="background:${ramp(p.p_silent_24h)}"></span>
      <span class="v-main"><b>${p.name}${p.vulnerability > 1 ? `<span class="care">${tr('careTag')}</span>` : ''}</b>
        <span class="sub">${fmtNum(p.population)} ${tr('people')} · ${p.n_masts_covering} ${tr('mastsNear')}</span></span>
      <span class="v-when"><b style="color:${p.p_silent_24h >= 0.5 ? '#A8352A' : 'inherit'}">${p.median_silent_start_h === null || p.median_silent_start_h === undefined ? '–' : 'T+' + Math.round(p.median_silent_start_h) + ' ' + tr('hourUnit')}</b>
        <span class="sub">${(p.p_silent_24h * 100).toFixed(0)}% · ${tr('cutOffAt')}</span></span>
    </button>`
  )).join('') || `<div class="sub">${tr('noMatches')}</div>`;
  document.querySelectorAll('#rank .v-row').forEach((row) => {
    row.onclick = () => zoomTo(row.dataset.id);
  });
  syncPlanUI();
  renderTimelineChart();
}

function syncPlanUI() {
  const on = document.getElementById('planToggle').checked;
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
  chk.checked = on;
  usePlan = on;
  hideEmptyHint();
  setT(t);
}

function renderDispatch() {
  const legs = D.routes ? D.routes.features.map((f) => f.properties) : [];
  document.getElementById('disp').innerHTML = legs.map((p) => {
    const bad = String(p.osnma || '').startsWith('FAILED');
    const pct = Math.max(4, Math.min(100, (p.arrive_h / Math.max(p.deadline_h, 0.1)) * 100));
    return `<div class="crew-card">
      <div class="crew-head"><b>${p.crew}</b>
        <span class="badge ${bad ? 'SIMULATED' : 'REAL'}" title="${p.osnma}">${bad ? tr('unverified') : tr('verified')}</span></div>
      <div class="muted">→ ${p.mast_id} <span class="sub">(${p.operator})</span></div>
      <div class="crew-bar ${p.on_time ? '' : 'late'}"><i style="width:${pct.toFixed(0)}%"></i></div>
      <div class="sub">${tr('arrives')} T+${p.arrive_h} ${tr('hourUnit')} · ${tr('batteryEnds')} T+${p.deadline_h} ${tr('hourUnit')} · ${p.on_time ? tr('onTime') + ' ✔' : tr('late') + ' ✖'}</div>
    </div>`;
  }).join('') || `<div class="sub">${tr('noDispatch')}</div>`;
}

function showTab(name) {
  document.querySelectorAll('.lower .panel').forEach((p) => p.classList.toggle('on', p.dataset.panel === name));
  document.querySelectorAll('#tabs button').forEach((b) => b.setAttribute('aria-selected', String(b.dataset.tab === name)));
  document.querySelectorAll('#bottomnav button').forEach((b) => b.setAttribute('aria-current', String(b.dataset.nav === name)));
}

function zoomTo(id) {
  layers.villages.eachLayer((l) => {
    if (l.feature.properties.village_id === id) {
      map.setView(l.getLatLng(), 12);
      l.openPopup();
    }
  });
  showAlert(id);
}

function showAlert(id) {
  selectedVillageId = id;
  const a = (D.alerts || []).find((x) => x.area && x.area.village_id === id);
  const el = document.getElementById('alert');
  if (!a) {
    el.textContent = tr('noAlert');
    return;
  }
  const camfHtml = a.camf_hex
    ? `<div class="camf-box"><b>${tr('alertCamfLabel')}</b> ${a.camf_hex}</div>`
    : '';
  el.innerHTML =
    `<div class="ewss-phone-head"><span><span class="badge SIMULATED">${tr('stSIMULATED').toUpperCase()}</span> <b>EWSS</b> · ${a.severity.toUpperCase()}</span>`
    + `<span class="sub">${String(a.onset_utc || '').slice(0, 16).replace('T', ' ')} UTC</span></div>`
    + `<p style="margin:6px 0 4px">🇱🇹 ${a.instruction_lt}</p>`
    + `<p style="margin:0" class="sub">🇬🇧 ${a.instruction_en}</p>`
    + camfHtml
    + `<p class="sub" style="margin:6px 0 0">${tr('alertSenderLabel')} ${a.sender}</p>`;
}

function stopPlay() {
  if (playTimer) {
    clearInterval(playTimer);
    playTimer = null;
    document.getElementById('play').textContent = tr('playBtn');
  }
}

function stopStory() {
  if (storyTimer) {
    clearTimeout(storyTimer);
    storyTimer = null;
  }
  document.getElementById('storyBanner').classList.remove('show');
  document.getElementById('storyBtn').textContent = tr('storyBtn');
  document.getElementById('storyBtn').classList.remove('active');
}

function startStory() {
  if (!D.meta) return;
  stopPlay();
  if (storyTimer) {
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
      storyTimer = null;
      document.getElementById('storyBtn').textContent = tr('storyBtn');
      document.getElementById('storyBtn').classList.remove('active');
      return;
    }
    const st = steps[idx];
    usePlan = st.plan;
    document.getElementById('planToggle').checked = usePlan;
    setT(st.h);
    document.getElementById('storyStep').textContent = st.label;
    document.getElementById('storyText').textContent = st.text;
    idx += 1;
    storyTimer = setTimeout(runStep, st.delay);
  };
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
        color: f.properties.p_fail > 0.3 ? '#A8352A' : f.properties.p_fail > 0.1 ? '#D9824F' : '#A89D8F',
        weight: f.properties.p_fail > 0.1 ? 2.5 : 1.2,
        opacity: 0.85,
      }),
      onEachFeature: (f, l) => l.bindPopup(() => (
        `<b>${tr('popLineTitle')}</b><br>P(fail) ${(f.properties.p_fail * 100).toFixed(0)}%<br>`
        + `${tr('popForest')} ${(f.properties.forest * 100).toFixed(0)}% · ${tr('popGust')} ${f.properties.gust} m/s<br>${tr('popClass')} ${f.properties.vclass}`
      )),
    }).addTo(map);
  }

  if (D.blocked) {
    layers.blocked = L.geoJSON(D.blocked, { renderer: canvasRenderer, style: { color: '#6B3FA0', weight: 3, dashArray: '4 4' } }).addTo(map);
  }

  if (D.s1) {
    layers.s1 = L.geoJSON(D.s1, {
      renderer: canvasRenderer,
      pointToLayer: (f, ll) => L.circleMarker(ll, { renderer: canvasRenderer, radius: 1.8, color: '#6B3FA0', weight: 0, fillOpacity: 0.65 }),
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
      return `<b>${tr('popMast')} ${p.mast_id}</b> (${p.operator})<br>`
        + `${tr('popGridLoss')} ${(p.p_grid_loss * 100).toFixed(0)}% · ${tr('popBatterySim', { h: p.battery_h })}<br>`
        + `${tr('popMedianOff')} ${fmtH(p.deadline_h)} · ${tr('popOffNow')} ${((pick(p, 'p_down_series')[t] || 0) * 100).toFixed(0)}%`;
    }),
  }).addTo(map);
  layers.masts.on('add', () => setTimeout(() => setT(t), 0));

  layers.villages = L.geoJSON(D.villages, {
    pointToLayer: (f, ll) => {
      const sz = villageSize(f.properties.population);
      const box = sz + 14; // room for the high-risk halo
      return L.marker(ll, { icon: svgIcon(`<span class="vdot" style="width:${sz}px;height:${sz}px"></span>`, 'village-icon', box, box) });
    },
    onEachFeature: (f, l) => {
      l.on('click', () => showAlert(f.properties.village_id));
      l.bindPopup(() => {
        const p = f.properties;
        return `<b>${p.name}</b> (${p.place})<br>${fmtNum(p.population)} ${tr('people')} · ${p.n_masts_covering} ${tr('popMastsCover')}<br>`
          + `${p.baseline_no_coverage ? `<b>${tr('popNoCovBaseline')}</b><br>` : ''}`
          + `${tr('popNo112Now')} ${((pick(p, 'p_series')[t] || 0) * 100).toFixed(0)}% · ${tr('popWithin24')} ${(pick(p, 'p_silent_24h') * 100).toFixed(0)}%${usePlan ? ' ' + tr('popWithPlan') : ''}<br>`
          + `${tr('popMedianSilentFrom')} ${fmtH(p.median_silent_start_h)} · ${tr('popExpectedSilent', { h: p.expected_silent_h })}`;
      });
    },
  }).addTo(map);
  layers.villages.on('add', () => setTimeout(() => setT(t), 0));
  try { map.fitBounds(layers.villages.getBounds().pad(0.08)); } catch { /* keep bbox view */ }

  if (D.routes) {
    const routeLines = L.geoJSON(D.routes, {
      style: (f) => ({
        color: String(f.properties.osnma || '').startsWith('FAILED') ? '#9A6200' : '#2B746E',
        weight: 3,
        opacity: 0.9,
        dashArray: f.properties.on_time ? null : '6 6',
      }),
      onEachFeature: (f, l) => l.bindPopup(() => (
        `<b>${f.properties.crew}</b> ${tr('popJob')} ${f.properties.seq} → ${f.properties.mast_id}<br>`
        + `${tr('arrives')} T+${f.properties.arrive_h} ${tr('hourUnit')} · ${tr('popDeadline')} T+${f.properties.deadline_h} ${tr('hourUnit')} ${f.properties.on_time ? '✔' : '✖ ' + tr('late')}<br>`
        + `OSNMA: ${f.properties.osnma}`
      )),
    });
    const stops = D.routes.features.filter((f) => f.geometry && f.geometry.coordinates && f.geometry.coordinates.length).map((f) => {
      const cs = f.geometry.type === 'MultiLineString' ? f.geometry.coordinates[f.geometry.coordinates.length - 1] : f.geometry.coordinates;
      const [lon, lat] = cs[cs.length - 1];
      const bad = String(f.properties.osnma || '').startsWith('FAILED');
      return L.marker([lat, lon], { icon: svgIcon(CREW_SVG(bad ? '#9A6200' : '#2B746E'), 'crew-icon', 26, 26) })
        .bindTooltip(`${f.properties.crew} → ${f.properties.mast_id}`);
    });
    layers.routes = L.featureGroup([routeLines, ...stops]).addTo(map);
  }

  if (D.depots) {
    layers.depots = L.geoJSON(D.depots, {
      pointToLayer: (f, ll) => L.marker(ll, { icon: svgIcon(DEPOT_SVG, 'depot-icon', 30, 36, 34) }),
      onEachFeature: (f, l) => l.bindTooltip(f.properties.name),
    }).addTo(map);
  }

  if (D.osnmaTrack && Array.isArray(D.osnmaTrack.features) && D.osnmaTrack.features.length) {
    layers.osnmaTrack = L.geoJSON(D.osnmaTrack, {
      pointToLayer: (f, ll) => {
        const st = f.properties.osnma;
        const c = st === 'AUTHENTICATED' ? '#2B746E' : st === 'FAILED' ? '#A8352A' : '#8C8174';
        return L.circleMarker(ll, { radius: 4, color: '#FFFFFF', weight: 1.5, fillColor: c, fillOpacity: 0.95 });
      },
      onEachFeature: (f, l) => {
        l.bindPopup(() => {
          const p = f.properties;
          const tag = p.simulated
            ? `<span class="badge SIMULATED">${tr('stSIMULATED').toUpperCase()}</span>`
            : `<span class="badge REAL">${tr('stREAL').toUpperCase()}</span>`;
          return `<b>Galileo OSNMA</b> ${tag}<br>${tr('popOsnmaStatus')}: <b>${p.osnma}</b> (${p.n_auth_sats} ${tr('popSats')})<br>${p.t_utc}<br>${p.source || ''}`;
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
    usePlan = ev.target.checked;
    setT(t);
  });
  document.querySelectorAll('#tabs button').forEach((b) => b.addEventListener('click', () => showTab(b.dataset.tab)));
  document.querySelectorAll('#bottomnav button').forEach((b) => b.addEventListener('click', () => {
    const k = b.dataset.nav;
    if (k === 'map') { window.scrollTo({ top: 0, behavior: 'smooth' }); document.querySelectorAll('#bottomnav button').forEach((x) => x.setAttribute('aria-current', String(x === b))); return; }
    showTab(k);
    document.querySelector('.lower').scrollIntoView({ behavior: 'smooth', block: 'start' });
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
    if (playTimer) {
      stopPlay();
      return;
    }
    document.getElementById('play').textContent = tr('pauseBtn');
    hideEmptyHint();
    playTimer = setInterval(() => {
      const maxH = (D.meta.hours ? D.meta.hours.length : 37) - 1;
      setT((t + 1) % (maxH + 1));
    }, 450);
  });
  document.getElementById('storyBtn').addEventListener('click', startStory);
  document.getElementById('storyClose').addEventListener('click', stopStory);
  document.getElementById('liveNodesBtn').addEventListener('click', toggleLiveNodes);
  document.getElementById('langBtn').addEventListener('click', () => {
    lang = lang === 'en' ? 'lt' : 'en';
    saveLang(lang);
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
    villageQuery = ev.target.value;
    setT(t);
  });
  document.getElementById('villageSearch').addEventListener('keydown', (ev) => {
    if (ev.key === 'Enter' && lastRank.length) {
      ev.preventDefault();
      zoomTo(lastRank[0].village_id);
    }
  });
  document.getElementById('villageSort').addEventListener('change', (ev) => {
    villageSort = ev.target.value;
    setT(t);
  });
  document.getElementById('villageMinProb').addEventListener('change', (ev) => {
    villageMinProb = Number(ev.target.value) || 0;
    setT(t);
  });
  document.getElementById('villageOp').addEventListener('change', (ev) => {
    villageOp = ev.target.value;
    setT(t);
  });

  document.getElementById('timelineSvg').addEventListener('click', (ev) => {
    const rect = ev.currentTarget.getBoundingClientRect();
    const frac = Math.max(0, Math.min(1, (ev.clientX - rect.left) / rect.width));
    const maxH = (D.meta.hours ? D.meta.hours.length : 37) - 1;
    stopStory();
    setT(Math.round(frac * maxH));
  });

  document.addEventListener('keydown', (ev) => {
    if (['INPUT', 'TEXTAREA'].includes(ev.target.tagName)) return;
    if (ev.code === 'Space') { ev.preventDefault(); document.getElementById('play').click(); }
    if (ev.code === 'ArrowRight') { stopStory(); setT(t + 1); }
    if (ev.code === 'ArrowLeft') { stopStory(); setT(t - 1); }
    if (ev.key === 'p' || ev.key === 'P') {
      const chk = document.getElementById('planToggle');
      if (!chk.disabled) setPlan(!chk.checked);
    }
    if (ev.key === 's' || ev.key === 'S') startStory();
  });

  applyLang();
  setT(0);
  requestAnimationFrame(() => map.invalidateSize());
})();
