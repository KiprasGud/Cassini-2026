/* Shareable view state in location.hash: #h=12&plan=1&tab=crews&v=V042&lang=lt (unknown keys are ignored). */
import { state } from './state.js';

const TABS = ['villages', 'crews', 'data'];

/** Parse the hash into a partial view; values that fail validation are dropped. */
export function readHash() {
  const q = new URLSearchParams(location.hash.replace(/^#/, ''));
  const view = {};
<<<<<<< HEAD
  const h = Number.parseInt(q.get('t') ?? q.get('h'), 10);
=======
  const h = Number.parseInt(q.get('h'), 10);
>>>>>>> 32b7411 (WP09: shareable view state in the URL hash (#63))
  if (Number.isFinite(h)) view.h = h;
  if (q.get('plan') === '1' || q.get('plan') === '0') view.plan = q.get('plan') === '1';
  if (TABS.includes(q.get('tab'))) view.tab = q.get('tab');
  if (q.get('v')) view.village = q.get('v');
  if (q.get('lang') === 'en' || q.get('lang') === 'lt') view.lang = q.get('lang');
  return view;
}

/** Mirror the current view into the address bar (no history entry). No-op until the page has applied the hash. */
export function writeHash() {
  if (!state.hashReady) return;
  const q = new URLSearchParams();
<<<<<<< HEAD
  q.set('t', String(state.t));
=======
  q.set('h', String(state.t));
>>>>>>> 32b7411 (WP09: shareable view state in the URL hash (#63))
  q.set('plan', state.usePlan ? '1' : '0');
  q.set('tab', state.tab);
  if (state.selectedVillageId) q.set('v', state.selectedVillageId);
  q.set('lang', state.lang);
  const hash = '#' + q.toString();
  if (location.hash !== hash) history.replaceState(null, '', hash);
}
