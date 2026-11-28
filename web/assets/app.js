/* 112 Blackout Forecaster - Web Command Center (WP09) */
const I18N = {
  en: {
    title: '112 Blackout Forecaster',
    peopleLbl: 'People who may lose 112 calls',
    villLbl: 'Villages likely cut off',
    mastsLbl: 'Phone masts without power',
    crewsLbl: 'Repair crews arriving in time',
    hintPeople: 'at the chosen hour',
    hintVill: 'more than 50% chance',
    hintMasts: 'expected, out of all studied',
    hintCrews: 'before batteries run out',
    planOff: 'Without help',
    planOn: 'With repair-crew plan',
    planToggle: 'Apply dispatch plan (generators arrive)',
    tagline: 'Will people still be able to call for help after the storm?',
    introEyebrow: 'What is this?',
    introTitle: 'See which villages could lose emergency calls (112) after a storm — and how repair crews can help.',
    introLead: 'When a storm cuts power, phone masts run on batteries for a few hours. This tool predicts which villages go silent first and where to send generators.',
    step1h: 'Press play', step1d: 'Watch the storm unfold hour by hour.',
    step2h: 'Read the map', step2d: 'Darker colour = more likely to be cut off.',
    step3h: 'Compare plans', step3d: 'Switch on the repair-crew plan to see the difference.',
    introHide: 'Hide', introShow: 'What is this?',
    mapTitle: 'Where will phones go silent?',
    mapSub: 'Each dot is a village. Colour shows the chance it has no 112 at the chosen hour.',
    playBtn: '▶ Play storm', pauseBtn: '⏸ Pause',
    emptyHint: 'Press play to simulate the storm.',
    loadingMsg: 'Loading forecast…',
    fatalTitle: 'Forecast data could not be loaded',
    fatalHint: 'Run python run_pipeline.py, then reload this page.',
    optTitle: 'Some optional layers are not shown',
    retry: 'Retry', dismiss: 'Dismiss',
    reasonMissing: 'file missing', reasonInvalid: 'not valid JSON', reasonNet: 'network error',
    rankEmpty: 'No village is likely to lose 112 in this scenario.',
    rankNoMatch: 'No village matches your search.',
    chartTitle: 'How many people lose 112 over time',
    tabVillages: 'Villages', tabCrews: 'Crews', tabData: 'Data', navMap: 'Map',
    rankSub: 'Sorted by how soon they are likely to lose 112. Tap one to zoom in and see its warning.',
    dispSub: 'Crews bring generators to masts before their batteries run out.',
    provSub: 'Every layer is labelled so you know what is measured and what is estimated.',
    ewssQ: 'What is EWSS?',
    ewssA: "Galileo's Emergency Warning Satellite Service can broadcast alerts straight to phones, even when mobile networks are down. Here the broadcast is simulated.",
    osnmaQ: 'What is “verified by Galileo”?',
    osnmaA: 'Galileo OSNMA lets a phone prove its satellite position signal is genuine. A crew whose location cannot be verified may be spoofed, so it is excluded from the plan.',
    verified: 'Location verified by Galileo', unverified: 'Could not verify location',
    cutOffAt: 'likely cut off', people: 'people', mastsNear: 'masts nearby', careTag: 'needs extra care',
    arrives: 'Arrives', batteryEnds: 'battery lasts until', onTime: 'on time', late: 'too late',
    storyBtn: '▶ Story mode',
    storyStop: '■ Stop story',
    liveBtn: 'Live nodes',
    reportBtn: 'Printable report',
    chartNoPlan: 'Without help',
    chartPlan: 'With plan',
    hRank: 'Villages cut off first',
    hDisp: 'Repair crews',
    hAlert: 'Warning sent to residents',
    hProv: 'Can I trust this data?',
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
    legendTitle: 'Chance a village loses 112',
    lgMast: 'Phone mast', lgDepot: 'Fire station', lgCrew: 'Crew heading to mast', lgBlocked: 'Blocked road',
    searchPlaceholder: 'Filter villages (e.g. Merkine, Marcinkonys)…',
  },
  lt: {
    title: '112 Ryšio Nutrūkimų Prognozė',
    peopleLbl: 'Gyventojai, galintys prarasti 112 ryšį',
    villLbl: 'Gyvenvietės, greičiausiai be ryšio',
    mastsLbl: 'Ryšio bokštai be elektros',
    crewsLbl: 'Ekipažai, atvykstantys laiku',
    hintPeople: 'pasirinktu metu',
    hintVill: 'daugiau nei 50 % tikimybė',
    hintMasts: 'tikėtina, iš visų tirtų',
    hintCrews: 'kol neišseko baterijos',
    planOff: 'Be pagalbos',
    planOn: 'Su remonto ekipažų planu',
    tagline: 'Ar po audros žmonės galės iškviesti pagalbą?',
    introEyebrow: 'Kas tai?',
    introTitle: 'Pažiūrėkite, kurios gyvenvietės po audros gali prarasti skubios pagalbos ryšį (112) ir kaip padeda remonto ekipažai.',
    introLead: 'Dingus elektrai, ryšio bokštai kelias valandas veikia iš baterijų. Prognozuojame, kurios gyvenvietės nutils pirmos ir kur siųsti generatorius.',
    step1h: 'Paspauskite paleisti', step1d: 'Stebėkite audrą valanda po valandos.',
    step2h: 'Skaitykite žemėlapį', step2d: 'Tamsesnė spalva = didesnė tikimybė likti be ryšio.',
    step3h: 'Palyginkite planus', step3d: 'Įjunkite ekipažų planą ir pamatykite skirtumą.',
    introHide: 'Slėpti', introShow: 'Kas tai?',
    mapTitle: 'Kur nutils telefonai?',
    mapSub: 'Kiekvienas taškas – gyvenvietė. Spalva rodo tikimybę likti be 112 pasirinktu metu.',
    playBtn: '▶ Paleisti audrą', pauseBtn: '⏸ Pauzė',
    emptyHint: 'Paspauskite „Paleisti“, kad pamatytumėte audros eigą.',
    loadingMsg: 'Kraunama prognozė…',
    fatalTitle: 'Nepavyko įkelti prognozės duomenų',
    fatalHint: 'Paleiskite python run_pipeline.py ir iš naujo įkelkite puslapį.',
    optTitle: 'Kai kurie papildomi sluoksniai nerodomi',
    retry: 'Bandyti dar kartą', dismiss: 'Uždaryti',
    reasonMissing: 'failo nėra', reasonInvalid: 'netinkamas JSON', reasonNet: 'tinklo klaida',
    rankEmpty: 'Šiame scenarijuje nė viena gyvenvietė greičiausiai neprarastų 112.',
    rankNoMatch: 'Nėra gyvenvietės pagal paieškos žodį.',
    chartTitle: 'Kiek žmonių praranda 112 laikui bėgant',
    tabVillages: 'Gyvenvietės', tabCrews: 'Ekipažai', tabData: 'Duomenys', navMap: 'Žemėlapis',
    rankSub: 'Rikiuota pagal tai, kaip greitai prarasite 112. Paspauskite, kad priartintumėte.',
    dispSub: 'Ekipažai veža generatorius į bokštus, kol neišseko baterijos.',
    provSub: 'Kiekvienas sluoksnis pažymėtas: matuota ar įvertinta.',
    ewssQ: 'Kas yra EWSS?',
    ewssA: 'Galileo skubių įspėjimų paslauga gali siųsti perspėjimus tiesiai į telefonus, net kai mobilieji tinklai neveikia. Čia transliacija imituojama.',
    osnmaQ: 'Ką reiškia „patikrinta Galileo“?',
    osnmaA: 'Galileo OSNMA leidžia įrodyti, kad palydovinis signalas tikras. Ekipažas, kurio vietos nepavyksta patikrinti, galimai apgaudinėjamas ir neįtraukiamas į planą.',
    verified: 'Vieta patikrinta su Galileo', unverified: 'Vietos patikrinti nepavyko',
    cutOffAt: 'tikėtina be ryšio', people: 'gyv.', mastsNear: 'bokštų netoliese', careTag: 'reikia ypatingo dėmesio',
    arrives: 'Atvyks', batteryEnds: 'baterija veiks iki', onTime: 'laiku', late: 'per vėlu',
    planToggle: 'Taikyti generatorių planą',
    storyBtn: '▶ Istorijos režimas',
    storyStop: '■ Stabdytojas',
    liveBtn: 'Gyvi mazgai',
    reportBtn: 'Spausdinti ataskaitą',
    chartNoPlan: 'Be pagalbos',
    chartPlan: 'Su planu',
    hRank: 'Pirmos ryšį prarandančios gyvenvietės',
    hDisp: 'Remonto ekipažai',
    hAlert: 'Gyventojams siunčiamas įspėjimas',
    hProv: 'Ar galima pasitikėti duomenimis?',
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
    legendTitle: 'Tikimybė prarasti 112',
    lgMast: 'Ryšio bokštas', lgDepot: 'Ugniagesių stotis', lgCrew: 'Ekipažas pakeliui į bokštą', lgBlocked: 'Užblokuotas kelias',
    searchPlaceholder: 'Ieškoti gyvenvietės (pvz. Merkinė, Žiūrai)…',
  },
};

const normText = (s) => String(s || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
let villageQuery = '';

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

/* Data files that are normally absent (written only when a live node ran): a 404 is not worth a banner. */
const QUIET_WHEN_MISSING = new Set(['nodes.json']);
const REQUIRED_FILES = ['meta.json', 'villages.geojson', 'masts.geojson'];
let loadIssues = [];
const getData = async (file) => {
  const issue = (reason) => { loadIssues.push({ file, reason }); return null; };
  try {
    const r = await fetch('data/' + file, { cache: 'no-store' });
    if (r.status === 404) return QUIET_WHEN_MISSING.has(file) ? null : issue('Missing');
    if (!r.ok) return issue('Net');
    try { return await r.json(); } catch { return issue('Invalid'); }
  } catch {
    return issue('Net');
  }
};

let statusDismissed = false;
let fatalError = false;
function renderStatus() {
  const box = document.getElementById('statusBanner');
  if (!box) return;
  const loading = document.getElementById('mapLoading');
  if (loading) loading.querySelector('span').textContent = tr('loadingMsg');
  const mk = (tag, cls, text) => {
    const e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text !== undefined) e.textContent = text;
    return e;
  };
  const failed = loadIssues.map((i) => `${i.file} (${tr('reason' + i.reason)})`).join(', ');
  box.replaceChildren();
  if (fatalError) {
    box.className = 'status-banner fatal';
    box.append(mk('b', '', tr('fatalTitle')), mk('p', 'sub', failed || ''), mk('p', 'sub', tr('fatalHint')));
  } else if (loadIssues.length && !statusDismissed) {
    box.className = 'status-banner warn';
    box.append(mk('b', '', tr('optTitle')), mk('p', 'sub', failed));
  } else {
    box.hidden = true;
    return;
  }
  const actions = mk('div', 'status-actions');
  const retry = mk('button', '', tr('retry'));
  retry.type = 'button';
  retry.addEventListener('click', () => window.location.reload());
  actions.append(retry);
  if (!fatalError) {
    const dis = mk('button', '', tr('dismiss'));
    dis.type = 'button';
    dis.addEventListener('click', () => { statusDismissed = true; renderStatus(); });
    actions.append(dis);
  }
  box.append(actions);
  box.hidden = false;
}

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
const fmtH = (h) => (h === null || h === undefined || Number.isNaN(h)) ? '–' : `${(+h).toFixed(1)} h`;
const pick = (o, k) => (usePlan && o[k + '_plan'] !== undefined) ? o[k + '_plan'] : o[k];

const map = L.map('map', { preferCanvas: true });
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
let lang = 'en';
let selectedVillageId = null;

function tr(key) {
  return (I18N[lang] || I18N.en)[key] || I18N.en[key] || key;
}

function setText(id, key) {
  const el = document.getElementById(id);
  if (el) el.textContent = tr(key || id);
}

function applyLang() {
  document.documentElement.lang = lang;
  setText('titleText', 'title');
  ['tagline', 'introEyebrow', 'introTitle', 'introLead', 'step1h', 'step1d', 'step2h', 'step3h', 'step2d', 'step3d',
    'mapTitle', 'mapSub', 'chartTitle', 'rankSub', 'dispSub', 'provSub', 'ewssQ', 'ewssA', 'osnmaQ', 'osnmaA',
    'hRank', 'hDisp', 'hAlert', 'hProv', 'emptyHint', 'tabVillages', 'tabCrews', 'tabData'].forEach((k) => setText(k));
  setText('lblPeople', 'peopleLbl'); setText('lblVill', 'villLbl'); setText('lblMasts', 'mastsLbl'); setText('lblCrews', 'crewsLbl');
  setText('hintPeople'); setText('hintVill'); setText('hintMasts'); setText('hintCrews');
  setText('planOff'); setText('planOn');
  setText('lblPlanToggle', 'planToggle');
  setText('introClose', 'introHide'); setText('introOpen', 'introShow');
  setText('reportBtn');
  document.getElementById('storyBtn').textContent = storyTimer ? tr('storyStop') : tr('storyBtn');
  document.getElementById('play').textContent = playTimer ? tr('pauseBtn') : tr('playBtn');
  document.getElementById('villageSearch').placeholder = tr('searchPlaceholder');
  document.getElementById('langBtn').textContent = lang === 'en' ? 'LT' : 'EN';
  document.querySelector('#bottomnav [data-nav="map"]').textContent = tr('navMap');
  [['villages', 'tabVillages'], ['crews', 'tabCrews'], ['data', 'tabData']].forEach(([k, kk]) => {
    document.querySelector(`#bottomnav [data-nav="${k}"]`).textContent = tr(kk);
  });
  renderStatus();
  updateFooter();
  renderSpaceChips();
  renderLegend();
  if (D.meta) {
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
    ? `<br><b>Operators</b><br>`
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
    + `<text x="${(W - 32).toFixed(0)}" y="${H - 2}" fill="#6E645A" font-size="10">T+${n - 1}h</text>`;

  document.getElementById('chartLegend').innerHTML =
    `<span><span style="color:#A8352A">━</span> ${tr('chartNoPlan')} (${Math.max(...noPlan).toLocaleString()})</span>`
    + (withPlan ? `<span><span style="color:#2B746E">━</span> ${tr('chartPlan')} (${Math.max(...withPlan).toLocaleString()})</span>` : '');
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
  if (t > 0) hideEmptyHint();

  if (layers.villages) {
    layers.villages.eachLayer((l) => {
      const p = pick(l.feature.properties, 'p_series')[t] || 0;
      const el = l.getElement && l.getElement();
      if (el) {
        el.style.setProperty('--c', ramp(p));
        el.classList.toggle('hi', p >= 0.5);
      }
      if (l.setZIndexOffset) l.setZIndexOffset(Math.round(p * 1000));
    });
  }
  if (layers.masts) {
    layers.masts.eachLayer((l) => {
      const pDown = pick(l.feature.properties, 'p_down_series')[t] || 0;
      const el = l.getElement && l.getElement();
      if (el) {
        el.classList.toggle('down', pDown > 0.5);
        el.classList.toggle('batt', pDown > 0.1 && pDown <= 0.5);
      }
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
  const rankEl = document.getElementById('rank');
  if (!rank.length) {
    const empty = document.createElement('div');
    empty.className = 'rank-empty';
    empty.textContent = tr(q ? 'rankNoMatch' : 'rankEmpty');
    rankEl.replaceChildren(empty);
  } else rankEl.innerHTML = rank.map((p) => (
    `<button type="button" class="v-row" data-id="${p.village_id}">
      <span class="risk-bar" style="background:${ramp(p.p_silent_24h)}"></span>
      <span class="v-main"><b>${p.name}${p.vulnerability > 1 ? `<span class="care">${tr('careTag')}</span>` : ''}</b>
        <span class="sub">${p.population.toLocaleString()} ${tr('people')} · ${p.n_masts_covering} ${tr('mastsNear')}</span></span>
      <span class="v-when"><b style="color:${p.p_silent_24h >= 0.5 ? '#A8352A' : 'inherit'}">${p.median_silent_start_h === null || p.median_silent_start_h === undefined ? '–' : 'T+' + Math.round(p.median_silent_start_h) + ' h'}</b>
        <span class="sub">${(p.p_silent_24h * 100).toFixed(0)}% · ${tr('cutOffAt')}</span></span>
    </button>`
  )).join('');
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
      <div class="sub">${tr('arrives')} T+${p.arrive_h} h · ${tr('batteryEnds')} T+${p.deadline_h} h · ${p.on_time ? tr('onTime') + ' ✔' : tr('late') + ' ✖'}</div>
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

async function init() {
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
  ].map(getData));

  if (!D.meta || !D.villages || !D.masts) {
    fatalError = true;
    // a required file that was empty (not missing) still needs a line in the list
    for (const f of REQUIRED_FILES) {
      if (!loadIssues.some((i) => i.file === f) && !D[{ 'meta.json': 'meta', 'villages.geojson': 'villages', 'masts.geojson': 'masts' }[f]]) loadIssues.push({ file: f, reason: 'Invalid' });
    }
    document.getElementById('scenario').textContent = '–';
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
    `${m.area} · ${m.storm}`;
  document.getElementById('scenario').title = `${m.simulations} Monte Carlo runs · ${m.villages} villages, ${m.masts} masts`;
  const [w, s, e, n] = m.bbox;
  map.fitBounds([[s, w], [n, e]]);

  if (D.lines) {
    layers.lines = L.geoJSON(D.lines, {
      style: (f) => ({
        color: f.properties.p_fail > 0.3 ? '#A8352A' : f.properties.p_fail > 0.1 ? '#D9824F' : '#A89D8F',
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
    layers.blocked = L.geoJSON(D.blocked, { style: { color: '#6B3FA0', weight: 3, dashArray: '4 4' } }).addTo(map);
  }

  if (D.s1) {
    layers.s1 = L.geoJSON(D.s1, {
      pointToLayer: (f, ll) => L.circleMarker(ll, { radius: 1.8, color: '#6B3FA0', weight: 0, fillOpacity: 0.65 }),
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
      return `<b>Mast ${p.mast_id}</b> (${p.operator})<br>`
        + `P(grid loss) ${(p.p_grid_loss * 100).toFixed(0)}% · battery ${p.battery_h} h (simulated)<br>`
        + `Median off-air at ${fmtH(p.deadline_h)} · P(off air now) ${((pick(p, 'p_down_series')[t] || 0) * 100).toFixed(0)}%`;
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
        return `<b>${p.name}</b> (${p.place})<br>${p.population} people · ${p.n_masts_covering} masts cover it<br>`
          + `${p.baseline_no_coverage ? '<b>No coverage even in normal times</b><br>' : ''}`
          + `P(no 112 now) ${((pick(p, 'p_series')[t] || 0) * 100).toFixed(0)}% · within 24 h ${(pick(p, 'p_silent_24h') * 100).toFixed(0)}%${usePlan ? ' (with plan)' : ''}<br>`
          + `Median silent from ${fmtH(p.median_silent_start_h)} · expected ${p.expected_silent_h} h without 112`;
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
      onEachFeature: (f, l) => l.bindPopup(
        `<b>${f.properties.crew}</b> job ${f.properties.seq} → ${f.properties.mast_id}<br>`
        + `Arrive T+${f.properties.arrive_h} h · deadline T+${f.properties.deadline_h} h ${f.properties.on_time ? '✔' : '✖ late'}<br>`
        + `OSNMA: ${f.properties.osnma}`,
      ),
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
        const p = f.properties;
        const tag = p.simulated ? '<span class="badge SIMULATED">SIMULATED</span>' : '<span class="badge REAL">REAL</span>';
        l.bindPopup(`<b>Galileo OSNMA</b> ${tag}<br>Status: <b>${p.osnma}</b> (${p.n_auth_sats} sats)<br>${p.t_utc}<br>${p.source || ''}`);
      },
    }).addTo(map);
  }

  const overlays = {
    'Power lines at risk': layers.lines,
    'Phone masts': layers.masts,
    Villages: layers.villages,
  };
  if (layers.routes) overlays['Crew routes'] = layers.routes;
  if (layers.blocked) overlays['Blocked roads'] = layers.blocked;
  if (layers.s1) overlays['Storm damage (satellite)'] = layers.s1;
  if (layers.depots) overlays['Fire stations'] = layers.depots;
  if (layers.osnmaTrack) {
    // the C01 track is a replay of the sample recording on a demo route unless it came from a crew phone
    const demo = D.osnmaTrack.features.some((f) => f.properties && f.properties.simulated);
    overlays[tr('osnmaTitle') + (demo ? tr('osnmaDemo') : '')] = layers.osnmaTrack;
  }
  if (m.s1_images) {
    const b = m.s1_images.bounds;
    const [d0, d1] = m.s1_images.dates;
    overlays[`Satellite before storm (${d0})`] = L.imageOverlay('data/' + m.s1_images.pre, b, { opacity: 0.8 });
    overlays[`Satellite after storm (${d1})`] = L.imageOverlay('data/' + m.s1_images.post, b, { opacity: 0.8 });
  }
  layerControl = L.control.layers(null, overlays, { collapsed: true }).addTo(map);

  if (D.nodes) renderNodesLayer(D.nodes);

  legendControl = L.control({ position: 'bottomleft' });
  legendControl.onAdd = () => L.DomUtil.create('div', 'legend');
  legendControl.addTo(map);

  document.getElementById('prov').innerHTML = Object.entries(m.provenance || {}).map(([k, v]) => (
    `<div class="prov-row"><span>${k.replace(/_/g, ' ')}<span class="sub">${v.source}${v.detail ? ' – ' + v.detail : ''}</span></span>`
    + `<span class="badge ${v.status}">${v.status.charAt(0) + v.status.slice(1).toLowerCase()}</span></div>`
  )).join('');

  const legs = D.routes ? D.routes.features.map((f) => f.properties) : [];
  renderDispatch();
  document.getElementById('sCrews').textContent = legs.length ? `${legs.filter((p) => p.on_time).length}/${legs.length}` : '–';

  if (m.expected_people_without_112_plan && m.peak_people_without_112) {
    const pb = document.getElementById('planBox');
    pb.style.display = 'block';
    pb.innerHTML =
      `<div class="l">${lang === 'lt' ? 'Plano poveikis (modelis, 0–36 val.)' : 'What the plan changes (model, 0–36 h)'} <span class="badge INFERRED">Inferred</span></div>`
      + `<div>${lang === 'lt' ? 'Didžiausias skaičius be 112' : 'Peak without 112'}: <b>${m.peak_people_without_112.no_plan.toLocaleString()}</b> → <b>${m.peak_people_without_112.plan.toLocaleString()}</b></div>`
      + `<div><b>${(m.people_kept_connected ?? 0).toLocaleString()}</b> ${lang === 'lt' ? 'išlaiko ryšį' : 'kept connected'} · ${(m.people_hours_avoided_0_36 ?? 0).toLocaleString()} ${lang === 'lt' ? 'žmogaus valandų sutaupyta' : 'person-hours saved'}</div>`;
  } else {
    document.getElementById('planToggle').disabled = true;
  }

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
      if (!chk.disabled) setPlan(!chk.checked);
    }
    if (ev.key === 's' || ev.key === 'S') startStory();
  });

  applyLang();
  setT(0);
  requestAnimationFrame(() => map.invalidateSize());
}

init().catch((err) => {
  console.error(err);
  fatalError = true;
  if (!loadIssues.length) loadIssues.push({ file: 'data/*', reason: 'Invalid' });
}).finally(() => {
  const loading = document.getElementById('mapLoading');
  if (loading) loading.hidden = true;
  renderStatus();
});
