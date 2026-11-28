/* 112 Blackout Forecaster - Web Command Center (WP09) */
const I18N = {
  en: {
    title: '112 Blackout Forecaster',
    peopleLbl: 'people expected without 112',
    villLbl: 'villages >50% likely silent',
    mastsLbl: 'masts expected off air',
    crewsLbl: 'crew jobs on time',
    planToggle: 'Apply dispatch plan (generators arrive)',
    storyBtn: '▶ Story mode',
    storyStop: '■ Stop story',
    liveBtn: 'Live nodes',
    reportBtn: 'Printable report',
    chartNoPlan: 'No plan',
    chartPlan: 'With plan',
    hRank: 'Villages going silent first',
    hDisp: 'Dispatch plan (generators / comms kits)',
    hAlert: 'Last-mile warning (Galileo EWSS)',
    hProv: 'Data provenance',
    cVillage: 'Village',
    cPeople: 'People',
    cSilentIn: 'Silent in',
    cCrew: 'Crew',
    cMast: 'Mast',
    cArrive: 'Arrive',
    cDeadline: 'Deadline',
    alertPrompt: 'Click a village to preview its Galileo EWSS warning.',
    noAlert: 'No warning needed for this village (P(24 h) below 50%).',
    noDispatch: 'No dispatch (no depots or no at-risk masts)',
    footerBase: 'Map data © OpenStreetMap contributors (ODbL). Contains modified Copernicus Sentinel data (2026) and Copernicus DEM; GHSL population © European Commission, JRC. Weather observations: LHMT (meteo.lt, CC BY-SA 4.0). Galileo OSNMA verification with OSNMAlib (EUPL-1.2).',
    footerOcid: 'Cell tower locations derived from OpenCelliD (CC BY-SA).',
    nodesTitle: 'Village resilience nodes',
    osnmaTitle: 'Galileo OSNMA track',
    osnmaDemo: ' (simulated demo route)',
    legendTitle: 'P(village has no 112)',
    searchPlaceholder: 'Filter villages (e.g. Merkine, Marcinkonys)…',
  },
  lt: {
    title: '112 Ryšio Nutrūkimų Prognozė',
    peopleLbl: 'gyventojų be 112 ryšio',
    villLbl: 'gyvenviečių >50% be ryšio',
    mastsLbl: 'bokštų be ryšio',
    crewsLbl: 'ekipažų atvyko laiku',
    planToggle: 'Taikyti generatorių planą',
    storyBtn: '▶ Istorijos režimas',
    storyStop: '■ Stabdytojas',
    liveBtn: 'Gyvi mazgai',
    reportBtn: 'Spausdinti ataskaitą',
    chartNoPlan: 'Be plano',
    chartPlan: 'Su planu',
    hRank: 'Pirmosios ryšį prarandančios gyvenvietės',
    hDisp: 'Ekipažų dispečerinė (generatoriai)',
    hAlert: 'Galileo EWSS įspėjimas gyventojams',
    hProv: 'Duomenų kilmė',
    cVillage: 'Gyvenvietė',
    cPeople: 'Gyv.',
    cSilentIn: 'Dings po',
    cCrew: 'Ekipažas',
    cMast: 'Bokštas',
    cArrive: 'Atvyksta',
    cDeadline: 'Riba',
    alertPrompt: 'Paspauskite gyvenvietę, kad peržiūrėtumėte EWSS įspėjimą.',
    noAlert: 'Šiai gyvenvietei įspėjimas nereikalingas (P(24 val.) < 50 %).',
    noDispatch: 'Ekipažų maršrutų nėra',
    footerBase: 'Žemėlapis © OpenStreetMap bendruomenė (ODbL). Naudojami modifikuoti Copernicus Sentinel (2026) ir Copernicus DEM duomenys; GHSL gyventojai © Europos Komisija, JRC. Orų stebėjimai: LHMT (meteo.lt, CC BY-SA 4.0). Galileo OSNMA tikrinimas su OSNMAlib (EUPL-1.2).',
    footerOcid: 'Bokštų duomenys iš OpenCelliD (CC BY-SA).',
    nodesTitle: 'Kaimų atsparumo mazgai',
    osnmaTitle: 'Galileo OSNMA trasa',
    osnmaDemo: ' (imituotas demonstracinis maršrutas)',
    legendTitle: 'P(kaimas be 112)',
    searchPlaceholder: 'Ieškoti gyvenvietės (pvz. Merkinė, Žiūrai)…',
  },
};

const normText = (s) => String(s || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
let villageQuery = '';

const OP_COLOR = {
  Telia: '#a855f7',
  'Bitė': '#22c55e',
  Bite: '#22c55e',
  Tele2: '#38bdf8',
  unknown: '#94a3b8',
};

const getJson = async (url) => {
  try {
    const r = await fetch(url, { cache: 'no-store' });
    return r.ok ? await r.json() : null;
  } catch {
    return null;
  }
};

const ramp = (p) => (
  p >= 0.75 ? '#e5484d'
    : p >= 0.5 ? '#f2703b'
      : p >= 0.25 ? '#f2a93b'
        : p >= 0.05 ? '#c9d46b'
          : '#2fbf71'
);
const fmtH = (h) => (h === null || h === undefined || Number.isNaN(h)) ? '–' : `${(+h).toFixed(1)} h`;
const pick = (o, k) => (usePlan && o[k + '_plan'] !== undefined) ? o[k + '_plan'] : o[k];

const map = L.map('map', { preferCanvas: true });
L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
  attribution: '© OpenStreetMap contributors',
  maxZoom: 18,
  className: 'dark-tiles',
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
let lang = 'en';
let selectedVillageId = null;

function tr(key) {
  return (I18N[lang] || I18N.en)[key] || I18N.en[key] || key;
}

function applyLang() {
  document.documentElement.lang = lang;
  document.getElementById('titleText').textContent = tr('title');
  document.getElementById('lblPeople').textContent = tr('peopleLbl');
  document.getElementById('lblVill').textContent = tr('villLbl');
  document.getElementById('lblMasts').textContent = tr('mastsLbl');
  document.getElementById('lblCrews').textContent = tr('crewsLbl');
  document.getElementById('lblPlanToggle').textContent = tr('planToggle');
  document.getElementById('storyBtn').textContent = storyTimer ? tr('storyStop') : tr('storyBtn');
  document.getElementById('reportBtn').textContent = tr('reportBtn');
  document.getElementById('hRank').textContent = tr('hRank');
  document.getElementById('hDisp').textContent = tr('hDisp');
  document.getElementById('hAlert').textContent = tr('hAlert');
  document.getElementById('hProv').textContent = tr('hProv');
  document.getElementById('cVillage').textContent = tr('cVillage');
  document.getElementById('cPeople').textContent = tr('cPeople');
  document.getElementById('cSilentIn').textContent = tr('cSilentIn');
  document.getElementById('cCrew').textContent = tr('cCrew');
  document.getElementById('cMast').textContent = tr('cMast');
  document.getElementById('cArrive').textContent = tr('cArrive');
  document.getElementById('cDeadline').textContent = tr('cDeadline');
  document.getElementById('villageSearch').placeholder = tr('searchPlaceholder');
  document.getElementById('langBtn').textContent = lang === 'en' ? 'LT' : 'EN';
  updateFooter();
  renderSpaceChips();
  renderLegend();
  if (D.meta) {
    renderTimelineChart();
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
    REAL: '#2fbf71',
    PARTIAL: '#f2a93b',
    INFERRED: '#4ea1ff',
    SIMULATED: '#e5484d',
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
    `<span class="chip" title="${lbl}: ${st}"><span class="chip-dot" style="background:${dotColor[st] || '#94a3b8'}"></span>${lbl}</span>`
  )).join('');
}

function renderLegend() {
  if (!legendControl) return;
  const el = legendControl.getContainer();
  if (!el) return;
  const hasOps = D.masts && D.masts.features.some((f) => f.properties.operator && f.properties.operator !== 'unknown');
  const opHtml = hasOps
    ? `<br><b>Operators</b><br>`
      + ['Telia', 'Bitė', 'Tele2'].map((op) => `<span class="dot" style="background:${OP_COLOR[op]}"></span>${op}`).join(' · ')
    : '';
  el.innerHTML =
    `<b>${tr('legendTitle')}</b><br>`
    + [[0, '<5%'], [0.1, '5–25%'], [0.3, '25–50%'], [0.6, '50–75%'], [0.8, '>75%']]
      .map(([p, s]) => `<span class="dot" style="background:${ramp(p)}"></span>${s}`).join('<br>')
    + opHtml
    + `<br><span style="color:#4ea1ff">━</span> crew route · <span style="color:#f2a93b">━</span> OSNMA alert`
    + `<br><span style="color:#ff4fd8">┅</span> blocked road`;
}

function renderTimelineChart() {
  const svg = document.getElementById('timelineSvg');
  if (!svg || !D.meta || !D.meta.expected_people_without_112) return;
  const noPlan = D.meta.expected_people_without_112;
  const withPlan = D.meta.expected_people_without_112_plan;
  const n = noPlan.length;
  const maxY = Math.max(10, ...noPlan, ...(withPlan || [0]));
  const W = 360;
  const H = 86;
  const padL = 6;
  const padR = 6;
  const padT = 8;
  const padB = 14;
  const cw = W - padL - padR;
  const ch = H - padT - padB;
  const xAt = (i) => padL + (i / Math.max(1, n - 1)) * cw;
  const yAt = (v) => padT + ch - (v / maxY) * ch;

  const ptsNo = noPlan.map((v, i) => `${xAt(i).toFixed(1)},${yAt(v).toFixed(1)}`).join(' ');
  let areaHtml = `<polygon points="${xAt(0).toFixed(1)},${(padT + ch).toFixed(1)} ${ptsNo} ${xAt(n - 1).toFixed(1)},${(padT + ch).toFixed(1)}" fill="rgba(229,72,77,0.18)" />`;
  let planHtml = '';
  if (withPlan && withPlan.length === n) {
    const ptsPlan = withPlan.map((v, i) => `${xAt(i).toFixed(1)},${yAt(v).toFixed(1)}`).join(' ');
    planHtml = `<polyline fill="none" stroke="#22d3ee" stroke-width="2" points="${ptsPlan}" />`;
  }
  const curX = xAt(t).toFixed(1);
  const curY = yAt(pick(D.meta, 'expected_people_without_112')[t] || 0).toFixed(1);

  svg.innerHTML =
    areaHtml
    + `<polyline fill="none" stroke="#e5484d" stroke-width="2" points="${ptsNo}" />`
    + planHtml
    + `<line x1="${curX}" y1="${padT}" x2="${curX}" y2="${padT + ch}" stroke="#edf2f7" stroke-width="1" stroke-dasharray="3 2" />`
    + `<circle cx="${curX}" cy="${curY}" r="3.5" fill="${usePlan ? '#22d3ee' : '#e5484d'}" stroke="#0c131c" stroke-width="1.2" />`
    + `<text x="${padL}" y="${H - 2}" fill="#93a5bc" font-size="9.5">T+0</text>`
    + `<text x="${(W / 2 - 12).toFixed(0)}" y="${H - 2}" fill="#93a5bc" font-size="9.5">T+18</text>`
    + `<text x="${(W - 32).toFixed(0)}" y="${H - 2}" fill="#93a5bc" font-size="9.5">T+${n - 1}h</text>`;

  document.getElementById('chartLegend').innerHTML =
    `<span><span style="color:#e5484d">━</span> ${tr('chartNoPlan')} (${Math.max(...noPlan).toLocaleString()})</span>`
    + (withPlan ? `<span><span style="color:#22d3ee">━</span> ${tr('chartPlan')} (${Math.max(...withPlan).toLocaleString()})</span>` : '');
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
    const color = n.mains ? '#2fbf71' : (n.battery_pct <= 25 ? '#e5484d' : '#f2a93b');
    const icon = L.divIcon({
      className: '',
      html: `<div title="${n.node_id}" style="width:14px;height:14px;background:${color};border:2px solid #0c131c;border-radius:3px;box-shadow:0 0 0 1px #edf2f7"></div>`,
      iconSize: [14, 14],
      iconAnchor: [7, 7],
    });
    const badge = n.simulated ? '<span class="badge SIMULATED">SIMULATED</span>' : '<span class="badge REAL">LIVE</span>';
    const marker = L.marker([n.lat, n.lon], { icon });
    marker.bindPopup(
      `<b>Node ${n.node_id}</b> ${badge}<br>`
      + (n.village_name ? `${n.village_name} (${n.village_id || ''})<br>` : '')
      + `Mains: <b>${n.mains ? 'ON' : 'OFF (on battery)'}</b><br>`
      + `Battery: <b>${n.battery_pct}%</b> · ${n.ts_utc}`,
    );
    marker.addTo(grp);
  }
  layers.nodes = grp.addTo(map);
  if (layerControl) layerControl.addOverlay(layers.nodes, tr('nodesTitle'));
}

function setT(nt) {
  const maxH = (D.meta && D.meta.hours) ? D.meta.hours.length - 1 : 36;
  t = Math.max(0, Math.min(maxH, nt));
  document.getElementById('slider').value = t;
  document.getElementById('tlabel').textContent = `T+${t} h`;

  if (layers.villages) {
    layers.villages.eachLayer((l) => {
      const p = pick(l.feature.properties, 'p_series')[t] || 0;
      l.setStyle({ fillColor: ramp(p) });
    });
  }
  if (layers.masts) {
    layers.masts.eachLayer((l) => {
      const pr = l.feature.properties;
      const pDown = pick(pr, 'p_down_series')[t] || 0;
      const opFill = OP_COLOR[pr.operator] || OP_COLOR.unknown;
      const fill = pr.operator && pr.operator !== 'unknown'
        ? opFill
        : (pDown > 0.5 ? '#e5484d' : pDown > 0.1 ? '#f2a93b' : '#c7d2de');
      l.setStyle({
        fillColor: fill,
        color: pDown > 0.5 ? '#e5484d' : '#0b0f14',
        weight: pDown > 0.5 ? 2.2 : 1,
      });
    });
  }

  const peopleVal = pick(D.meta, 'expected_people_without_112')[t] ?? 0;
  document.getElementById('sPeople').textContent = peopleVal.toLocaleString();
  document.getElementById('sPeopleCard').classList.toggle('critical', peopleVal >= 500);
  const vs = D.villages.features.map((f) => f.properties);
  document.getElementById('sVill').textContent = vs.filter((p) => (pick(p, 'p_series')[t] || 0) > 0.5).length;
  document.getElementById('sMasts').textContent =
    `${Math.round(D.masts.features.reduce((a, f) => a + (pick(f.properties, 'p_down_series')[t] || 0), 0))} / ${D.masts.features.length}`;

  const q = normText(villageQuery.trim());
  const pool = q ? vs.filter((p) => normText(p.name).includes(q)) : vs.filter((p) => p.p_silent_24h > 0.05);
  const rank = pool.sort((a, b) => b.priority - a.priority || b.population - a.population).slice(0, 12);
  document.querySelector('#rank tbody').innerHTML = rank.map((p) => (
    `<tr class="click" data-id="${p.village_id}">
      <td>${p.name}${p.vulnerability > 1 ? ' <span class="badge PARTIAL">care</span>' : ''}</td>
      <td class="num">${p.population}</td>
      <td class="num">${fmtH(p.median_silent_start_h)}</td>
      <td class="num" style="color:${ramp(p.p_silent_24h)}">${(p.p_silent_24h * 100).toFixed(0)}%</td>
    </tr>`
  )).join('');
  document.querySelectorAll('#rank tr.click').forEach((row) => {
    row.onclick = () => zoomTo(row.dataset.id);
  });
  renderTimelineChart();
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
    ? `<div class="camf-box"><b>CAMF hex (122-bit EWSS):</b> ${a.camf_hex}</div>`
    : '';
  el.innerHTML =
    `<div class="ewss-phone-head"><span><span class="badge SIMULATED">SIMULATED</span> <b>EWSS</b> · ${a.severity.toUpperCase()}</span>`
    + `<span class="sub">${String(a.onset_utc || '').slice(0, 16).replace('T', ' ')} UTC</span></div>`
    + `<p style="margin:6px 0 4px">🇱🇹 ${a.instruction_lt}</p>`
    + `<p style="margin:0" class="sub">🇬🇧 ${a.instruction_en}</p>`
    + camfHtml
    + `<p class="sub" style="margin:6px 0 0">Broadcast via Galileo EWSS · Sender: ${a.sender}</p>`;
}

function stopPlay() {
  if (playTimer) {
    clearInterval(playTimer);
    playTimer = null;
    document.getElementById('play').textContent = '▶';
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

  const steps = lang === 'lt'
    ? [
      { h: 0, plan: false, delay: 2200, label: '1/4 · Audros pradžia (T+0 val.)', text: `${D.meta.area}: ${D.meta.villages} gyvenvietės, ${D.meta.masts} ryšio bokštų stebima prieš audrą.` },
      { h: Math.min(6, peakH), plan: false, delay: 2600, label: '2/4 · Baterijos senka (T+6 val.)', text: `Pirmieji miško bokštai praranda elektrą; be 112 lieka ~${(noPlan[Math.min(6, peakH)] || 0).toLocaleString()} gyv.` },
      { h: peakH, plan: false, delay: 3000, label: `3/4 · Pikas be plano (T+${peakH} val.)`, text: `Maksimalus efektas be dispečerinės: ~${peakNo.toLocaleString()} gyv. be 112 ryšio.` },
      { h: peakH, plan: true, delay: 4500, label: '4/4 · Taikomas generatorių planas', text: `Su generatorių planu pikas krenta ${peakNo.toLocaleString()} → ${peakPlan.toLocaleString()} gyv. (apsaugota ${kept.toLocaleString()} gyv.).` },
    ]
    : [
      { h: 0, plan: false, delay: 2200, label: '1/4 · Storm onset (T+0 h)', text: `${D.meta.area}: monitoring ${D.meta.villages} settlements and ${D.meta.masts} mobile masts before landfall.` },
      { h: Math.min(6, peakH), plan: false, delay: 2600, label: '2/4 · First batteries drain (T+6 h)', text: `Forested distribution feeders fail; expected people without 112 reaches ${(noPlan[Math.min(6, peakH)] || 0).toLocaleString()}.` },
      { h: peakH, plan: false, delay: 3000, label: `3/4 · Unmitigated peak (T+${peakH} h)`, text: `Without dispatch, peak outage hits ${peakNo.toLocaleString()} people unable to reach 112.` },
      { h: peakH, plan: true, delay: 4500, label: '4/4 · Generator dispatch plan ON', text: `With crews routed around Sentinel-1 road blocks: peak drops ${peakNo.toLocaleString()} → ${peakPlan.toLocaleString()} (${kept.toLocaleString()} kept connected).` },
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
      btn.textContent = `${tr('liveBtn')} (offline)`;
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
    document.getElementById('scenario').textContent = 'No data yet - run python run_pipeline.py';
    return;
  }

  for (const fc of [D.villages, D.masts]) {
    for (const f of fc.features) {
      for (const k of ['p_series', 'p_down_series', 'p_series_plan', 'p_down_series_plan']) {
        if (typeof f.properties[k] === 'string') f.properties[k] = JSON.parse(f.properties[k]);
      }
    }
  }

  const m = D.meta;
  document.getElementById('scenario').textContent =
    `${m.area} · ${m.storm} · ${m.simulations} Monte Carlo runs · ${m.villages} villages, ${m.masts} masts`;
  const [w, s, e, n] = m.bbox;
  map.fitBounds([[s, w], [n, e]]);

  if (D.lines) {
    layers.lines = L.geoJSON(D.lines, {
      style: (f) => ({
        color: f.properties.p_fail > 0.3 ? '#e5484d' : f.properties.p_fail > 0.1 ? '#f2a93b' : '#55657a',
        weight: f.properties.p_fail > 0.1 ? 2.5 : 1.2,
        opacity: 0.85,
      }),
      onEachFeature: (f, l) => l.bindPopup(
        `<b>Power line segment</b><br>P(fail) ${(f.properties.p_fail * 100).toFixed(0)}%<br>`
        + `Forest ${(f.properties.forest * 100).toFixed(0)}% · gust ${f.properties.gust} m/s<br>Class ${f.properties.vclass}`,
      ),
    }).addTo(map);
  }

  if (D.blocked) {
    layers.blocked = L.geoJSON(D.blocked, { style: { color: '#ff4fd8', weight: 3, dashArray: '4 4' } }).addTo(map);
  }

  if (D.s1) {
    layers.s1 = L.geoJSON(D.s1, {
      pointToLayer: (f, ll) => L.circleMarker(ll, { radius: 1.8, color: '#b48cff', weight: 0, fillOpacity: 0.65 }),
    });
  }

  layers.masts = L.geoJSON(D.masts, {
    pointToLayer: (f, ll) => L.circleMarker(ll, { radius: 4.5, weight: 1, color: '#0b0f14', fillOpacity: 0.95 }),
    onEachFeature: (f, l) => l.bindPopup(() => {
      const p = f.properties;
      return `<b>Mast ${p.mast_id}</b> (${p.operator})<br>`
        + `P(grid loss) ${(p.p_grid_loss * 100).toFixed(0)}% · battery ${p.battery_h} h (simulated)<br>`
        + `Median off-air at ${fmtH(p.deadline_h)} · P(off air now) ${((pick(p, 'p_down_series')[t] || 0) * 100).toFixed(0)}%`;
    }),
  }).addTo(map);

  layers.villages = L.geoJSON(D.villages, {
    pointToLayer: (f, ll) => L.circleMarker(ll, {
      radius: Math.max(3.5, Math.min(16, Math.sqrt(f.properties.population) / 2.2)),
      weight: 1,
      color: '#0b0f14',
      fillOpacity: 0.9,
    }),
    onEachFeature: (f, l) => {
      l.on('click', () => showAlert(f.properties.village_id));
      l.bindPopup(() => {
        const p = f.properties;
        return `<b>${p.name}</b> (${p.place})<br>${p.population} people · ${p.n_masts_covering} masts cover it<br>`
          + `${p.baseline_no_coverage ? '<b>No coverage even in normal times</b><br>' : ''}`
          + `P(no 112 now) ${((pick(p, 'p_series')[t] || 0) * 100).toFixed(0)}% · within 24 h ${(pick(p, 'p_silent_24h') * 100).toFixed(0)}%${usePlan ? ' (with plan)' : ''}<br>`
          + `Median silent from ${fmtH(p.median_silent_start_h)} · expected ${p.expected_silent_h} h without 112`;
      });
    },
  }).addTo(map);

  if (D.routes) {
    layers.routes = L.geoJSON(D.routes, {
      style: (f) => ({
        color: String(f.properties.osnma || '').startsWith('FAILED') ? '#f2a93b' : '#4ea1ff',
        weight: 3,
        opacity: 0.9,
        dashArray: f.properties.on_time ? null : '6 6',
      }),
      onEachFeature: (f, l) => l.bindPopup(
        `<b>${f.properties.crew}</b> job ${f.properties.seq} → ${f.properties.mast_id}<br>`
        + `Arrive T+${f.properties.arrive_h} h · deadline T+${f.properties.deadline_h} h ${f.properties.on_time ? '✔' : '✖ late'}<br>`
        + `OSNMA: ${f.properties.osnma}`,
      ),
    }).addTo(map);
  }

  if (D.depots) {
    layers.depots = L.geoJSON(D.depots, {
      pointToLayer: (f, ll) => L.marker(ll, { icon: L.divIcon({ className: '', html: '🚒', iconSize: [18, 18] }) }),
      onEachFeature: (f, l) => l.bindTooltip(f.properties.name),
    }).addTo(map);
  }

  if (D.osnmaTrack && Array.isArray(D.osnmaTrack.features) && D.osnmaTrack.features.length) {
    layers.osnmaTrack = L.geoJSON(D.osnmaTrack, {
      pointToLayer: (f, ll) => {
        const st = f.properties.osnma;
        const c = st === 'AUTHENTICATED' ? '#2fbf71' : st === 'FAILED' ? '#e5484d' : '#94a3b8';
        return L.circleMarker(ll, { radius: 4, color: '#0c131c', weight: 1, fillColor: c, fillOpacity: 0.95 });
      },
      onEachFeature: (f, l) => {
        const p = f.properties;
        const tag = p.simulated ? '<span class="badge SIMULATED">SIMULATED</span>' : '<span class="badge REAL">REAL</span>';
        l.bindPopup(`<b>Galileo OSNMA</b> ${tag}<br>Status: <b>${p.osnma}</b> (${p.n_auth_sats} sats)<br>${p.t_utc}<br>${p.source || ''}`);
      },
    }).addTo(map);
  }

  const overlays = {
    'Power line risk': layers.lines,
    Masts: layers.masts,
    Villages: layers.villages,
  };
  if (layers.routes) overlays['Crew routes'] = layers.routes;
  if (layers.blocked) overlays['Blocked roads'] = layers.blocked;
  if (layers.s1) overlays['Sentinel-1 change'] = layers.s1;
  if (layers.depots) overlays.Depots = layers.depots;
  if (layers.osnmaTrack) {
    // the C01 track is a replay of the sample recording on a demo route unless it came from a crew phone
    const demo = D.osnmaTrack.features.some((f) => f.properties && f.properties.simulated);
    overlays[tr('osnmaTitle') + (demo ? tr('osnmaDemo') : '')] = layers.osnmaTrack;
  }
  if (m.s1_images) {
    const b = m.s1_images.bounds;
    const [d0, d1] = m.s1_images.dates;
    overlays[`Sentinel-1 pre (${d0})`] = L.imageOverlay('data/' + m.s1_images.pre, b, { opacity: 0.8 });
    overlays[`Sentinel-1 post (${d1})`] = L.imageOverlay('data/' + m.s1_images.post, b, { opacity: 0.8 });
  }
  layerControl = L.control.layers(null, overlays, { collapsed: true }).addTo(map);

  if (D.nodes) renderNodesLayer(D.nodes);

  legendControl = L.control({ position: 'bottomleft' });
  legendControl.onAdd = () => L.DomUtil.create('div', 'legend');
  legendControl.addTo(map);

  document.querySelector('#prov tbody').innerHTML = Object.entries(m.provenance || {}).map(([k, v]) => (
    `<tr><td>${k}</td><td><span class="badge ${v.status}">${v.status}</span></td>`
    + `<td class="sub">${v.source}${v.detail ? ' – ' + v.detail : ''}</td></tr>`
  )).join('');

  const legs = D.routes ? D.routes.features.map((f) => f.properties) : [];
  document.querySelector('#disp tbody').innerHTML = legs.map((p) => (
    `<tr><td>${p.crew}</td><td>${p.mast_id}<br><span class="sub">${p.operator}</span></td>`
    + `<td class="num">T+${p.arrive_h}</td><td class="num">T+${p.deadline_h} ${p.on_time ? '✔' : '✖'}</td>`
    + `<td class="${String(p.osnma || '').startsWith('FAILED') ? 'trust-bad' : 'trust-ok'}">${p.osnma}</td></tr>`
  )).join('') || `<tr><td colspan="5" class="sub">${tr('noDispatch')}</td></tr>`;
  document.getElementById('sCrews').textContent = legs.length ? `${legs.filter((p) => p.on_time).length}/${legs.length}` : '–';

  if (m.expected_people_without_112_plan && m.peak_people_without_112) {
    const pb = document.getElementById('planBox');
    pb.style.display = 'block';
    pb.innerHTML =
      `<div class="l">Plan effect (model, 0–36 h) <span class="badge INFERRED">INFERRED</span></div>`
      + `<div>Peak without 112: <b>${m.peak_people_without_112.no_plan.toLocaleString()}</b> → <b>${m.peak_people_without_112.plan.toLocaleString()}</b> with plan</div>`
      + `<div>Keeps <b>${(m.people_kept_connected ?? 0).toLocaleString()}</b> connected · ${(m.people_hours_avoided_0_36 ?? 0).toLocaleString()} people-hours avoided</div>`;
  } else {
    document.getElementById('planToggle').disabled = true;
  }

  const slider = document.getElementById('slider');
  slider.max = String((m.hours ? m.hours.length : 37) - 1);
  document.getElementById('planToggle').addEventListener('change', (ev) => {
    usePlan = ev.target.checked;
    setT(t);
  });
  slider.addEventListener('input', (ev) => {
    stopStory();
    setT(+ev.target.value);
  });
  document.getElementById('play').addEventListener('click', () => {
    stopStory();
    if (playTimer) {
      stopPlay();
      return;
    }
    document.getElementById('play').textContent = '⏸';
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
    applyLang();
  });
  document.getElementById('villageSearch').addEventListener('input', (ev) => {
    villageQuery = ev.target.value;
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
      if (!chk.disabled) { chk.checked = !chk.checked; usePlan = chk.checked; setT(t); }
    }
    if (ev.key === 's' || ev.key === 'S') startStory();
  });

  applyLang();
  setT(0);
})();
