/* Leaflet map: icons, data layers, layer control, legend, and per-hour marker colouring. */
import { state, OP_COLOR, ramp, pick } from './state.js';
import { tr } from './i18n.js';
import { setT, showAlert } from './panels.js';
import { h } from './dom.js';
import { buildNational, paintNational } from './national.js';
import {
  villagePopup, mastPopup, depotPopup, crewPopup, linePopup, osnmaPopup, depotName, blockedPopup,
} from './popup.js';

/* ---------- map icons (see Figma "Map icons & Report") ---------- */
export const MAST_SVG = '<svg viewBox="0 0 40 40" aria-hidden="true"><rect class="ring" x="2" y="2" width="36" height="36" rx="11"/>'
  + '<rect class="bg" x="5" y="5" width="30" height="30" rx="8"/>'
  + '<path class="glyph" d="M20 12 L14.5 29 M20 12 L25.5 29 M16.4 23 H23.6 M17.6 19 H22.4M13 8.5 A9 9 0 0 0 13 14 M27 8.5 A9 9 0 0 1 27 14"/>'
  + '<circle class="dotg" cx="20" cy="11" r="1.8"/><path class="slash" d="M9 31 L31 9"/></svg>';
export const DEPOT_SVG = '<svg viewBox="0 0 44 52" aria-hidden="true"><path d="M22 50 C22 50 5 33 5 21 A17 17 0 0 1 39 21 C39 33 22 50 22 50Z" fill="#FFFFFF"/>'
  + '<path d="M22 46 C22 46 8 32 8 21 A14 14 0 0 1 36 21 C36 32 22 46 22 46Z" fill="#B8472F"/>'
  + '<path d="M22 10 C25 15 29 17 29 22 A7 7 0 0 1 15 22 C15 19 17 17 18.5 15.5 C19 18 20.5 18.5 21.5 18 C21.5 15 21 12.5 22 10Z" fill="#FFFFFF"/></svg>';
export const CREW_SVG = (c) => `<svg viewBox="0 0 40 40" aria-hidden="true"><circle cx="20" cy="20" r="17" fill="#FFFFFF"/><circle cx="20" cy="20" r="14" fill="${c}"/>`
  + '<path d="M22.5 9 L14 22 H20 L18 31 L27 17.5 H21Z" fill="#FFFFFF"/></svg>';
export const NODE_SVG = (c) => `<svg viewBox="0 0 40 40" aria-hidden="true"><path d="M20 3 L35 11.5 V28.5 L20 37 L5 28.5 V11.5Z" fill="#FFFFFF"/>`
  + `<path d="M20 6.5 L32 13.3 V26.7 L20 33.5 L8 26.7 V13.3Z" fill="${c}"/>`
  + '<rect x="12.5" y="15.5" width="13" height="9" rx="2" fill="none" stroke="#FFFFFF" stroke-width="1.8"/><rect x="26" y="18" width="2" height="4" rx="1" fill="#FFFFFF"/><rect x="14.5" y="17.5" width="5" height="5" rx="1" fill="#FFFFFF"/></svg>';
export const svgIcon = (html, cls, w, h, anchorY) => L.divIcon({
  className: cls, html, iconSize: [w, h], iconAnchor: [w / 2, anchorY === undefined ? h / 2 : anchorY], popupAnchor: [0, -h / 2],
});
/** Power-line colour by p_fail (fitted model: most segments are below 0.05, the worst ~0.3). */
export const lineColor = (p) => (p >= 0.1 ? '#8E2A20' : p >= 0.05 ? '#C2412F' : p >= 0.02 ? '#D9824F' : p >= 0.01 ? '#C9A227' : '#A89D8F');
/* Swatches for layer-control rows; each mirrors the symbol its layer draws on the map. */
const esc = (v) => String(v).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);
const LG = {
  lines: '<svg viewBox="0 0 22 22" aria-hidden="true"><path d="M1 11 H7" stroke="#A8352A" stroke-width="3"/><path d="M8 11 H14" stroke="#D9824F" stroke-width="2.5"/><path d="M15 11 H21" stroke="#A89D8F" stroke-width="1.5"/></svg>',
  villages: '<svg viewBox="0 0 22 22" aria-hidden="true"><circle cx="3.5" cy="11" r="2.5" style="fill:var(--risk-1)"/><circle cx="10.5" cy="11" r="4" style="fill:var(--risk-3)"/><circle cx="17" cy="11" r="5" style="fill:var(--risk-5)"/></svg>',
  blocked: '<svg viewBox="0 0 22 22" aria-hidden="true"><path d="M1 11 H21" stroke="#6B3FA0" stroke-width="3" stroke-dasharray="4 3"/></svg>',
  damage: '<svg viewBox="0 0 22 22" aria-hidden="true"><circle cx="5" cy="7" r="1.8" fill="#6B3FA0" fill-opacity=".65"/><circle cx="11" cy="15" r="1.8" fill="#6B3FA0" fill-opacity=".65"/><circle cx="17" cy="8" r="1.8" fill="#6B3FA0" fill-opacity=".65"/></svg>',
  osnma: '<svg viewBox="0 0 22 22" aria-hidden="true"><path d="M1 15 H10" stroke="#2F5DA8" stroke-width="3"/><path d="M12 7 H21" stroke="#A8352A" stroke-width="3"/></svg>',
};

/** Put each layer's map symbol in front of its name in the layer control (names are plain text, never HTML). */
function decorateLayerControl(icons) {
  const root = state.layerControl && state.layerControl.getContainer();
  if (!root) return;
  for (const label of root.querySelectorAll('.leaflet-control-layers-overlays label')) {
    const entry = icons[label.textContent.trim()];
    const wrap = label.querySelector(':scope > span');
    if (!entry || !wrap || wrap.querySelector('.lg-icon')) continue;
    const icon = document.createElement('span');
    icon.className = `lg-icon ${entry.cls || ''}`.trim();
    icon.setAttribute('aria-hidden', 'true');
    icon.innerHTML = entry.html;
    wrap.insertBefore(icon, wrap.querySelector(':scope > span') || wrap.lastChild);
  }
}

const villageSize = (pop) => Math.round(Math.max(10, Math.min(24, Math.sqrt(pop) * 0.6 + 6)));

export const map = L.map('map', { preferCanvas: true });
state.map = map;
window.cassiniMap = map; // for screenshots and the browser console
// CARTO requires an application key. Supply window.CASSINI_CARTO_KEY before this module loads.
const tileKey = window.CASSINI_CARTO_KEY;
const baseTiles = tileKey ? L.tileLayer(`https://basemaps.cartocdn.com/rastertiles/voyager/{z}/{x}/{y}.png?key=${encodeURIComponent(tileKey)}`, {
  attribution: '© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap contributors</a> © <a href="https://carto.com/attribution/">CARTO</a>',
  maxZoom: 18,
}).addTo(map) : null;
if (!baseTiles) map.attributionControl.addAttribution('© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap contributors</a>');

const offlineNote = L.control({ position: 'topright' });
offlineNote.onAdd = () => {
  const el = L.DomUtil.create('div', 'basemap-offline');
  el.hidden = true;
  el.textContent = tr('basemapOffline');
  return el;
};
offlineNote.addTo(map);
if (!baseTiles) { offlineNote.getContainer().textContent = tr('basemapKeyMissing'); offlineNote.getContainer().hidden = false; }

baseTiles?.on('tileerror', () => {
  const el = offlineNote.getContainer();
  if (el) {
    el.textContent = tr('basemapOffline');
    el.hidden = false;
  }
});
baseTiles?.on('tileload', () => {
  const el = offlineNote.getContainer();
  if (el) el.hidden = true;
});

export function renderLegend() {
  const { D } = state;
  if (!state.legendControl) return;
  const el = state.legendControl.getContainer();
  if (!el) return;
  const hasOps = D.masts && D.masts.features.some((f) => f.properties.operator && f.properties.operator !== 'unknown');
  const row = (color, label) => { const dot = h('span', { className:'dot', 'aria-hidden':'true' }); dot.style.background = color; return h('div', {}, dot, label); };
  const rows = [h('b', {}, tr('legendTitle')), ...[[0, '<5%'], [0.1, '5–25%'], [0.3, '25–50%'], [0.6, '50–75%'], [0.8, '>75%']].map(([p, s]) => row(ramp(p), s)), h('div', {}, tr('lgMast')), h('div', {}, tr('lgDepot')), h('div', {}, tr('lgCrew'))];
  if (hasOps) rows.push(h('b', {}, tr('mapOperators')), ...['Telia', 'Bitė', 'Tele2'].map((op) => row(OP_COLOR[op], op)));
  const kinds = new Set(((D.blocked || {}).features || []).map((f) => f.properties.kind || 'blocked'));
  if (kinds.size) rows.push(h('b', {}, tr('lgBlocked')));
  for (const k of ['forecast', 's1_candidate', 's1_confirmed', 'reported', 'manual', 'blocked']) {
    if (!kinds.has(k)) continue;
    const sw = h('span', { className: 'line-swatch', 'aria-hidden': 'true' });
    Object.assign(sw.style, { display: 'inline-block', width: '18px', verticalAlign: 'middle',
      borderTop: `3px ${BLOCK_STYLE[k].dashArray ? 'dashed' : 'solid'} ${BLOCK_STYLE[k].color}` });
    rows.push(h('div', {}, sw, ' ', tr('bk_' + k)));
  }
  if (state.layers.municipalities) {
    const ring = (fill, stroke) => { const d = h('span', { className: 'dot', 'aria-hidden': 'true' }); Object.assign(d.style, { background: fill, border: `2px solid ${stroke}`, boxSizing: 'border-box' }); return d; };
    rows.push(h('b', {}, tr('lgLithuania')), h('div', {}, tr('lgMunis')));
    if (state.layers.lt_villages) rows.push(h('div', {}, tr('lgLtVillages')));
    if (state.layers.lt_masts) rows.push(h('div', {}, ring('#FFFFFF', '#2F5E8C'), ' ', tr('lgLtMastOn')), h('div', {}, ring('#8E2A20', '#8E2A20'), ' ', tr('lgLtMastOff')));
    if (state.layers.fireStations) rows.push(h('div', {}, ring('#B8472F', '#FFFFFF'), ' ', tr('natStations')));
    if (state.layers.lt_routes) {
      const sw = h('span', { 'aria-hidden': 'true' });
      Object.assign(sw.style, { display: 'inline-block', width: '18px', verticalAlign: 'middle', borderTop: '3px solid #2B746E' });
      rows.push(h('div', {}, sw, ' ', tr('lgLtRoutes')));
    }
    if (state.layers.ltS1) {
      const sw = h('span', { className: 'dot', 'aria-hidden': 'true' }); sw.style.background = '#D62828';
      rows.push(h('div', {}, sw, ' ', tr('lgLtS1')));
    }
  }
  el.replaceChildren(...rows);
}

export function addLegend() {
  state.legendControl = L.control({ position: 'bottomleft' });
  state.legendControl.onAdd = () => L.DomUtil.create('div', 'legend');
  state.legendControl.addTo(map);
}


const OSNMA_COLOR = { AUTHENTICATED: '#2F5DA8', FAILED: '#A8352A' }; // own hue: teal is reserved for crew routes
const osnmaColor = (st) => OSNMA_COLOR[st] || '#8C8174';

/** Draw the OSNMA fixes as one line (white casing + coloured core per status run) with markers only where they matter. */
export function buildOsnmaTrack(fc) {
  const pts = fc.features
    .filter((f) => f.geometry && f.geometry.type === 'Point')
    .sort((a, b) => String(a.properties.t_utc || '').localeCompare(String(b.properties.t_utc || '')));
  const group = L.featureGroup();
  if (!pts.length) return group;
  const demo = pts.some((f) => f.properties.simulated);
  const runs = [];
  pts.forEach((f) => {
    const last = runs[runs.length - 1];
    const ll = [f.geometry.coordinates[1], f.geometry.coordinates[0]];
    if (last && last.status === f.properties.osnma) { last.pts.push(ll); last.feats.push(f); } else {
      // new run starts at the previous point so the line stays continuous
      runs.push({ status: f.properties.osnma, pts: last ? [last.pts[last.pts.length - 1], ll] : [ll], feats: [f] });
    }
  });
  const popup = (run) => {
    const ps = run.feats.map((f) => f.properties);
    const sats = ps.map((p) => p.n_auth_sats).filter((n) => Number.isFinite(n));
    const tag = demo ? '<span class="badge SIMULATED">SIMULATED</span>' : '<span class="badge REAL">REAL</span>';
    return `<b>Galileo OSNMA</b> ${tag}<br>${esc(tr('mapStatus'))}: <b>${esc(run.status)}</b>`
      + (sats.length ? ` (${Math.min(...sats)}–${Math.max(...sats)} sats)` : '')
      + `<br>${esc(ps[0].t_utc || '')} → ${esc(ps[ps.length - 1].t_utc || '')}<br>${esc(ps[0].source || '')}`;
  };
  const op = demo ? 0.75 : 1; // demo replay reads slightly lighter; provenance badge stays in the popup
  runs.forEach((run) => {
    L.polyline(run.pts, { color: '#FFFFFF', weight: 6, opacity: 0.8 * op, lineCap: 'round', lineJoin: 'round' }).addTo(group);
    L.polyline(run.pts, { color: osnmaColor(run.status), weight: 3, opacity: op, lineCap: 'round', lineJoin: 'round' })
      .bindPopup(() => popup(run)).addTo(group);
  });
  const dot = (f, r) => L.circleMarker([f.geometry.coordinates[1], f.geometry.coordinates[0]],
    { radius: r, color: '#FFFFFF', weight: 1.5, fillColor: osnmaColor(f.properties.osnma), fillOpacity: 1 });
  const marks = new Set([pts[0], pts[pts.length - 1]]);
  runs.forEach((run) => marks.add(run.feats[0]));
  pts.filter((f) => f.properties.osnma === 'FAILED').forEach((f) => marks.add(f));
  marks.forEach((f) => dot(f, 4).bindPopup(() => popup(runs.find((r) => r.feats.includes(f)))).addTo(group));
  return group;
}

/* Blocked-road kinds (C09 v2): forecast drawn with opacity = p_block; satellite candidates dashed. */
export const BLOCK_STYLE = {
  forecast: { color: '#6B3FA0', weight: 3 },
  s1_candidate: { color: '#2F5DA8', weight: 3, dashArray: '3 6' },
  s1_confirmed: { color: '#A8352A', weight: 4 },
  reported: { color: '#A8352A', weight: 4 },
  manual: { color: '#A8352A', weight: 4, dashArray: '8 4' },
  blocked: { color: '#6B3FA0', weight: 3, dashArray: '4 4' }, // files written before C09 v2
};
const blockStyle = (p) => {
  const st = BLOCK_STYLE[p.kind] || BLOCK_STYLE.blocked;
  const pb = Number(p.p_block);
  return { ...st, opacity: p.kind === 'forecast' && Number.isFinite(pb) ? Math.max(0.25, Math.min(1, pb)) : 0.9 };
};

/** Colour village and mast markers for hour `t`. */
export function paintMap(t) {
  const { layers } = state;
  paintNational(t);
  if (layers.villages) {
    layers.villages.eachLayer((l) => {
      const p = pick(l.feature.properties, 'p_series')[t] || 0;
      const el = l.getElement && l.getElement();
      if (el) {
        el.style.setProperty('--c', ramp(p));
        el.classList.toggle('hi', p >= 0.5);
        const label = `${l.feature.properties.name}: ${(p * 100).toFixed(0)}%`;
        el.setAttribute('aria-label', label); el.setAttribute('title', label);
        el.classList.toggle('lowrisk', p < 0.1 && (l.feature.properties.population || 0) < 300);
      }
      if (l.setZIndexOffset) l.setZIndexOffset(Math.round(p * 1000));
    });
  }
  if (layers.masts) {
    layers.masts.eachLayer((l) => {
      const pDown = pick(l.feature.properties, 'p_down_series')[t] || 0;
      const el = l.getElement && l.getElement();
      if (el) {
        el.classList.toggle('down', pDown > 0.5);
        el.classList.toggle('batt', pDown > 0.1 && pDown <= 0.5);
      }
    });
  }
}

/** Build every data layer and the layer control from state.D (meta `m`). */
export function buildLayers(m) {
  const { D, layers } = state;
  const [w, s, e, n] = m.bbox;
  map.fitBounds([[s, w], [n, e]]);

  if (D.lines) {
    layers.lines = L.geoJSON(D.lines, {
      style: (f) => ({
        color: lineColor(f.properties.p_fail),
        weight: f.properties.p_fail >= 0.05 ? 2.8 : f.properties.p_fail >= 0.02 ? 2 : 1.2,
        opacity: 0.85,
      }),
      onEachFeature: (f, l) => l.bindPopup(() => linePopup(f.properties)),
    }).addTo(map);
  }

  if (D.blocked) {
    // forecast roads below p_block 0.2 are left out by default (PLAN_V2 D1)
    layers.blocked = L.geoJSON(D.blocked, {
      filter: (f) => f.properties.kind !== 'forecast' || !(Number(f.properties.p_block) < 0.2),
      style: (f) => blockStyle(f.properties),
      onEachFeature: (f, l) => l.bindPopup(() => blockedPopup(f.properties)),
    }).addTo(map);
  }

  if (D.s1) {
    layers.s1 = L.geoJSON(D.s1, {
      pointToLayer: (f, ll) => L.circleMarker(ll, { radius: 1.8, color: '#6B3FA0', weight: 0, fillOpacity: 0.65 }),
    });
  }

  layers.masts = L.geoJSON(D.masts, {
    pointToLayer: (f, ll) => {
      const op = f.properties.operator;
      const opDot = op && op !== 'unknown' ? `<i class="op" style="background:${OP_COLOR[op] || OP_COLOR.unknown}"></i>` : '';
      return L.marker(ll, { title: `Mast ${f.properties.mast_id || ''}`, icon: svgIcon(MAST_SVG + opDot, 'mast-icon', 28, 28) });
    },
    onEachFeature: (f, l) => l.bindPopup(() => mastPopup(f.properties, l.getLatLng())),
  }).addTo(map);
  layers.masts.on('add', () => setTimeout(() => setT(state.t), 0));

  layers.villages = L.geoJSON(D.villages, {
    pointToLayer: (f, ll) => {
      const sz = villageSize(f.properties.population);
      const box = sz + 14; // room for the high-risk halo
      return L.marker(ll, { title: `Village ${f.properties.name || f.properties.village_id || ''}`, icon: svgIcon(`<span class="vdot" style="width:${sz}px;height:${sz}px"></span>`, 'village-icon', box, box) });
    },
    onEachFeature: (f, l) => {
      l.on('click', () => showAlert(f.properties.village_id));
      l.bindTooltip(() => h('span', {}, `${f.properties.name}: ${(((pick(f.properties, 'p_series') || [])[state.t] || 0) * 100).toFixed(0)}%`));
      l.bindPopup(() => villagePopup(f.properties));
    },
  }).addTo(map);
  layers.villages.on('add', () => setTimeout(() => setT(state.t), 0));
  const zoomClass = () => map.getContainer().classList.toggle('z-far', map.getZoom() < 11);
  map.on('zoomend', zoomClass); zoomClass();
  try { map.fitBounds(layers.villages.getBounds().pad(0.08)); } catch { /* keep bbox view */ }

  if (D.routes) {
    const routeLines = L.geoJSON(D.routes, {
      style: (f) => ({
        color: String(f.properties.osnma || '').startsWith('FAILED') ? '#9A6200' : '#2B746E',
        weight: 3,
        opacity: 0.9,
        dashArray: f.properties.on_time ? null : '6 6',
      }),
      onEachFeature: (f, l) => l.bindPopup(() => crewPopup(f.properties)),
    });
    const stops = D.routes.features.filter((f) => f.geometry && f.geometry.coordinates && f.geometry.coordinates.length).map((f) => {
      const cs = f.geometry.type === 'MultiLineString' ? f.geometry.coordinates[f.geometry.coordinates.length - 1] : f.geometry.coordinates;
      const [lon, lat] = cs[cs.length - 1];
      const bad = String(f.properties.osnma || '').startsWith('FAILED');
      return L.marker([lat, lon], { title: `Crew ${f.properties.crew || ''}`, icon: svgIcon(CREW_SVG(bad ? '#9A6200' : '#2B746E'), 'crew-icon', 26, 26) })
        .bindTooltip(h('span', {}, `${f.properties.crew} → ${f.properties.mast_id}`))
        .bindPopup(() => crewPopup(f.properties));
    });
    layers.routes = L.featureGroup([routeLines, ...stops]).addTo(map);
  }

  if (D.depots) {
    layers.depots = L.geoJSON(D.depots, {
      pointToLayer: (f, ll) => L.marker(ll, { title: `Depot ${f.properties.name || ''}`, icon: svgIcon(DEPOT_SVG, 'depot-icon', 30, 36, 34) }),
      onEachFeature: (f, l) => l.bindTooltip(() => depotName(f.properties.name)).bindPopup(() => depotPopup(f.properties)),
    }).addTo(map);
  }

  if (D.osnmaTrack && Array.isArray(D.osnmaTrack.features) && D.osnmaTrack.features.length) {
    layers.osnmaTrack = buildOsnmaTrack(D.osnmaTrack).addTo(map);
  }

  if (m.s1_images) {
    const b = m.s1_images.bounds;
    layers.s1Pre = L.imageOverlay(state.base + m.s1_images.pre, b, { opacity: 0.8 });
    layers.s1Post = L.imageOverlay(state.base + m.s1_images.post, b, { opacity: 0.8 });
  }
  // Lithuania-wide layers (national.js): [label function, layer] pairs, more are added once lt/* loads
  state.natOverlays = buildNational();
  rebuildLayerControl();
}

export function rebuildLayerControl() {
  const { layers, D } = state;
  if (!baseTiles && offlineNote.getContainer()) offlineNote.getContainer().textContent = tr('basemapKeyMissing');
  if (!layers.villages) return;
  if (state.layerControl) map.removeControl(state.layerControl);
  const overlays = {}, icons = {};
  for (const [label, layer] of state.natOverlays || []) overlays[label()] = layer;
  const add = (key, layer, icon) => {
    if (!layer) return;
    const label = tr(key);
    overlays[label] = layer;
    if (icon) icons[label] = icon;
  };
  add('layerLines', layers.lines, { html: LG.lines });
  add('layerMasts', layers.masts, { cls: 'lg-mast', html: MAST_SVG });
  add('layerVillages', layers.villages, { html: LG.villages });
  add('layerRoutes', layers.routes, { html: CREW_SVG('#2B746E') });
  add('layerBlocked', layers.blocked, { html: LG.blocked });
  add('layerDamage', layers.s1, { html: LG.damage });
  add('layerDepots', layers.depots, { html: DEPOT_SVG });
  add('nodesTitle', layers.nodes, { html: NODE_SVG('#2B746E') });
  if (layers.osnmaTrack) {
    const demo = D.osnmaTrack.features.some((f) => f.properties && f.properties.simulated);
    const label = tr('osnmaTitle') + (demo ? tr('osnmaDemo') : '');
    overlays[label] = layers.osnmaTrack;
    icons[label] = { html: LG.osnma };
  }
  if (D.meta?.s1_images) {
    const images = D.meta.s1_images;
    for (const [key, layer, file, date] of [
      ['layerBefore', layers.s1Pre, images.pre, images.dates[0]],
      ['layerAfter', layers.s1Post, images.post, images.dates[1]],
    ]) {
      const label = `${tr(key)} (${date})`;
      overlays[label] = layer;
      icons[label] = { html: `<img class="lg-thumb" alt="" src="${esc(state.base + file)}">` };
    }
  }
  state.layerControl = L.control.layers(null, overlays, { collapsed: true }).addTo(map);
  decorateLayerControl(icons);
}
