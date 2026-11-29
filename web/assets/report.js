/* Printable A4 storm summary (web/report.html) sharing state, data loader, i18n, and timeline chart. */
import { fmtN, layerName, areaName, stormName } from './labels.js';
import { state, ramp } from './state.js';
import { dataBase, loadData, reportMapHref } from './data.js';
import { renderTimelineChart } from './chart.js';
import { h } from './dom.js';
import { compareVillages } from './export.js';
import { dataCredits } from './credits.js';
import { crewAuth } from './crew-auth.js';

/** Village id from #v=… (set by the map's "printable briefing" link). */
let briefId = null;
import { intervalSummary } from './intervals.js';

const STR = {
  en: {
    title: 'Storm summary for emergency planners',
    back: 'Back to map',
    print: 'Print / Save PDF',
    inShort: 'In short',
    kpiPeak: 'Peak without mobile signal',
    kpiPeakSub: 'without dispatch plan',
    kpiSaved: 'Kept connected',
    kpiSavedSub: 'people with repair plan',
    kpiVill: 'Villages at risk',
    kpiVillSub: 'P(24 h) > 50%',
    kpiCrews: 'Crews on time',
    kpiCrewsSub: 'before battery runs out',
    chartTitle: 'People without mobile signal over time',
    mapTitle: 'District risk snapshot (24 h)',
    villTitle: 'Villages to protect first',
    villSub: 'Ranked by people affected and how soon they lose signal.',
    crewTitle: 'Repair crews',
    crewSub: 'Generators must arrive before the mast battery runs out.',
    nodesTitle: 'Village resilience nodes',
    provTitle: 'How much can you trust these numbers?',
    provSub: 'Real = measured data. Partial = incomplete. Inferred = estimated by the model. Simulated = stand-in values for the demo.',
    ledger: 'Full data ledger (sources and details)',
    thLayer: 'Layer', thStatus: 'Status', thSource: 'Source & detail',
    people: 'people', arrives: 'Arrives', battery: 'battery until', onTime: 'on time', late: 'too late',
    verified: 'Verified', unverified: 'Unverified',
    noDispatch: 'No dispatch routes.',
    bfTitle: 'One-page village briefing',
    bfBack: 'Back to map',
    bfNotFound: 'Village not found in this data; showing the district summary.',
    bfHead: (name) => `Village briefing: ${name}`,
    bfSub: (place, pop, rank, n) => `${place} · ${pop} people · rank ${rank} of ${n} villages`,
    bfHeadline: (name, no, plan, med) => `Without help, ${name} has a ${no} chance of losing mobile signal within 24 hours${med ? `, most likely from about ${med}` : ''}. ${plan ? `With the repair-crew plan the chance is ${plan}.` : ''}`,
    bfHeadlineNone: (name) => `${name}: no loss of mobile signal is expected within 24 hours in the simulation.`,
    bfKpiNo: 'Chance of no mobile signal (24 h)', bfKpiNoSub: 'without help',
    bfKpiPlan: 'With repair-crew plan', bfKpiPlanSub: 'model estimate, no mobile signal (24 h)',
    bfKpiStart: 'Likely cut-off time', bfKpiStartSub: 'median, without help',
    bfKpiMasts: 'Masts covering', bfKpiMastsSub: 'any operator',
    bfChartTitle: 'Chance of no mobile signal by hour', bfChartNo: 'without help', bfChartPlan: 'with plan',
    bfAlertTitle: 'Warning for this village',
    bfAlertNone: 'No EWSS warning is drafted for this village in the simulation.',
    bfAlertSim: 'Galileo EWSS is not operational yet; the text is a draft.',
    bfCrewTitle: 'Repair crews',
    bfCrewLine: (on, n) => `${on} of ${n} repair crews reach their mast before its battery runs out. Crews serve masts, not villages, and the data does not say which crew covers this village.`,
    bfCrewNone: 'No dispatch routes in the data.',
    bfProvTitle: 'How much can you trust these numbers?',
    bfHours: 'h',
  },
  lt: {
    title: 'Audros santrauka ekstremaliųjų situacijų planuotojams',
    back: 'Grįžti į žemėlapį',
    print: 'Spausdinti / PDF',
    inShort: 'Trumpai',
    kpiPeak: 'Pikas be ryšio',
    kpiPeakSub: 'be remonto plano',
    kpiSaved: 'Išlaiko ryšį',
    kpiSavedSub: 'gyv. su remonto planu',
    kpiVill: 'Rizikos gyvenvietės',
    kpiVillSub: 'P(24 val.) > 50 %',
    kpiCrews: 'Ekipažai laiku',
    kpiCrewsSub: 'kol neišseko baterijos',
    chartTitle: 'Kiek žmonių lieka be ryšio laikui bėgant',
    mapTitle: 'Rajono rizikos žemėlapis (24 val.)',
    villTitle: 'Pirmos saugotinos gyvenvietės',
    villSub: 'Rikiuota pagal gyventojų skaičių ir ryšio praradimo greitį.',
    crewTitle: 'Remonto ekipažai',
    crewSub: 'Generatoriai turi atvykti, kol neišsikrovė bokšto baterija.',
    nodesTitle: 'Kaimų atsparumo mazgai',
    provTitle: 'Ar galima pasitikėti šiais skaičiais?',
    provSub: 'Tikri = išmatuoti duomenys. Daliniai = nepilni. Įvertinta = modelio įvertis. Imituota = demonstracinės reikšmės.',
    ledger: 'Išsamus duomenų registras (šaltiniai ir detalės)',
    thLayer: 'Sluoksnis', thStatus: 'Būsena', thSource: 'Šaltinis ir detalės',
    people: 'gyv.', arrives: 'Atvyks', battery: 'baterija iki', onTime: 'laiku', late: 'per vėlu',
    verified: 'Patikrinta', unverified: 'Nepatikrinta',
    noDispatch: 'Ekipažų maršrutų nėra.',
    bfTitle: 'Vienos lapo gyvenvietės santrauka',
    bfBack: 'Grįžti į žemėlapį',
    bfNotFound: 'Gyvenvietė duomenyse nerasta; rodoma rajono santrauka.',
    bfHead: (name) => `Gyvenvietės santrauka: ${name}`,
    bfSub: (place, pop, rank, n) => `${place} · ${pop} gyv. · ${rank} vieta iš ${n} gyvenviečių`,
    bfHeadline: (name, no, plan, med) => `Be pagalbos ${name} per 24 val. su tikimybe ${no} gali likti be mobiliojo ryšio${med ? `, dažniausiai maždaug nuo ${med.replace(/\.$/, '')}` : ''}. ${plan ? `Su remonto ekipažų planu tikimybė – ${plan}.` : ''}`,
    bfHeadlineNone: (name) => `${name}: modelyje per 24 val. ryšio praradimas nenumatytas.`,
    bfKpiNo: 'Tikimybė be ryšio (24 val.)', bfKpiNoSub: 'be pagalbos',
    bfKpiPlan: 'Su remonto planu', bfKpiPlanSub: 'modelio įvertis, be ryšio (24 val.)',
    bfKpiStart: 'Tikėtinas atjungimo laikas', bfKpiStartSub: 'mediana, be pagalbos',
    bfKpiMasts: 'Aptarnaujantys bokštai', bfKpiMastsSub: 'bet kurio operatoriaus',
    bfChartTitle: 'Tikimybė be ryšio pagal valandas', bfChartNo: 'be pagalbos', bfChartPlan: 'su planu',
    bfAlertTitle: 'Įspėjimas šiai gyvenvietei',
    bfAlertNone: 'Modelyje šiai gyvenvietei EWSS įspėjimas nerengtas.',
    bfAlertSim: 'Galileo EWSS dar neveikia; tekstas – juodraštis.',
    bfCrewTitle: 'Remonto ekipažai',
    bfCrewLine: (on, n) => `${on} iš ${n} remonto ekipažų atvyksta į bokštą laiku, kol neišseko baterija. Ekipažai aptarnauja bokštus, o ne gyvenvietes, o duomenyse nenurodyta, kuris ekipažas dirba šioje gyvenvietėje.`,
    bfCrewNone: 'Duomenyse ekipažų maršrutų nėra.',
    bfProvTitle: 'Ar galima pasitikėti šiais skaičiais?',
    bfHours: 'val.',
  },
};

const t = (k) => (STR[state.lang] || STR.en)[k] || STR.en[k] || k;
const badge = (v) => { const status = ['REAL','PARTIAL','INFERRED','SIMULATED'].includes(v.status) ? v.status : 'SIMULATED'; return h('span', { className:`badge ${status}` }, cap(status)); };
const hourLabel = (x) => (x == null ? '–' : `T+${Number(x).toLocaleString(state.lang, { maximumFractionDigits: 1 })} ${t('bfHours')}`);
const pct = (x) => `${Math.round((Number(x) || 0) * 100)}%`;
const cap = (s) => String(s).charAt(0) + String(s).slice(1).toLowerCase();

function initLang() {
  const q = new URLSearchParams(location.hash.replace(/^#/, ''));
  const hLang = q.get('lang');
  briefId = q.get('v');
  if (hLang === 'lt' || hLang === 'en') state.lang = hLang;
  else {
    try {
      const s = localStorage.getItem('lang');
      if (s === 'lt' || s === 'en') state.lang = s;
    } catch { /* ignore */ }
  }
}

function renderMapSnapshot() {
  const svg = document.getElementById('mapSnapSvg');
  const { D } = state;
  if (!svg || !D.meta || !D.meta.bbox) return;
  const [w, s, e, n] = D.meta.bbox;
  const W = 420; const H = 250; const pad = 12;
  const px = (lon) => pad + ((lon - w) / Math.max(1e-6, e - w)) * (W - 2 * pad);
  const py = (lat) => pad + ((n - lat) / Math.max(1e-6, n - s)) * (H - 2 * pad);
  const linePath = (coords) => coords.map(([x, y], i) => `${i ? 'L' : 'M'}${px(x).toFixed(1)},${py(y).toFixed(1)}`).join('');
  let out = `<rect width="${W}" height="${H}" rx="8" fill="#F3EBDF"/>`;
  if (D.routes) {
    for (const f of D.routes.features) {
      const g = f.geometry;
      if (!g) continue;
      const parts = g.type === 'MultiLineString' ? g.coordinates : [g.coordinates];
      for (const c of parts) out += `<path d="${linePath(c)}" fill="none" stroke="#2B746E" stroke-width="1.8" opacity="0.8"/>`;
    }
  }
  if (D.blocked) {
    for (const f of D.blocked.features) {
      const g = f.geometry;
      if (!g) continue;
      const parts = g.type === 'MultiLineString' ? g.coordinates : [g.coordinates];
      for (const c of parts) out += `<path d="${linePath(c)}" fill="none" stroke="#6B3FA0" stroke-width="2" stroke-dasharray="3 3"/>`;
    }
  }
  if (D.villages) {
    for (const f of D.villages.features) {
      const [lon, lat] = f.geometry.coordinates;
      const p = f.properties.p_silent_24h || 0;
      const r = Math.max(2.5, Math.min(6, Math.sqrt(f.properties.population || 10) * 0.14));
      out += `<circle cx="${px(lon).toFixed(1)}" cy="${py(lat).toFixed(1)}" r="${r.toFixed(1)}" fill="${ramp(p)}" stroke="#2B2622" stroke-width="0.5"/>`;
    }
  }
  if (D.depots) {
    for (const f of D.depots.features) {
      const [lon, lat] = f.geometry.coordinates;
      out += `<rect x="${(px(lon) - 3).toFixed(1)}" y="${(py(lat) - 3).toFixed(1)}" width="6" height="6" fill="#4A5560" stroke="#fff" stroke-width="1"/>`; // slate stations: red is village risk only (UI_PLAN §4.2)
    }
  }
  svg.innerHTML = out;
}

function render() {
  const { D } = state;
  const meta = D.meta;
  if (!meta) return;
  document.getElementById('dataCredits').textContent = dataCredits(meta);
  document.documentElement.lang = state.lang;
  document.getElementById('repTitle').textContent = t('title');
  document.getElementById('backBtn').textContent = t('back');
  document.getElementById('printBtn').textContent = t('print');
  document.getElementById('langBtn').textContent = state.lang === 'en' ? 'LT' : 'EN';
  document.getElementById('eyebrowShort').textContent = t('inShort');
  document.getElementById('chartTitle').textContent = t('chartTitle');
  document.getElementById('mapTitle').textContent = t('mapTitle');
  document.getElementById('villTitle').textContent = t('villTitle');
  document.getElementById('villSub').textContent = t('villSub');
  document.getElementById('crewTitle').textContent = t('crewTitle');
  document.getElementById('crewSub').textContent = t('crewSub');
  document.getElementById('nodesTitle').textContent = t('nodesTitle');
  document.getElementById('provTitle').textContent = t('provTitle');
  document.getElementById('provSub').textContent = t('provSub');
  document.getElementById('ledgerSummary').textContent = t('ledger');
  document.getElementById('thLayer').textContent = t('thLayer');
  document.getElementById('thStatus').textContent = t('thStatus');
  document.getElementById('thSource').textContent = t('thSource');

  document.getElementById('metaSub').textContent =
    `${areaName(meta.area)} · ${stormName(meta.storm)} · ${fmtN(meta.simulations || 0)} ${state.lang === 'lt' ? 'simuliacijų' : 'simulations'} · ${String(meta.generated_utc || '').slice(0, 19).replace('T', ' ')} UTC`;

  const peakNo = meta.peak_people_without_112 ? meta.peak_people_without_112.no_plan : Math.max(...(meta.expected_people_without_112 || [0]));
  const peakPlan = meta.peak_people_without_112 ? meta.peak_people_without_112.plan : null;
  if (meta.peak_people_without_112) {
    document.getElementById('summary').hidden = false;
    document.getElementById('summaryText').textContent = state.lang === 'lt'
      ? `Be pagalbos piko metu iki ${fmtN(peakNo)} gyventojų gali likti be mobiliojo ryšio. Su remonto ekipažų planu šis skaičius sumažėja iki ${fmtN(peakPlan)} (ryšį išlaiko ${fmtN(meta.people_kept_connected ?? 0)} žmonių).`
      : `Without help, up to ${fmtN(peakNo)} people could be without mobile signal at the worst moment. With the repair-crew plan, that drops to ${fmtN(peakPlan)} (${fmtN(meta.people_kept_connected ?? 0)} kept connected).`;
    const old = document.getElementById('reportIntervals');
    if (old) old.remove();
    const intervals = intervalSummary(meta, state.lang === 'lt');
    if (intervals) { intervals.id = 'reportIntervals'; document.getElementById('summary').append(intervals); }
  }

  const vs = D.villages ? D.villages.features.map((f) => f.properties) : [];
  const highRisk = vs.filter((v) => v.p_silent_24h > 0.5).length;
  const legs = D.routes ? D.routes.features.map((f) => f.properties) : [];
  const onTime = legs.filter((l) => l.on_time).length;

  document.getElementById('kpis').innerHTML = [
    ['bad', fmtN(peakNo), t('kpiPeak'), t('kpiPeakSub')],
    ['good', fmtN(meta.people_kept_connected ?? 0), t('kpiSaved'), t('kpiSavedSub')],
    ['bad', String(highRisk), t('kpiVill'), t('kpiVillSub')],
    ['good', legs.length ? `${onTime}/${legs.length}` : '–', t('kpiCrews'), t('kpiCrewsSub')],
  ].map(([cls, v, l, s]) => `<div class="kpi ${cls}"><div class="v">${v}</div><div class="l">${l}</div><div class="sub">${s}</div></div>`).join('');

  renderTimelineChart();
  renderMapSnapshot();

  const top10 = vs.slice().sort(compareVillages).slice(0, 10);
  document.getElementById('villList').replaceChildren(...top10.map((p, i) => {
    const bar = h('span', { className:'bar' }); bar.style.background = ramp(p.p_silent_24h);
    return h('div', { className:'v-row' }, h('span', { className:'rank' }, String(i + 1)), bar, h('span', { className:'v-main' }, h('b', {}, String(p.name || '')), h('span', { className:'sub' }, `${fmtN(p.population)} ${t('people')}`)), h('span', { className:'v-when' }, h('b', {}, hourLabel(p.median_silent_start_h)), h('span', { className:'sub' }, `${(p.p_silent_24h * 100).toFixed(0)}%`)));
  }));

  const cards = legs.map((p) => {
    const auth = crewAuth(p.osnma);
    return h('div', { className:'crew' }, h('div', { className:'crew-head' }, h('span', {}, `${p.crew} → ${p.mast_id}`), h('span', { className:`badge ${auth.badge}`, title:p.osnma || '' }, auth.label)), h('div', { className:'sub' }, `${t('arrives')} ${hourLabel(p.arrive_h)} · ${t('battery')} ${hourLabel(p.deadline_h)} · ${p.on_time ? t('onTime') : t('late')}`));
  });
  document.getElementById('crewList').replaceChildren(...(cards.length ? cards : [h('div', { className:'sub' }, t('noDispatch'))]));

  if (Array.isArray(D.nodes) && D.nodes.length) {
    document.getElementById('nodesSection').hidden = false;
    document.querySelector('#nodesTable tbody').replaceChildren(...D.nodes.map((n) => h('tr', {}, h('td', {}, String(n.node_id || '')), h('td', {}, String(n.village_name || '–')), h('td', {}, n.mains ? 'ON' : 'OFF'), h('td', { className:'num' }, `${n.battery_pct}%`), h('td', {}, String(n.ts_utc || '')), h('td', {}, h('span', { className:`badge ${n.simulated ? 'SIMULATED' : 'REAL'}` }, n.simulated ? 'Simulated' : 'Live')))));
  }

  const provEntries = Object.entries(meta.provenance || {});
  document.getElementById('provChips').replaceChildren(...provEntries.map(([k, v]) => h('span', { className:'chip' }, layerName(k), ' ', badge(v))));
  document.querySelector('#provTable tbody').replaceChildren(...provEntries.map(([k, v]) => h('tr', {}, h('td', {}, layerName(k)), h('td', {}, badge(v)), h('td', {}, `${v.source || ''}${v.detail ? ' – ' + v.detail : ''}`))));

  const bv = briefId ? vs.find((p) => p.village_id === briefId) : null;
  document.getElementById('districtView').hidden = !!bv;
  document.getElementById('briefing').hidden = !bv;
  document.getElementById('backBtn').href = reportMapHref(state.lang, bv?.village_id);
  if (bv) renderBriefing(bv, vs, legs);
  else if (briefId) document.getElementById('metaSub').textContent += ` · ${t('bfNotFound')}`;
}

/** One-page briefing for one village (report.html#v=ID). Missing optional data degrades to a sentence. */
function renderBriefing(p, vs, legs) {
  const { D } = state;
  const sorted = vs.slice().sort(compareVillages);
  const rank = sorted.findIndex((v) => v.village_id === p.village_id) + 1;
  const med = p.median_silent_start_h == null ? null : hourLabel(p.median_silent_start_h);
  const hasPlan = p.p_silent_24h_plan != null;
  const no = pct(p.p_silent_24h);
  const planTxt = hasPlan ? pct(p.p_silent_24h_plan) : null;
  const placeName = { town: state.lang === 'lt' ? 'miestas' : 'town', village: state.lang === 'lt' ? 'kaimas' : 'village', hamlet: state.lang === 'lt' ? 'sodyba' : 'hamlet' }[p.place] || String(p.place || '');
  const name = String(p.name || '');
  document.getElementById('repTitle').textContent = t('bfHead')(name);
  document.getElementById('bfEyebrow').textContent = t('bfTitle');
  document.getElementById('bfSub').textContent = t('bfSub')(placeName, fmtN(p.population || 0), rank, sorted.length);
  document.getElementById('bfHeadline').textContent = (p.p_silent_24h || 0) > 0 ? t('bfHeadline')(name, no, planTxt, med) : t('bfHeadlineNone')(name);
  document.getElementById('bfChartTitle').textContent = t('bfChartTitle');
  document.getElementById('bfAlertTitle').textContent = t('bfAlertTitle');
  document.getElementById('bfCrewTitle').textContent = t('bfCrewTitle');
  document.getElementById('bfProvTitle').textContent = t('bfProvTitle');

  const kpi = (cls, v, l, s) => `<div class="kpi ${cls}"><div class="v">${v}</div><div class="l">${l}</div><div class="sub">${s}</div></div>`;
  document.getElementById('bfKpis').innerHTML = [
    kpi('bad', no, t('bfKpiNo'), t('bfKpiNoSub')),
    kpi('good', planTxt ?? '–', t('bfKpiPlan'), t('bfKpiPlanSub')),
    kpi('', med || '–', t('bfKpiStart'), t('bfKpiStartSub')),
    kpi('', String(p.n_masts_covering ?? '–'), t('bfKpiMasts'), t('bfKpiMastsSub')),
  ].join('');

  // hourly chance without help (solid) and with plan (dashed)
  const W = 360; const H = 120; const pad = 8;
  const xs = (i, n) => pad + (i / Math.max(1, n - 1)) * (W - 2 * pad);
  const ys = (v) => H - pad - Math.max(0, Math.min(1, Number(v) || 0)) * (H - 2 * pad);
  const path = (arr) => arr.map((v, i) => `${i ? 'L' : 'M'}${xs(i, arr.length).toFixed(1)},${ys(v).toFixed(1)}`).join('');
  let out = `<line x1="${pad}" x2="${W - pad}" y1="${ys(0.5)}" y2="${ys(0.5)}" style="stroke:var(--line)" stroke-dasharray="2 3"/>`;
  if (Array.isArray(p.p_series)) out += `<path d="${path(p.p_series)}" fill="none" style="stroke:var(--primary)" stroke-width="2.5"/>`;
  if (Array.isArray(p.p_series_plan)) out += `<path d="${path(p.p_series_plan)}" fill="none" style="stroke:var(--good)" stroke-width="2" stroke-dasharray="5 3"/>`;
  document.getElementById('bfSeries').innerHTML = out;
  document.getElementById('bfChartLegend').textContent = `${t('bfChartNo')} — · ${t('bfChartPlan')} - - · T+0 … T+${(p.p_series || []).length - 1} ${t('bfHours')}`;

  const al = (D.alerts || []).find((a) => a && a.area && a.area.village_id === p.village_id);
  const alertEl = document.getElementById('bfAlert');
  if (!al) {
    alertEl.replaceChildren(h('div', { className:'sub' }, t('bfAlertNone')));
  } else {
    const text = state.lang === 'lt' ? (al.instruction_lt || al.instruction_en) : (al.instruction_en || al.instruction_lt);
    const nodes = [h('div', { className:'sub' }, h('span', { className:'badge SIMULATED' }, 'Simulated'), ` ${t('bfAlertSim')}`), h('p', {}, String(text || ''))];
    if (al.camf_hex) nodes.push(h('div', { className:'sub' }, 'CAMF hex: ', h('code', {}, String(al.camf_hex))));
    alertEl.replaceChildren(...nodes);
  }

  const onTime = legs.filter((l) => l.on_time).length;
  document.getElementById('bfCrew').textContent = legs.length ? t('bfCrewLine')(onTime, legs.length) : t('bfCrewNone');

  const provEntries = Object.entries(D.meta.provenance || {});
  document.getElementById('bfChips').replaceChildren(...provEntries.map(([k, v]) => h('span', { className:'chip' }, layerName(k), ' ', badge(v))));
}

(async () => {
  initLang();
  // a hash-only change (e.g. another village's briefing link) does not reload the page
  const loadedBase = dataBase();
  window.addEventListener('hashchange', () => {
    if (dataBase() !== loadedBase) { location.reload(); return; }
    initLang();
    render();
  });
  document.getElementById('langBtn').addEventListener('click', () => {
    state.lang = state.lang === 'en' ? 'lt' : 'en';
    const q = new URLSearchParams(location.hash.slice(1));
    q.set('lang', state.lang);
    history.replaceState(null, '', '#' + q.toString());
    try { localStorage.setItem('lang', state.lang); } catch { /* ignore */ }
    render();
  });
  await loadData(state.D, ['meta', 'villages', 'masts', 'routes', 'depots', 'blocked', 'nodes', 'alerts']);
  if (!state.D.meta) {
    document.getElementById('metaSub').textContent = 'No data/meta.json found.';
    return;
  }
  render();
})();
