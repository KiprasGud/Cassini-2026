/* Which data the page shows (operations first):
     live   the latest forecast run (run_forecast.py -> data/forecast/latest.json); the default when it exists
     storm  the past event of 22 Aug 2026 (validation case; data/ and data/m/<slug>/)
     plan   an operator re-plan saved by serve.py (data/plans/<id>/)
     today  the district forecast of run_pipeline.py --scenario forecast (data/scenarios/today/, older setups)
   Hash keys: src=live|storm|plan|today, run=<run id>, op=<plan id>, m=<municipality slug | lt>.
   m=lt is "All Lithuania": no municipality is loaded, only the national map and the 7-day weather. A live run
   opens a municipality only when it was modelled; a calm day (nothing on watch or warning) opens All Lithuania. */
import { state, getJson } from './state.js';

export const DETAIL_SLUG = 'varenos-r';
export const ALL_LT = 'lt';
const RUN_RE = /^\d{8}T\d{2}Z(?:-\d{1,3})?$/;
const PLAN_RE = /^\d{8}T\d{6}-[0-9a-f]{6}$/;
const SLUG_RE = /^[a-z0-9-]{2,40}$/;

/** Resolve state.mode / state.base / state.natBase from the hash; loads forecast/latest.json and index.json. */
export async function resolveSource(q = new URLSearchParams(location.hash.replace(/^#/, ''))) {
  const [latest, index] = await Promise.all([getJson('data/forecast/latest.json'), getJson('data/forecast/index.json')]);
  state.latest = latest;
  state.runs = (index && index.runs) || (latest ? [latest] : []);
  state.lastAttempt = (index && index.last_attempt) || null;
  let src = q.get('src') || (q.get('scenario') === 'today' ? 'today' : null);
  const m = SLUG_RE.test(q.get('m') || '') ? q.get('m') : null;
  if (!src) src = latest ? 'live' : 'storm';
  if (src === 'plan' && PLAN_RE.test(q.get('op') || '')) {
    const p = await getJson(`data/plans/${q.get('op')}/plan.json`);
    if (p) {
      state.mode = 'plan';
      state.planInfo = p;
      state.base = `data/plans/${p.id}/`;
      state.natBase = null;
      state.muni = p.slug || null;
      return state.mode;
    }
    src = latest ? 'live' : 'storm';
  }
  if (src === 'live' && state.runs.length) {
    const run = state.runs.find((r) => r.run === q.get('run') && RUN_RE.test(r.run)) || state.runs[0];
    state.mode = 'live';
    state.run = run;
    state.natBase = `data/${run.path}`;
    state.natPre = await getJson(`${state.natBase}national.json`);
    const rows = Object.fromEntries(((state.natPre || {}).municipalities || []).map((r) => [r.slug, r]));
    const first = run.first && rows[run.first.slug];
    const hit = first && first.status === 'ok' && (first.forecast_status !== 'calm' || first.first_loss_utc) ? first.slug : null;
    let muni = m || hit || ALL_LT;
    if (muni !== ALL_LT && !(rows[muni] && rows[muni].status === 'ok')) {
      state.notice = { key: 'muniNotModelled', m: (rows[muni] || {}).name || muni };
      muni = ALL_LT;
    }
    state.muni = muni;
    state.allLt = muni === ALL_LT;
    state.base = state.allLt ? null : `${state.natBase}m/${state.muni}/`;
    return state.mode;
  }
  if (src === 'today') {
    state.mode = 'today';
    state.scenario = 'today';
    state.base = 'data/scenarios/today/';
    state.natBase = null;
    return state.mode;
  }
  state.mode = 'storm';
  state.natBase = 'data/';
  if (m === ALL_LT) {
    state.muni = ALL_LT;
    state.allLt = true;
    state.base = null;
  } else if (m && m !== DETAIL_SLUG) {
    state.muni = m;
    state.base = `data/m/${m}/`;
  }
  return state.mode;
}

/** Hash keys that keep the data source when the page rewrites the hash (urlstate.js). */
export function sourceHash(q) {
  if (state.mode === 'live') {
    q.set('src', 'live');
    if (state.run && state.runs[0] && state.run.run !== state.runs[0].run) q.set('run', state.run.run);
  } else if (state.mode === 'plan') {
    q.set('src', 'plan');
    q.set('op', state.planInfo.id);
  } else if (state.mode === 'today') {
    q.set('src', 'today');
  } else if (state.latest) {
    q.set('src', 'storm'); // the default is live once a forecast exists, so the past event must be explicit
  }
}

/** Reload the page on another source; keeps the language. */
export function go(params) {
  const old = new URLSearchParams(location.hash.replace(/^#/, ''));
  const q = new URLSearchParams();
  if (old.get('lang')) q.set('lang', old.get('lang'));
  for (const [k, v] of Object.entries(params)) if (v !== null && v !== undefined && v !== '') q.set(k, v);
  location.hash = q.toString();
  location.reload();
}

/** True when the shown data is a weather forecast (live run, the district forecast, or a plan made on one). */
export const isForecast = () => Boolean(state.D.meta && state.D.meta.scenario && state.D.meta.scenario.kind === 'forecast');
