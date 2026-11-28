/* Client-side exports of the ranked village list and the dispatch plan (CSV and GeoJSON). Files carry provenance. */
import { state } from './state.js';
import { tr } from './i18n.js';
import { crewAuth } from './crew-auth.js';

/** Shared ranking used by the village panel, the report and the CSV/GeoJSON exports: priority, then population. */
export const compareVillages = (a, b) => (b.priority - a.priority) || (b.population - a.population);

const VILLAGE_COLUMNS = [
  'rank', 'village_id', 'name', 'place', 'population', 'n_masts_covering',
  'p_no_112_12h', 'p_no_112_24h', 'p_no_112_24h_plan', 'median_no_112_start_h', 'expected_no_112_h',
  'priority', 'forecast_status', 'population_status',
];

const DISPATCH_COLUMNS = [
  'seq', 'crew', 'depot', 'mast_id', 'operator', 'depart_h', 'arrive_h', 'deadline_h', 'on_time',
  'people_value', 'osnma', 'verified', 'plan_status',
];

/** RFC 4180 cell: quoted when needed; text starting with = + - @ is prefixed so spreadsheets do not run it as a formula. */
export function csvCell(v) {
  if (v === null || v === undefined) return '';
  let s = typeof v === 'number' ? (Number.isFinite(v) ? String(Math.round(v * 1000) / 1000) : '') : String(v);
  if (typeof v === 'string' && /^[=+\-@\t\r]/.test(s)) s = "'" + s;
  return /[",\r\n]/.test(s) ? '"' + s.replace(/"/g, '""') + '"' : s;
}

/** UTF-8 BOM so Excel reads Lithuanian letters correctly; comma separator (RFC 4180). */
export function toCsv(columns, rows) {
  const lines = [columns.join(',')];
  for (const r of rows) lines.push(columns.map((c) => csvCell(r[c])).join(','));
  return '﻿' + lines.join('\r\n') + '\r\n';
}

const provStatus = (key) => (state.D.meta && state.D.meta.provenance && state.D.meta.provenance[key] && state.D.meta.provenance[key].status) || 'UNKNOWN';

/** Scenario stamp used in file names and GeoJSON members. */
function scenario() {
  const m = state.D.meta || {};
  return { area: m.area || null, storm: m.storm || null, storm_start_utc: m.storm_start_utc || null, simulations: m.simulations ?? null, generated_utc: m.generated_utc || null };
}

const stamp = () => String(state.D.meta && state.D.meta.storm_start_utc || '').slice(0, 10) || 'scenario';

export function rankedVillageRows() {
  const feats = state.D.villages ? state.D.villages.features : [];
  const fs = provStatus('calibration');
  const ps = provStatus('population');
  return feats.map((f) => f.properties).slice().sort(compareVillages).map((p, i) => ({
    rank: i + 1,
    village_id: p.village_id,
    name: p.name,
    place: p.place,
    population: p.population,
    n_masts_covering: p.n_masts_covering,
    p_no_112_12h: p.p_silent_12h,
    p_no_112_24h: p.p_silent_24h,
    p_no_112_24h_plan: p.p_silent_24h_plan,
    median_no_112_start_h: p.median_silent_start_h,
    expected_no_112_h: p.expected_silent_h,
    priority: p.priority,
    forecast_status: fs,
    population_status: ps,
  }));
}

export function dispatchRows() {
  const feats = state.D.routes ? state.D.routes.features : [];
  const planStatus = provStatus('dispatch_effect');
  return feats.map((f) => f.properties).slice().sort((a, b) => (a.seq ?? 0) - (b.seq ?? 0)).map((p) => {
    const osnma = String(p.osnma || '');
    return {
      seq: p.seq, crew: p.crew, depot: p.depot, mast_id: p.mast_id, operator: p.operator,
      depart_h: p.depart_h, arrive_h: p.arrive_h, deadline_h: p.deadline_h,
      on_time: p.on_time ? 'yes' : 'no',
      people_value: p.people_value,
      osnma,
      verified: crewAuth(osnma).verified ? 'yes' : 'no',
      plan_status: planStatus,
    };
  });
}

function fileName(kind, ext) { return `mobile-signal-${kind}-${stamp()}.${ext}`; }

/** Trigger a browser download of `text`. */
export function download(name, text, mime) {
  const blob = new Blob([text], { type: mime });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url; a.download = name; a.rel = 'noopener';
  document.body.appendChild(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

/** GeoJSON with the same fields as the CSV, plus provenance and scenario as top-level members. */
function geojsonFor(features, kind) {
  const m = state.D.meta || {};
  return JSON.stringify({
    type: 'FeatureCollection',
    name: kind,
    scenario: scenario(),
    provenance: m.provenance || {},
    note: 'Model outputs for emergency planning. Each layer’s status is in provenance; INFERRED/SIMULATED values are not measurements.',
    features,
  }, null, 2);
}

export function villagesGeoJson() {
  const rows = rankedVillageRows();
  const byId = new Map(rows.map((r) => [r.village_id, r]));
  const feats = (state.D.villages ? state.D.villages.features : []).map((f) => {
    const row = byId.get(f.properties.village_id) || {};
    const props = {};
    for (const c of VILLAGE_COLUMNS) props[c] = row[c] ?? null;
    return { type: 'Feature', geometry: f.geometry, properties: props };
  }).sort((a, b) => (a.properties.rank ?? 0) - (b.properties.rank ?? 0));
  return geojsonFor(feats, 'villages');
}

export function dispatchGeoJson() {
  const rows = dispatchRows();
  const byKey = new Map(rows.map((r) => [`${r.seq}|${r.crew}|${r.mast_id}`, r]));
  const feats = (state.D.routes ? state.D.routes.features : []).map((f) => {
    const p = f.properties;
    const row = byKey.get(`${p.seq}|${p.crew}|${p.mast_id}`) || {};
    const props = {};
    for (const c of DISPATCH_COLUMNS) props[c] = row[c] ?? null;
    return { type: 'Feature', geometry: f.geometry, properties: props };
  });
  return geojsonFor(feats, 'dispatch');
}

/** Wire the four export buttons; a button is disabled when its source file is missing. */
export function wireExports() {
  const { D } = state;
  const hasVill = !!(D.villages && D.villages.features && D.villages.features.length);
  const hasRoutes = !!(D.routes && D.routes.features);
  const bind = (id, enabled, action) => {
    const el = document.getElementById(id);
    if (!el) return;
    el.disabled = !enabled;
    el.addEventListener('click', action);
  };
  bind('exportVillCsv', hasVill, () => download(fileName('villages', 'csv'), toCsv(VILLAGE_COLUMNS, rankedVillageRows()), 'text/csv;charset=utf-8'));
  bind('exportVillGeo', hasVill, () => download(fileName('villages', 'geojson'), villagesGeoJson(), 'application/geo+json;charset=utf-8'));
  bind('exportCrewCsv', hasRoutes, () => download(fileName('dispatch', 'csv'), toCsv(DISPATCH_COLUMNS, dispatchRows()), 'text/csv;charset=utf-8'));
  bind('exportCrewGeo', hasRoutes, () => download(fileName('dispatch', 'geojson'), dispatchGeoJson(), 'application/geo+json;charset=utf-8'));
}

/** Applies translated labels to the export buttons (called from applyLang). */
export function applyExportLabels() {
  const labels = {
    exportVillCsv: tr('exportVillCsv'), exportVillGeo: tr('exportVillGeo'),
    exportCrewCsv: tr('exportCrewCsv'), exportCrewGeo: tr('exportCrewGeo'),
  };
  for (const [id, text] of Object.entries(labels)) {
    const el = document.getElementById(id);
    if (el) { el.textContent = text; el.setAttribute('aria-label', text); }
  }
}
