/* "Forecast now" in the browser: the 7-day weather and the Calm / Watch / Warning status of every municipality,
   fetched straight from Open-Meteo (no server, no account). Same grid, thresholds and rules as
   download/get_forecast.py, so the statuses match a run_forecast.py run fetched at the same hour.
   shortcut: area = municipality bounding box (Python uses each area profile's bbox); keep the rules below in sync
   with get_forecast.py (ONSET_MS, WARN_*, WATCH_P, PRE_H, HOURS, grids) - ui-check.cjs tests the pure rules.
   Only the weather is new: villages, masts and crews stay from the last published model run (labelled). */

const API = 'https://api.open-meteo.com/v1/forecast';
const ENS_API = 'https://ensemble-api.open-meteo.com/v1/ensemble';
const ENS_MODEL = 'ecmwf_ifs025';
export const RULES = { STEP: 0.25, ENS_STEP: 0.5, HOURS: 48, PRE_H: 6, ONSET_MS: 20, WARN_WITHIN_H: 48, WARN_P: 0.5, WATCH_P: 0.1 };
const CHUNK = 80;
const ENS_CHUNK = 40;
const H = 3600000;
const CACHE_KEY = 'wxNow:v1';
const CACHE_MS = 30 * 60000;
const VARS = ['wind_gusts_10m', 'wind_speed_10m', 'precipitation', 'temperature_2m'];
export const WX_SOURCE = 'Open-Meteo forecast API (open-meteo.com, CC BY 4.0), best_match models; ECMWF IFS 0.25 ensemble';

/* ---------- pure rules (mirrors of get_forecast.py) ---------- */
export function axis(lo, hi, step = RULES.STEP) {
  const out = [];
  for (let x = Math.floor(lo / step) * step - step; x <= hi + step + 1e-9; x += step) out.push(Math.round(x * 100) / 100);
  return out;
}

export function stormStatus(lead, pStorm, pAny) {
  if (lead !== null && lead <= RULES.WARN_WITHIN_H && (pStorm === null || pStorm >= RULES.WARN_P)) return 'warning';
  if (lead !== null || (pAny !== null && pAny >= RULES.WATCH_P)) return 'watch';
  return 'calm';
}

/** -> {keep: bool[], onset: index|null}; times in ms, gmax area-max gust per hour. */
export function stormWindow(times, gmax, issued, fallback = null) {
  let onset = null;
  for (let i = 0; i < times.length; i++) if (times[i] >= issued && gmax[i] >= RULES.ONSET_MS) { onset = i; break; }
  const centre = onset !== null ? onset : fallback;
  const start = centre !== null ? Math.max(times[centre] - RULES.PRE_H * H, issued) : issued;
  return { keep: times.map((t) => t >= start && t < start + RULES.HOURS * H), onset };
}

/** members[m][h] area-max gust -> [share reaching storm strength in keep, share anywhere] (null without members). */
export function memberShare(members, keep) {
  const ok = (members || []).filter((m) => m.some(Number.isFinite));
  if (!ok.length) return [null, null];
  const hit = (m, use) => m.some((v, i) => use(i) && v >= RULES.ONSET_MS);
  const r = (x) => Math.round(x * 100) / 100;
  return [r(ok.filter((m) => hit(m, (i) => keep[i])).length / ok.length), r(ok.filter((m) => hit(m, () => true)).length / ok.length)];
}

export function ensembleOnset(members) {
  const ok = (members || []).filter((m) => m.some(Number.isFinite));
  if (!ok.length) return null;
  for (let i = 0; i < ok[0].length; i++) {
    if (ok.filter((m) => m[i] >= RULES.ONSET_MS).length / ok.length >= RULES.WATCH_P) return i;
  }
  return null;
}

const localDay = new Intl.DateTimeFormat('en-CA', { timeZone: 'Europe/Vilnius', year: 'numeric', month: '2-digit', day: '2-digit' });
const r1 = (x) => (Number.isFinite(x) ? Math.round(x * 10) / 10 : null);

/** Per Europe/Vilnius day: {date, gust_max, wind_mean, precip_mm, t_min, t_max, hours, partial} (get_forecast.daily_summary). */
export function dailySummary(times, gust, wind, rain, temp) {
  const days = new Map();
  times.forEach((t, i) => {
    const d = localDay.format(new Date(t));
    if (!days.has(d)) days.set(d, []);
    days.get(d).push(i);
  });
  const out = [];
  for (const [date, idx] of days) {
    const pick = (a) => (a ? idx.map((i) => a[i]).filter(Number.isFinite) : []);
    const g = pick(gust);
    if (!g.length) continue;
    const w = pick(wind), rr = pick(rain), tt = pick(temp);
    out.push({ date, gust_max: r1(Math.max(...g)), wind_mean: w.length ? r1(w.reduce((a, b) => a + b, 0) / w.length) : null,
      precip_mm: rr.length ? r1(rr.reduce((a, b) => a + b, 0)) : null, t_min: tt.length ? r1(Math.min(...tt)) : null,
      t_max: tt.length ? r1(Math.max(...tt)) : null, hours: idx.length, partial: idx.length < 24 });
  }
  return out;
}

/* ---------- download ---------- */
async function getJson(url, params, tries = 3) {
  const q = new URLSearchParams(params).toString();
  for (let k = 0; ; k++) {
    try {
      const r = await fetch(`${url}?${q}`);
      if (r.status >= 500 && k + 1 < tries) { await new Promise((res) => setTimeout(res, 4000)); continue; }
      if (r.status === 429) throw new Error('Open-Meteo HTTP 429: too many requests right now, try again in a minute');
      if (!r.ok) throw new Error(`Open-Meteo HTTP ${r.status}`);
      const j = await r.json();
      return Array.isArray(j) ? j : [j];
    } catch (e) {
      if (k + 1 >= tries || String(e.message).startsWith('Open-Meteo HTTP')) throw e;
      await new Promise((res) => setTimeout(res, 2000));
    }
  }
}

const ms = (s) => Date.parse(s.length === 16 ? s + ':00Z' : s + 'Z');

async function fetchGrid(lats, lons, days) {
  const pts = lats.flatMap((la) => lons.map((lo) => [la, lo]));
  let times = null;
  const out = Object.fromEntries(VARS.map((v) => [v, []]));
  for (let c = 0; c < pts.length; c += CHUNK) {
    const part = pts.slice(c, c + CHUNK);
    const res = await getJson(API, { latitude: part.map((p) => p[0].toFixed(2)).join(','), longitude: part.map((p) => p[1].toFixed(2)).join(','),
      hourly: VARS.join(','), forecast_days: days, wind_speed_unit: 'ms', timezone: 'GMT' });
    if (!times) times = res[0].hourly.time.map(ms);
    res.forEach((item, k) => { for (const v of VARS) out[v][c + k] = (item.hourly[v] || []).map((x) => (x === null ? NaN : x)); });
  }
  return { times, pts, out };
}

async function fetchEnsemble(lats, lons, days) {
  const pts = lats.flatMap((la) => lons.map((lo) => [la, lo]));
  let times = null, keys = null;
  const arr = []; // arr[point][member][hour]
  for (let c = 0; c < pts.length; c += ENS_CHUNK) {
    const part = pts.slice(c, c + ENS_CHUNK);
    const res = await getJson(ENS_API, { latitude: part.map((p) => p[0].toFixed(2)).join(','), longitude: part.map((p) => p[1].toFixed(2)).join(','),
      hourly: 'wind_gusts_10m', models: ENS_MODEL, forecast_days: Math.min(days, 7), wind_speed_unit: 'ms', timezone: 'GMT' });
    if (!times) {
      times = res[0].hourly.time.map(ms);
      keys = Object.keys(res[0].hourly).filter((k) => k.startsWith('wind_gusts_10m')).sort();
    }
    res.forEach((item, k) => { arr[c + k] = keys.map((key) => (item.hourly[key] || times.map(() => null)).map((x) => (x === null ? NaN : x))); });
  }
  return { times, pts, arr };
}

/** [w, s, e, n] of a GeoJSON geometry. */
function bboxOf(geom) {
  let w = 180, s = 90, e = -180, n = -90;
  const walk = (c) => { if (typeof c[0] === 'number') { w = Math.min(w, c[0]); e = Math.max(e, c[0]); s = Math.min(s, c[1]); n = Math.max(n, c[1]); } else c.forEach(walk); };
  walk(geom.coordinates);
  return [w, s, e, n];
}

/** Point indices inside a bbox with one grid cell of margin (get_forecast._crop). */
function crop(pts, [w, s, e, n], step) {
  const out = [];
  pts.forEach(([la, lo], i) => {
    if (la >= Math.floor(s / step) * step - step - 1e-9 && la <= n + step + 1e-9 && lo >= Math.floor(w / step) * step - step - 1e-9 && lo <= e + step + 1e-9) out.push(i);
  });
  return out;
}

function areaReduce(series, idx, nH, how) {
  const out = new Array(nH).fill(NaN);
  for (let h = 0; h < nH; h++) {
    let acc = how === 'max' ? -Infinity : 0, n = 0;
    for (const i of idx) { const v = series[i] && series[i][h]; if (Number.isFinite(v)) { acc = how === 'max' ? Math.max(acc, v) : acc + v; n++; } }
    out[h] = n ? (how === 'max' ? acc : acc / n) : NaN;
  }
  return out;
}

const iso = (t) => new Date(t).toISOString().slice(0, 19);

/** Fetch and evaluate the forecast for every municipality in `fc` (GeoJSON, EPSG:4326, properties.slug/name).
    opts.ensemble=false skips the 51-member ensemble (faster; the status then uses the deterministic run only). */
export async function forecastNow(fc, { days = 7, ensemble = true, onProgress = () => {} } = {}) {
  const issued = Math.floor(Date.now() / H) * H;
  const areas = fc.features.map((f) => ({ slug: f.properties.slug, name: f.properties.name, bbox: bboxOf(f.geometry) }));
  const w = Math.min(...areas.map((a) => a.bbox[0])), s = Math.min(...areas.map((a) => a.bbox[1]));
  const e = Math.max(...areas.map((a) => a.bbox[2])), n = Math.max(...areas.map((a) => a.bbox[3]));
  onProgress('grid');
  const g = await fetchGrid(axis(s, n), axis(w, e), days);
  let ens = null, ensErr = null;
  if (ensemble) {
    onProgress('ensemble');
    try { ens = await fetchEnsemble(axis(s, n, RULES.ENS_STEP), axis(w, e, RULES.ENS_STEP), days); } catch (err) { ensErr = String(err.message || err); }
  }
  const nH = g.times.length;
  const rows = areas.map((a) => {
    const idx = crop(g.pts, a.bbox, RULES.STEP);
    const gmax = areaReduce(g.out.wind_gusts_10m, idx, nH, 'max');
    let mm = null, et = null, eOn = null;
    if (ens) {
      const eidx = crop(ens.pts, a.bbox, RULES.ENS_STEP);
      const fut = ens.times.map((t) => t >= issued);
      et = ens.times.filter((t, i) => fut[i]);
      mm = ens.arr[0].map((_, m) => areaReduce(eidx.map((i) => ens.arr[i][m]), eidx.map((_, k) => k), ens.times.length, 'max').filter((_, i) => fut[i]));
      const k = ensembleOnset(mm);
      if (k !== null) { const hit = g.times.indexOf(et[k]); eOn = hit >= 0 ? hit : null; }
    }
    const { keep, onset } = stormWindow(g.times, gmax, issued, eOn);
    const keepTimes = new Set(g.times.filter((_, i) => keep[i]));
    const [pStorm, pAny] = mm ? memberShare(mm, et.map((t) => keepTimes.has(t))) : [null, null];
    const lead = onset === null ? null : (g.times[onset] - issued) / H;
    const now = g.times.map((t) => t >= issued);
    const sel = (arr) => arr.filter((_, i) => now[i]);
    const fut = sel(gmax).filter(Number.isFinite);
    return {
      slug: a.slug, name: a.name, forecast_status: stormStatus(lead, pStorm, pAny), p_storm: pStorm, p_storm_any: pAny,
      onset_utc: onset !== null ? iso(g.times[onset]) : eOn !== null ? iso(g.times[eOn]) : null,
      onset_from: onset !== null ? 'forecast' : eOn !== null ? 'ensemble' : null,
      forecast_peak_gust_ms: fut.length ? r1(Math.max(...fut)) : null,
      daily: dailySummary(sel(g.times), sel(gmax), sel(areaReduce(g.out.wind_speed_10m, idx, nH, 'mean')),
        sel(areaReduce(g.out.precipitation, idx, nH, 'mean')), sel(areaReduce(g.out.temperature_2m, idx, nH, 'mean'))),
    };
  });
  const counts = { warning: 0, watch: 0, calm: 0 };
  rows.forEach((r) => { counts[r.forecast_status] += 1; });
  return { issued_utc: new Date(issued).toISOString().replace('.000', ''), fetched_utc: new Date().toISOString().replace(/\.\d+/, ''),
    ensemble: ens ? `${ENS_MODEL}, ${ens.arr[0].length} members` : null, ensemble_error: ensErr,
    status_counts: counts, municipalities: rows, source: WX_SOURCE };
}

/** localStorage cache (30 min, shared by tabs), so reloads and municipality switches do not refetch: the free
    Open-Meteo tier allows about 600 location-calls a minute and one Lithuania fetch is about 300. */
export function cachedWx(needEnsemble = false) {
  try {
    const j = JSON.parse(localStorage.getItem(CACHE_KEY) || 'null');
    if (j && Date.now() - Date.parse(j.fetched_utc) < CACHE_MS && (!needEnsemble || j.ensemble)) return j;
  } catch { /* storage blocked or bad JSON */ }
  return null;
}

export function storeWx(wx) {
  try { localStorage.setItem(CACHE_KEY, JSON.stringify(wx)); } catch { /* quota or blocked */ }
}
