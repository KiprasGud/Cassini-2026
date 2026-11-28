/* Printable A4 storm summary (web/report.html) sharing state, data loader, i18n, and timeline chart. */
import { state, ramp } from './state.js';
import { loadData } from './data.js';
import { renderTimelineChart } from './chart.js';

const STR = {
  en: {
    title: 'Storm summary for emergency planners',
    back: 'Back to map',
    print: 'Print / Save PDF',
    inShort: 'In short',
    kpiPeak: 'Peak without 112',
    kpiPeakSub: 'without dispatch plan',
    kpiSaved: 'Kept connected',
    kpiSavedSub: 'people with repair plan',
    kpiVill: 'Villages at risk',
    kpiVillSub: 'P(24 h) > 50%',
    kpiCrews: 'Crews on time',
    kpiCrewsSub: 'before battery runs out',
    chartTitle: 'People without 112 over time',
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
  },
  lt: {
    title: 'Audros santrauka ekstremaliųjų situacijų planuotojams',
    back: 'Grįžti į žemėlapį',
    print: 'Spausdinti / PDF',
    inShort: 'Trumpai',
    kpiPeak: 'Pikas be 112',
    kpiPeakSub: 'be remonto plano',
    kpiSaved: 'Išlaiko ryšį',
    kpiSavedSub: 'gyv. su remonto planu',
    kpiVill: 'Rizikos gyvenvietės',
    kpiVillSub: 'P(24 val.) > 50 %',
    kpiCrews: 'Ekipažai laiku',
    kpiCrewsSub: 'kol neišseko baterijos',
    chartTitle: 'Kiek žmonių lieka be 112 laikui bėgant',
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
  },
};

const t = (k) => (STR[state.lang] || STR.en)[k] || STR.en[k] || k;
const cap = (s) => String(s).charAt(0) + String(s).slice(1).toLowerCase();

function initLang() {
  const q = new URLSearchParams(location.hash.replace(/^#/, ''));
  const hLang = q.get('lang');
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
      out += `<rect x="${(px(lon) - 3).toFixed(1)}" y="${(py(lat) - 3).toFixed(1)}" width="6" height="6" fill="#B8472F" stroke="#fff" stroke-width="1"/>`;
    }
  }
  svg.innerHTML = out;
}

function render() {
  const { D } = state;
  const meta = D.meta;
  if (!meta) return;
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
    `${meta.area} · ${meta.storm} · ${meta.simulations} simulations · ${String(meta.generated_utc || '').slice(0, 19).replace('T', ' ')} UTC`;

  const peakNo = meta.peak_people_without_112 ? meta.peak_people_without_112.no_plan : Math.max(...(meta.expected_people_without_112 || [0]));
  const peakPlan = meta.peak_people_without_112 ? meta.peak_people_without_112.plan : null;
  if (meta.peak_people_without_112) {
    document.getElementById('summary').hidden = false;
    document.getElementById('summaryText').textContent = state.lang === 'lt'
      ? `Be pagalbos piko metu iki ${peakNo.toLocaleString()} gyventojų gali likti be 112 ryšio. Su remonto ekipažų planu šis skaičius sumažėja iki ${peakPlan.toLocaleString()} (ryšį išlaiko ${(meta.people_kept_connected ?? 0).toLocaleString()} žmonių).`
      : `Without help, up to ${peakNo.toLocaleString()} people could be unable to call 112 at the worst moment. With the repair-crew plan, that drops to ${peakPlan.toLocaleString()} (${(meta.people_kept_connected ?? 0).toLocaleString()} kept connected).`;
  }

  const vs = D.villages ? D.villages.features.map((f) => f.properties) : [];
  const highRisk = vs.filter((v) => v.p_silent_24h > 0.5).length;
  const legs = D.routes ? D.routes.features.map((f) => f.properties) : [];
  const onTime = legs.filter((l) => l.on_time).length;

  document.getElementById('kpis').innerHTML = [
    ['bad', peakNo.toLocaleString(), t('kpiPeak'), t('kpiPeakSub')],
    ['good', (meta.people_kept_connected ?? 0).toLocaleString(), t('kpiSaved'), t('kpiSavedSub')],
    ['bad', String(highRisk), t('kpiVill'), t('kpiVillSub')],
    ['good', legs.length ? `${onTime}/${legs.length}` : '–', t('kpiCrews'), t('kpiCrewsSub')],
  ].map(([cls, v, l, s]) => `<div class="kpi ${cls}"><div class="v">${v}</div><div class="l">${l}</div><div class="sub">${s}</div></div>`).join('');

  renderTimelineChart();
  renderMapSnapshot();

  const top10 = vs.slice().sort((a, b) => b.priority - a.priority || b.population - a.population).slice(0, 10);
  document.getElementById('villList').innerHTML = top10.map((p, i) => (
    `<div class="v-row"><span class="rank">${i + 1}</span><span class="bar" style="background:${ramp(p.p_silent_24h)}"></span>`
    + `<span class="v-main"><b>${p.name}</b><span class="sub">${p.population.toLocaleString()} ${t('people')}</span></span>`
    + `<span class="v-when"><b>${p.median_silent_start_h == null ? '–' : 'T+' + Math.round(p.median_silent_start_h) + ' h'}</b>`
    + `<span class="sub">${(p.p_silent_24h * 100).toFixed(0)}%</span></span></div>`
  )).join('');

  document.getElementById('crewList').innerHTML = legs.map((p) => {
    const bad = String(p.osnma || '').startsWith('FAILED');
    return `<div class="crew"><div class="crew-head"><span>${p.crew} → ${p.mast_id}</span>`
      + `<span class="badge ${bad ? 'SIMULATED' : 'REAL'}">${bad ? t('unverified') : t('verified')}</span></div>`
      + `<div class="sub">${t('arrives')} T+${p.arrive_h} h · ${t('battery')} T+${p.deadline_h} h · ${p.on_time ? t('onTime') + ' ✔' : t('late') + ' ✖'}</div></div>`;
  }).join('') || `<div class="sub">${t('noDispatch')}</div>`;

  if (Array.isArray(D.nodes) && D.nodes.length) {
    document.getElementById('nodesSection').hidden = false;
    document.querySelector('#nodesTable tbody').innerHTML = D.nodes.map((n) => (
      `<tr><td>${n.node_id}</td><td>${n.village_name || '–'}</td><td>${n.mains ? 'ON' : 'OFF'}</td>`
      + `<td class="num">${n.battery_pct}%</td><td>${n.ts_utc}</td>`
      + `<td><span class="badge ${n.simulated ? 'SIMULATED' : 'REAL'}">${n.simulated ? 'Simulated' : 'Live'}</span></td></tr>`
    )).join('');
  }

  const provEntries = Object.entries(meta.provenance || {});
  document.getElementById('provChips').innerHTML = provEntries.map(([k, v]) => (
    `<span class="chip">${k.replace(/_/g, ' ')} <span class="badge ${v.status}">${cap(v.status)}</span></span>`
  )).join('');
  document.querySelector('#provTable tbody').innerHTML = provEntries.map(([k, v]) => (
    `<tr><td>${k.replace(/_/g, ' ')}</td><td><span class="badge ${v.status}">${cap(v.status)}</span></td>`
    + `<td>${v.source}${v.detail ? ' – ' + v.detail : ''}</td></tr>`
  )).join('');
}

(async () => {
  initLang();
  document.getElementById('langBtn').addEventListener('click', () => {
    state.lang = state.lang === 'en' ? 'lt' : 'en';
    try { localStorage.setItem('lang', state.lang); } catch { /* ignore */ }
    render();
  });
  await loadData(state.D, ['meta', 'villages', 'masts', 'routes', 'depots', 'blocked', 'nodes']);
  if (!state.D.meta) {
    document.getElementById('metaSub').textContent = 'No data/meta.json found.';
    return;
  }
  render();
})();
