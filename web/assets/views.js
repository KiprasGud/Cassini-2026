/* Map views (web/assets/UI_PLAN.md §4.1): each view answers one question and shows only the layers it needs.
   The Leaflet layer control stays available for experts; a view change resets the layers to the view's set. */
import { state } from './state.js';
import { tr } from './i18n.js';
import { renderLegend, paintVillageLabels } from './map.js';
import { DETAIL_SLUG } from './national.js';

export const VIEWS = ['forecast', 'why', 'crews', 'lt'];

/* District layers each view shows; every other key in MANAGED is removed. */
const VIEW_LAYERS = {
  forecast: ['villages', 'masts'],
  why: ['villages', 'lines', 'blocked', 's1'],
  crews: ['villages', 'masts', 'routes', 'depots', 'osnmaTrack', 'nodes'],
  lt: [],
};
const MANAGED = ['villages', 'masts', 'lines', 'blocked', 's1', 'routes', 'depots', 'osnmaTrack', 'nodes', 's1Pre', 's1Post'];
/* Lithuania-wide point layers: never in the district views (national.js also hides them by zoom), not in view 4 either
   (view 4 is the municipality choropleth only). */
const NATIONAL_POINTS = ['lt_villages', 'lt_masts', 'lt_routes', 'lt_lines', 'lt_blocked', 'fireStations', 'ltS1'];

let hooks = { setPlan: null, setT: null };
export function wireViews(h) { hooks = { ...hooks, ...h }; }

/** A view is available when the data it is about exists. */
export function viewAvailable(v) {
  const L1 = state.layers;
  if (state.allLt) return v === 'lt' && Boolean(L1.municipalities); // no municipality loaded
  if (v === 'why') return Boolean(L1.lines || L1.blocked || L1.s1);
  if (v === 'crews') return Boolean(L1.routes && ((state.D.routes || {}).features || []).length);
  if (v === 'lt') return Boolean(L1.municipalities);
  return v === 'forecast';
}

function districtBounds() {
  try { return state.layers.villages.getBounds().pad(0.04); } catch { return null; }
}

/** Switch the map to view `v` (unknown or unavailable views fall back to 'forecast'). */
export function setView(v, { fit = true } = {}) {
  const { map, layers } = state;
  if (!map) return;
  if (!VIEWS.includes(v) || !viewAvailable(v)) v = state.allLt && viewAvailable('lt') ? 'lt' : 'forecast';
  const prev = state.view;
  state.view = v;
  for (const key of MANAGED) {
    const layer = layers[key];
    if (!layer) continue;
    const want = VIEW_LAYERS[v].includes(key);
    if (want && !map.hasLayer(layer)) layer.addTo(map); else if (!want && map.hasLayer(layer)) map.removeLayer(layer);
  }
  for (const key of NATIONAL_POINTS) {
    const layer = layers[key];
    if (!layer) continue;
    if (map.hasLayer(layer)) map.removeLayer(layer);
    layer.userOff = true; layer.userOn = false; // national.js re-adds by zoom unless the user opted out
  }
  const box = map.getContainer();
  for (const name of VIEWS) box.classList.toggle(`view-${name}`, name === v);
  if (v === 'crews' && !state.usePlan && hooks.setPlan && !document.getElementById('planToggle').disabled) hooks.setPlan(true);
  if (fit && v !== prev) {
    if (v === 'lt') { try { map.fitBounds(layers.municipalities.getBounds(), { padding: [10, 10] }); } catch { /* keep view */ } } else if (prev === 'lt' || prev === undefined) {
      const b = districtBounds(); if (b) map.fitBounds(b);
    }
  }
  if (state.mask) { if (v === 'lt') state.mask.remove(); else if (!map.hasLayer(state.mask)) state.mask.addTo(map); }
  renderViewButtons();
  renderLegend();
  paintVillageLabels();
  if (hooks.setT) hooks.setT(state.t); // repaints markers and the crew panel for the new view
}

/** Segmented control above the map; also sets the map subtitle for the view. */
export function renderViewButtons() {
  const wrap = document.getElementById('viewSeg');
  if (!wrap) return;
  if (!wrap.childElementCount) {
    VIEWS.forEach((v, i) => {
      const b = document.createElement('button');
      b.type = 'button'; b.dataset.view = v;
      b.addEventListener('click', () => setView(v));
      b.dataset.key = String(i + 1);
      wrap.append(b);
    });
  }
  for (const b of wrap.querySelectorAll('button')) {
    const v = b.dataset.view;
    b.textContent = `${b.dataset.key} · ${tr('view_' + v)}`;
    b.setAttribute('aria-pressed', String(state.view === v));
    const ok = viewAvailable(v);
    b.disabled = !ok;
    b.title = ok ? tr('viewHint_' + v) : tr('viewMissing');
  }
  const sub = document.getElementById('mapSub');
  if (sub && state.view) sub.textContent = tr('viewSub_' + state.view);
}

/** Dim everything outside the shown municipality (UI_PLAN §4.5). */
export function addDistrictMask() {
  const { map, D } = state;
  const muni = state.muni || DETAIL_SLUG;
  const f = D.municipalities && D.municipalities.features.find((x) => x.properties.slug === muni);
  if (!f || state.mask) return;
  const polys = f.geometry.type === 'Polygon' ? [f.geometry.coordinates] : f.geometry.coordinates;
  const holes = polys.map((p) => p[0].map(([x, y]) => [y, x]));
  const world = [[-89, -179], [-89, 179], [89, 179], [89, -179]];
  state.mask = L.polygon([world, ...holes], {
    stroke: false, fillColor: '#FFFFFF', fillOpacity: 0.38, interactive: false, className: 'district-mask',
  }).addTo(map);
  state.mask.bringToBack();
}
