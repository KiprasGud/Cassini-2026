/* Loading, error and empty states for the data fetches (issue #60). Texts are set with textContent only. */
import { tr } from './i18n.js';
import { state } from './state.js';

/* Data files that are normally absent (written only when a live node ran): a 404 is not worth a banner. */
const QUIET_WHEN_MISSING = new Set(['nodes.json', 'national.json', 'municipalities.geojson', 'fire_stations.geojson', 'detours.geojson', 'scenarios/today/meta.json']);
export const REQUIRED = { 'meta.json': 'meta', 'villages.geojson': 'villages', 'masts.geojson': 'masts' };

export const status = { issues: [], fatal: false, dismissed: false };

/** Fetch <state.base><file> (web/data/ or web/data/m/<slug>/ for a chosen municipality), or web/data/<file>
    when `root` is set (national files); null on failure, and the failure is recorded in status.issues. */
export const getData = async (file, root = false) => {
  const issue = (reason) => { status.issues.push({ file, reason }); return null; };
  try {
    const r = await fetch((root === 'abs' ? '' : root ? 'data/' : state.base) + file, { cache: 'no-store' });
    if (r.status === 404) return QUIET_WHEN_MISSING.has(file) || QUIET_WHEN_MISSING.has(file.split('/').pop()) ? null : issue('Missing');
    if (!r.ok) return issue('Net');
    try { return await r.json(); } catch { return issue('Invalid'); }
  } catch {
    return issue('Net');
  }
};

export function renderStatus() {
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
  const failed = status.issues.map((i) => `${i.file} (${tr('reason' + i.reason)})`).join(', ');
  box.replaceChildren();
  if (status.fatal) {
    box.className = 'status-banner fatal';
    box.append(mk('b', '', tr('fatalTitle')), mk('p', 'sub', failed), mk('p', 'sub', tr('fatalHint')));
  } else if (status.issues.length && !status.dismissed) {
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
  if (!status.fatal) {
    const dis = mk('button', '', tr('dismiss'));
    dis.type = 'button';
    dis.addEventListener('click', () => { status.dismissed = true; renderStatus(); });
    actions.append(dis);
  }
  box.append(actions);
  box.hidden = false;
}

export function finishLoading() {
  const loading = document.getElementById('mapLoading');
  if (loading) loading.hidden = true;
  renderStatus();
}
