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

/** Fetch every data file into `D` (in place) and parse list-valued properties written as JSON text. */
export async function loadData(D, keys = Object.keys(FILES)) {
  const vals = await Promise.all(keys.map((k) => getJson('data/' + FILES[k])));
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
