/* Shareable view state in location.hash: #m=vilniaus-r&h=12&plan=1&tab=crews&v=V042&lang=lt (unknown keys are ignored). */
import { state } from './state.js';
import { sourceHash } from './source.js';

const TABS = ['villages', 'orders', 'crews', 'data'];

/** Parse the hash into a partial view; values that fail validation are dropped. */
export function readHash() {
  const q = new URLSearchParams(location.hash.replace(/^#/, ''));
  const view = {};
  const h = Number.parseInt(q.get('t') ?? q.get('h'), 10);
  if (Number.isFinite(h)) view.h = h;
  if (q.get('plan') === '1' || q.get('plan') === '0') view.plan = q.get('plan') === '1';
  if (TABS.includes(q.get('tab'))) view.tab = q.get('tab');
  if (q.get('v')) view.village = q.get('v');
  if (q.get('lang') === 'en' || q.get('lang') === 'lt') view.lang = q.get('lang');
  if (/^[a-z0-9-]{2,40}$/.test(q.get('m') || '')) view.m = q.get('m');
  if (q.get('present') === '1') view.present = true;
  if (q.get('tour') === '1') view.tour = true;
  if (q.get('scenario') === 'today') view.scenario = 'today';
  if (['forecast', 'why', 'crews', 'lt'].includes(q.get('view'))) view.mapView = q.get('view');
  return view;
}

/** Mirror the current view into the address bar (no history entry). No-op until the page has applied the hash. */
export function writeHash() {
  if (!state.hashReady) return;
  const q = new URLSearchParams();
  sourceHash(q);
  if (state.muni && state.mode !== 'plan') q.set('m', state.muni);
  q.set('t', String(state.t));
  q.set('plan', state.usePlan ? '1' : '0');
  q.set('tab', state.tab);
  if (state.selectedVillageId) q.set('v', state.selectedVillageId);
  q.set('lang', state.lang);
  if (state.present) q.set('present', '1');
  if (state.view) q.set('view', state.view);
  const hash = '#' + q.toString();
  if (location.hash !== hash) history.replaceState(null, '', hash);
}
