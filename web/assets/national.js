/* National view (PLAN_V2 A7): municipality choropleth, municipality picker, Lithuania-wide fire stations and
   totals. Optional: the page works unchanged when web/data/national.json is absent (district mode). */
import { areaName, stormName } from './labels.js';
import { state, ramp } from './state.js';
import { tr } from './i18n.js';
import { h, onSelectCommit } from './dom.js';
import { num } from './popup.js';
import { getJson } from './state.js';
import { DETAIL_SLUG, ALL_LT } from './source.js';

export { DETAIL_SLUG, ALL_LT };
const CHORO_MAX_ZOOM = 9; // below this zoom the choropleth is filled; above it only outlines stay

const esc = (s) => String(s ?? '').replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const byslug = () => Object.fromEntries(((state.D.national || {}).municipalities || []).map((r) => [r.slug, r]));

/** Share of a municipality's people expected without mobile signal at the hour shown (falls back to the peak). */
function shareAt(row, t) {
  if (!row || !row.population) return null;
  // live forecast: every municipality has its own T+0 (its storm onset), so colour by the forecast peak
  if (row.forecast_status) return ((row.peak_people_without_112 || {})[state.usePlan ? 'plan' : 'no_plan'] || 0) / row.population;
  const s = row[state.usePlan ? 'expected_people_without_112_plan' : 'expected_people_without_112'];
  const v = s && s[t] !== undefined ? s[t] : (row.peak_people_without_112 || {}).no_plan;
  return v === undefined || v === null ? null : v / row.population;
}

/** True when the page can open this municipality: it was modelled in the data shown (or All Lithuania). */
export function openable(slug) {
  if (slug === ALL_LT) return true;
  if (slug === DETAIL_SLUG && state.mode === 'storm') return true;
  const row = byslug()[slug];
  return Boolean(row && row.status === 'ok');
}

export const STATUS_FILL = { warning: '#C2412F', watch: '#D9A441', calm: '#9DB89A', unknown: '#BDB5AA' };
const wxOf = (row) => (row && row.wx) || row || {};

/** Reload the page on another municipality (every panel, chart and layer is built from one dataset). */
export function selectMuni(slug) {
  if (!openable(slug)) return;
  const q = new URLSearchParams(location.hash.replace(/^#/, ''));
  if (!slug || (slug === DETAIL_SLUG && state.mode !== 'live')) q.delete('m'); else q.set('m', slug);
  q.delete('v');
  q.delete('t');
  location.hash = q.toString();
  location.reload();
}

function muniTooltip(p, row) {
  const peak = row && row.peak_people_without_112 ? row.peak_people_without_112.no_plan : null;
  const share = shareAt(row, state.t);
  const w = row && row.wx;
  const st = w ? w.forecast_status : row && row.forecast_status;
  const pAny = w ? w.p_storm_any : row && row.p_storm_any;
  const gust = w ? w.forecast_peak_gust_ms : row && row.forecast_peak_gust_ms;
  return `<b>${esc(p.name)}</b>${p.detail ? ` · <i>${tr('natDetail')}</i>` : ''}<br>`
    + (st ? `${tr('hitStatus')}: ${tr('st_' + st)}`
      + (pAny != null ? ` · ${num(pAny * 100)} % ${tr('stOfForecasts')}` : '')
      + (gust != null ? ` · ${tr('wxGust')} ${num(gust, 1)}` : '') + '<br>' : '')
    + (row && row.status === 'ok'
      ? (row.forecast_status ? '' : `${tr('natAtHour')} T+${state.t}: ${num(share === null ? 0 : share * 100, 1)} %<br>`)
        + `${tr('natPeak')}: ${num(peak)}<br>${tr('natMastsRisk')}: ${num(row.masts_at_risk)} / ${num(row.masts)}`
      : tr(row && row.forecast_status ? 'natNotModelled' : 'natNotRun'));
}

/* ---------- Lithuania-wide layers (web/data/lt/*, national.json `layers`) ----------
   Every municipality's villages, masts, crew routes, lines at risk and blocked roads, so the whole country
   shows the same information. The open municipality is drawn by its detailed layers, so its copy here is
   left out. Hourly series are text, one character per hour: (code - 48) / 50 = probability. */
const LT_MIN_ZOOM = { villages: 8, lines: 8, blocked: 9, masts: 0, routes: 8 };
export const LT_MAX_ZOOM = 9; // the district view opens at zoom 9 (1366 and 1920 px wide)
const seriesAt = (s, t) => (s && s.length > t ? (s.charCodeAt(t) - 48) / 50 : 0);
const ltSeries = (p) => (state.usePlan && p.pp !== undefined ? p.pp : p.p);
const own = (p) => !state.allLt && p.slug === (state.muni || DETAIL_SLUG);
const muniName = (slug) => ((byslug()[slug] || {}).name || slug || '').replace(' savivaldybė', '');
const openLink = (slug) => (openable(slug) ? `<br><a href="#" class="lt-open" data-slug="${esc(slug)}">${tr('natOpen')} ${esc(muniName(slug))} →</a>` : '');

function ltPopup(kind, p) {
  const t = state.t;
  const pct = (v) => `${num((v || 0) * 100, 0)} %`;
  let body = '';
  if (kind === 'villages') {
    body = `<b>${esc(p.name)}</b> · ${esc(p.place)}<br>${tr('natPopulation')}: ${num(p.population)}`
      + `<br>${tr('natNo112')} T+${t}: ${pct(seriesAt(ltSeries(p), t))} · 24 h: ${pct(p.p_silent_24h)}`;
  } else if (kind === 'masts') {
    body = `<b>${esc(p.mast_id)}</b> · ${esc(p.operator)} (${esc(p.source)})<br>${tr('natOff')} T+${t}: ${pct(seriesAt(ltSeries(p), t))}`
      + ` · ${tr('natBattery')}: ${num(p.battery_h, 1)} h`;
  } else if (kind === 'routes') {
    body = `<b>${esc(p.crew)}</b> → ${esc(p.mast_id)}<br>${esc(p.depot)}<br>${tr('natArrive')} T+${num(p.arrive_h, 1)} h`
      + ` · ${tr('natDeadline')} T+${num(p.deadline_h, 1)} h${p.on_time ? '' : ' ⚠'}`;
  } else if (kind === 'lines') {
    body = `<b>${esc(p.vclass)}</b> p_fail ${pct(p.p_fail)} (P10–P90 ${pct(p.p_fail_p10)}–${pct(p.p_fail_p90)})`
      + `<br>${tr('natGust')} ${num(p.gust, 1)} m/s · ${tr('natForest')} ${pct(p.forest)}`;
  } else {
    body = `<b>${esc(p.kind)}</b><br>p ${pct(p.p_block)} · ${tr('natCleared')} ${num(p.cleared_by_h, 0)} h`;
  }
  return `${body}<br><i>${esc(muniName(p.slug))}</i>${openLink(p.slug)}`;
}

const LINE_COL = (p) => (p >= 0.1 ? '#8E2A20' : p >= 0.05 ? '#C2412F' : '#D9824F');
const LT_STYLE = {
  villages: (p) => {
    const v = seriesAt(ltSeries(p), state.t);
    const k = state.map.getZoom() >= 10 ? 1.6 : 1;
    return {
      radius: k * (p.population > 5000 ? 5 : p.population > 500 ? 3.5 : 2.2), weight: v >= 0.25 ? 1 : 0,
      color: '#2B2620', fillColor: ramp(v), fillOpacity: v >= 0.05 ? 0.95 : 0.55,
    };
  },
  masts: (p) => {
    const v = seriesAt(ltSeries(p), state.t);
    // hollow ring = mast on air; filled red = likely off air at this hour (villages are filled dots)
    return { radius: 4, weight: 2, color: v >= 0.2 ? '#8E2A20' : '#2F5E8C', fillColor: v >= 0.5 ? '#8E2A20' : v >= 0.2 ? '#D9824F' : '#FFFFFF', fillOpacity: 0.9 };
  },
  routes: (p) => ({ color: '#2B746E', weight: 1.6, opacity: 0.55, dashArray: p.on_time ? null : '5 5' }),
  lines: (p) => ({ color: LINE_COL(p.p_fail), weight: p.p_fail >= 0.05 ? 2 : 1.3, opacity: 0.8 }),
  blocked: (p) => ({
    color: p.kind === 'forecast' ? '#7A4A21' : '#6B3FA0', weight: 2, opacity: Math.max(0.35, Number(p.p_block) || 0.6),
    dashArray: p.kind === 's1_candidate' ? '4 4' : null,
  }),
};

function ltLayer(kind, fc) {
  const renderer = L.canvas({ padding: 0.3 });
  const point = kind === 'villages' || kind === 'masts';
  return L.geoJSON(fc, {
    filter: (f) => !own(f.properties),
    pointToLayer: point ? (f, ll) => L.circleMarker(ll, { renderer, ...LT_STYLE[kind](f.properties) }) : undefined,
    style: point ? undefined : (f) => ({ renderer, ...LT_STYLE[kind](f.properties) }),
    onEachFeature: (f, l) => {
      l.bindPopup(() => ltPopup(kind, f.properties));
      if (kind === 'villages') l.bindTooltip(() => `${esc(f.properties.name)}: ${num(seriesAt(ltSeries(f.properties), state.t) * 100, 0)} %`);
    },
  });
}

/** Load web/data/lt/* after the page is up (a few MB) and add them to the map and the layer control. */
async function loadLithuania() {
  const files = (state.D.national || {}).layers || {};
  const { map, layers } = state;
  const titles = { villages: 'natVillages', masts: 'natMasts', routes: 'natRoutes', lines: 'natLines', blocked: 'natBlocked' };
  await Promise.all(Object.entries(files).map(async ([kind, file]) => {
    const fc = await getJson((state.natBase || 'data/') + file);
    if (!fc || !fc.features) return;
    const layer = ltLayer(kind, fc);
    layers['lt_' + kind] = layer;
    let auto = false; // true while zoom (not the user) is adding/removing the layer
    const fit = () => {
      // above LT_MAX_ZOOM the view is the district: the rest of Lithuania would only add clutter (UI_PLAN §4.5)
      const want = map.getZoom() >= LT_MIN_ZOOM[kind] && map.getZoom() < LT_MAX_ZOOM && !layer.userOff;
      auto = true;
      if (want && !map.hasLayer(layer)) layer.addTo(map); else if (!want && map.hasLayer(layer)) map.removeLayer(layer);
      auto = false;
    };
    layer.on('remove', () => { if (!auto) layer.userOff = true; });
    layer.on('add', () => { if (!auto) layer.userOff = false; paintLithuania(); });
    map.on('zoomend', fit); fit();
    (state.natOverlays = state.natOverlays || []).push([() => tr(titles[kind]), layer]);
  }));
  paintLithuania();
  state.map.on('zoomend', paintLithuania);
  import('./map.js').then((m) => { m.rebuildLayerControl(); m.renderLegend(); });
}

/** Restyle the time-dependent Lithuania-wide layers (villages, masts) for the hour shown. */
function paintLithuania() {
  for (const kind of ['villages', 'masts']) {
    const L1 = state.layers['lt_' + kind];
    if (L1 && state.map.hasLayer(L1)) L1.eachLayer((l) => l.setStyle(LT_STYLE[kind](l.feature.properties)));
  }
}

/** Show a Lithuania-wide layer only while zoomed out past the district (UI_PLAN §4.5). A layer the user
    switches on or off in the layer control keeps that choice at every zoom. */
function gateByZoom(layer) {
  const map = state.map;
  let auto = false;
  const fit = () => {
    const want = layer.userOn || (map.getZoom() < LT_MAX_ZOOM && !layer.userOff);
    auto = true;
    if (want && !map.hasLayer(layer)) layer.addTo(map); else if (!want && map.hasLayer(layer)) map.removeLayer(layer);
    auto = false;
  };
  layer.on('remove', () => { if (!auto) { layer.userOff = true; layer.userOn = false; } });
  layer.on('add', () => { if (!auto) { layer.userOff = false; layer.userOn = true; } });
  map.on('zoomend', fit);
  fit();
}

/** Sentinel-1 for all of Lithuania (download/get_s1_national.py): forest damage plus before/after images. */
function s1Overlays() {
  const s = (state.D.national || {}).s1_images;
  if (!s) return [];
  const [d0, d1] = s.dates;
  const change = L.imageOverlay('data/' + s.change, s.bounds, { opacity: 0.9, className: 'lt-s1-change' });
  const out = [
    [() => tr('natS1Change'), change],
    [() => `${tr('natS1Pre')} (${d0})`, L.imageOverlay('data/' + s.pre, s.bounds, { opacity: 0.75 })],
    [() => `${tr('natS1Post')} (${d1})`, L.imageOverlay('data/' + s.post, s.bounds, { opacity: 0.75 })],
  ];
  gateByZoom(change);
  state.layers.ltS1 = change;
  return out;
}

/** Fill colour per municipality: share of people without mobile signal at hour t, on the village risk ramp
    (stretched x5, a municipality-wide share is much smaller than a village probability). */
export function paintNational(t) {
  const L1 = state.layers.municipalities;
  if (!L1) return;
  const rows = byslug();
  const far = state.map.getZoom() < CHORO_MAX_ZOOM;
  L1.eachLayer((l) => {
    const row = rows[l.feature.properties.slug];
    const s = shareAt(row, t);
    const current = !state.allLt && l.feature.properties.slug === (state.muni || DETAIL_SLUG);
    // no model numbers (calm, not run) but a forecast status: colour by the status, so a calm day is still a map
    const st = s === null && (wxOf(row).forecast_status || (row && row.forecast_status));
    l.setStyle({
      fillColor: st ? STATUS_FILL[st] || STATUS_FILL.unknown : s === null ? '#BDB5AA' : ramp(Math.min(1, s * 5)),
      fillOpacity: far ? (st ? 0.45 : s === null ? 0.15 : 0.6) : 0,
      color: current ? '#2B2620' : '#6E655B',
      weight: current ? 2.5 : 0.8,
      opacity: far || current ? 0.9 : 0.5,
    });
  });
  paintLithuania();
  renderNatBox(t);
}

/** "All of Lithuania" card next to the district numbers: national totals at hour t (plan-aware). */
function renderNatBox(t) {
  const n = state.D.national;
  const el = document.getElementById('natBox');
  if (!n || !el) return;
  const people = (n[state.usePlan ? 'expected_people_without_112_plan' : 'expected_people_without_112'] || [])[t] ?? 0;
  const masts = (n.expected_masts_down || [])[t] ?? 0;
  const crews = ((state.D.fireStations || {}).features || []).reduce((a, f) => a + (Number(f.properties.crews) || 0), 0);
  const peak = n.peak_people_without_112 || {};
  if (n.scope === 'forecast') {
    // each municipality has its own T+0 (its storm onset): show the forecast status and peaks, not one hour
    const c = (state.wx && state.wx.status_counts) || n.status_counts || {};
    el.innerHTML = `<div class="l">${tr('lgLithuania')} · ${tr('natFcTitle')}${state.wx ? ` · ${tr('fcNowBtn').replace('⟳ ', '')}` : ''}</div>`
      + `<div><span class="big">${num(c.warning || 0)}</span> ${tr('st_warning')} · <b>${num(c.watch || 0)}</b> ${tr('st_watch')} · ${num(c.calm || 0)} ${tr('st_calm')}</div>`
      + `<div>${tr('natFcPeak')}: ${num(peak.no_plan)} → ${num(peak.plan)} ${tr('natWithPlan')}</div>`
      + `<div class="sub">${tr('natFcNote')}</div>`;
    el.hidden = false;
    return;
  }
  el.innerHTML = `<div class="l">${tr('lgLithuania')} · T+${t} h${state.usePlan ? ` · ${tr('planOn')}` : ''}</div>`
    + `<div><span class="big">${num(people)}</span> ${tr('natPeopleNow')}</div>`
    + `<div>${num(masts, 0)} / ${num(n.masts)} ${tr('natMastsNow')} · ${num(crews)} ${tr('natCrews')}</div>`
    + `<div>${tr('natPeak')}: ${num(peak.no_plan)} → ${num(peak.plan)} ${tr('natWithPlan')} · ${num(n.municipalities_run)} ${tr('natMunis')}</div>`;
  el.hidden = false;
}

function stationColor(kind) { return kind === 'PGT' ? '#B8472F' : kind === 'UK' ? '#D9824F' : '#8C8174'; }

/** Build the national layers; returns [label function, layer] pairs for the layer control. */
export function buildNational() {
  const { D, layers, map } = state;
  const overlays = [];
  if (D.municipalities && D.national) {
    const rows = byslug();
    layers.municipalities = L.geoJSON(D.municipalities, {
      style: { weight: 0.8, fillOpacity: 0.6 },
      onEachFeature: (f, l) => {
        l.bindTooltip(() => muniTooltip(f.properties, rows[f.properties.slug]), { sticky: true });
        l.on('click', (e) => {
          const slug = f.properties.slug;
          if (!state.allLt && slug === (state.muni || DETAIL_SLUG)) return;
          if (openable(slug)) selectMuni(slug);
          else L.popup().setLatLng(e.latlng).setContent(muniTooltip(f.properties, byslug()[slug])).openOn(map);
        });
      },
    }).addTo(map);
    layers.municipalities.bringToBack();
    map.on('zoomend', () => paintNational(state.t));
    overlays.push([() => tr('natLayer'), layers.municipalities]);
    renderPicker();
    renderNationalBox();
    overlays.push(...s1Overlays());
    document.addEventListener('click', (e) => {
      const a = e.target.closest && e.target.closest('a.lt-open');
      if (a) { e.preventDefault(); selectMuni(a.dataset.slug); }
    });
    setTimeout(loadLithuania, 0);
  }
  if (D.fireStations && D.fireStations.features && D.fireStations.features.length) {
    layers.fireStations = L.geoJSON(D.fireStations, {
      pointToLayer: (f, ll) => L.circleMarker(ll, {
        radius: 4, color: '#FFFFFF', weight: 1, fillColor: stationColor(f.properties.kind), fillOpacity: 0.95,
      }),
      onEachFeature: (f, l) => l.bindPopup(() => {
        const p = f.properties;
        return `<b>${esc(p.name)}</b><br>${tr('kind' + (p.kind || 'other'))} · ${esc(p.municipality || '')}`
          + `<br>${tr('popCrews')}: ${num(p.crews)} · ${tr('popSource')}: ${esc(p.source)}`;
      }),
    });
    gateByZoom(layers.fireStations); // all of Lithuania, when zoomed out past the district
    overlays.push([() => tr('natStations'), layers.fireStations]);
  }
  return overlays;
}

export function renderPicker() {
  const sel = document.getElementById('muniPicker');
  if (!sel) return;
  const rows = [...state.D.national.municipalities].sort((a, b) => a.name.localeCompare(b.name, 'lt'));
  const all = h('option', { value: ALL_LT }, tr('allLt'));
  sel.replaceChildren(all, ...rows.map((r) => {
    const st = wxOf(r).forecast_status || r.forecast_status;
    const o = h('option', { value: r.slug }, r.name.replace(' savivaldybė', '')
      + (r.slug === DETAIL_SLUG && state.mode === 'storm' ? ` (${tr('natDetail')})` : '')
      + (state.mode === 'live' && st && st !== 'calm' ? ` · ${tr('st_' + st)}` : ''));
    if (!openable(r.slug)) o.disabled = true;
    return o;
  }));
  sel.value = state.allLt ? ALL_LT : state.muni || DETAIL_SLUG;
  sel.setAttribute('aria-label', tr('ariaMuni'));
  sel.hidden = false;
  onSelectCommit(sel, selectMuni);
}

/** One-line national summary under the scenario chip. */
export function renderNationalBox() {
  const n = state.D.national;
  const el = document.getElementById('scenario');
  if (!n || !el) return;
  const peak = n.peak_people_without_112 || {};
  el.title = `${tr('natTitle')}: ${num(n.municipalities_run)} / ${num(n.municipalities_total)} ${tr('natMunis')} · `
    + `${tr('natPeak')} ${num(peak.no_plan)} (${tr('planOn')}: ${num(peak.plan)}) · `
    + `${tr('natMastShare')} ${num((n.peak_mast_share || 0) * 100, 1)} %`;
  const detail = state.mode === 'storm' && !state.allLt && (state.muni || DETAIL_SLUG) === DETAIL_SLUG;
  el.textContent = `${state.allLt ? tr('allLt') : areaName(state.D.meta.area)} · ${stormName(state.D.meta.storm)}${detail ? ` · ${tr('natDetail')}` : ''}`;
}
