/* Loads web/data/* for the map page and the report (optional files come back as null). */
import { getJson } from './state.js';

const FILES = {
  meta: 'meta.json',
  villages: 'villages.geojson',
  masts: 'masts.geojson',
  lines: 'lines.geojson',
  routes: 'routes.geojson',
  depots: 'depots.geojson',
  blocked: 'blocked_roads.geojson',
  s1: 's1_change.geojson',
  alerts: 'alerts.json',
  osnmaTrack: 'osnma_track.geojson',
  nodes: 'nodes.json',
};

/* report.html#base=<folder>: the data folder the map page showed (live forecast, municipality, saved plan). */
const BASE_RE = /^data\/(m\/[a-z0-9-]{2,40}\/|forecast\/\d{8}T\d{2}Z(?:-\d{1,3})?\/m\/[a-z0-9-]{2,40}\/|plans\/\d{8}T\d{6}-[0-9a-f]{6}\/|scenarios\/today\/)?$/;
export function dataBase() {
  const b = new URLSearchParams(location.hash.replace(/^#/, '')).get('base') || 'data/';
  return BASE_RE.test(b) ? b : 'data/';
}

/** Return to the map dataset used by this report. Village IDs are local to each municipality. */
export function reportMapHref(lang, villageId) {
  const [, folder, id, , municipality] = dataBase().split('/');
  const q = new URLSearchParams({ src: 'storm', lang });
  if (folder === 'm') q.set('m', id);
  if (folder === 'forecast') {
    q.set('src', 'live');
    q.set('run', id);
    q.set('m', municipality);
  }
  if (folder === 'plans') {
    q.set('src', 'plan');
    q.set('op', id);
  }
  if (folder === 'scenarios') q.set('src', 'today');
  if (villageId) q.set('v', villageId);
  return 'index.html#' + q.toString();
}

/** Fetch every data file into `D` (in place) and parse list-valued properties written as JSON text. */
export async function loadData(D, keys = Object.keys(FILES)) {
  const base = dataBase();
  const vals = await Promise.all(keys.map((k) => getJson(base + FILES[k])));
  keys.forEach((k, i) => { D[k] = vals[i]; });
  for (const fc of [D.villages, D.masts]) {
    if (!fc) continue;
    for (const f of fc.features) {
      for (const k of ['p_series', 'p_down_series', 'p_series_plan', 'p_down_series_plan']) {
        if (typeof f.properties[k] === 'string') f.properties[k] = JSON.parse(f.properties[k]);
      }
    }
  }
}
