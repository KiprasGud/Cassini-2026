/* Leaflet map: icons, data layers, layer control, legend, and per-hour marker colouring. */
import { state, OP_COLOR, ramp, fmtH, pick } from './state.js';
import { tr } from './i18n.js';
import { setT, showAlert } from './panels.js';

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
const villageSize = (pop) => Math.round(Math.max(10, Math.min(24, Math.sqrt(pop) * 0.6 + 6)));

export const map = L.map('map', { preferCanvas: true });
state.map = map;
const baseTiles = L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
  attribution: '© OpenStreetMap contributors',
  maxZoom: 18,
}).addTo(map);

const offlineNote = L.control({ position: 'topright' });
offlineNote.onAdd = () => {
  const el = L.DomUtil.create('div', 'basemap-offline');
  el.hidden = true;
  el.textContent = tr('basemapOffline');
  return el;
};
offlineNote.addTo(map);

baseTiles.on('tileerror', () => {
  const el = offlineNote.getContainer();
  if (el) {
    el.textContent = tr('basemapOffline');
    el.hidden = false;
  }
});
baseTiles.on('tileload', () => {
  const el = offlineNote.getContainer();
  if (el) el.hidden = true;
});

export function renderLegend() {
  const { D } = state;
  if (!state.legendControl) return;
  const el = state.legendControl.getContainer();
  if (!el) return;
  const hasOps = D.masts && D.masts.features.some((f) => f.properties.operator && f.properties.operator !== 'unknown');
  const opHtml = hasOps
    ? `<br><b>Operators</b><br>`
      + ['Telia', 'Bitė', 'Tele2'].map((op) => `<span class="dot" style="background:${OP_COLOR[op]}"></span>${op}`).join(' · ')
    : '';
  const ic = (svg, w) => `<span class="lg-ic" style="width:${w}px">${svg}</span>`;
  el.innerHTML =
    `<b>${tr('legendTitle')}</b><br>`
    + [[0, '<5%'], [0.1, '5–25%'], [0.3, '25–50%'], [0.6, '50–75%'], [0.8, '>75%']]
      .map(([p, s]) => `<span class="dot" style="background:${ramp(p)}"></span>${s}`).join('<br>')
    + `<br>${ic(MAST_SVG.replace('<svg', '<svg class="lg-mast"'), 16)}${tr('lgMast')}`
    + `<br>${ic(DEPOT_SVG, 14)}${tr('lgDepot')}`
    + `<br>${ic(CREW_SVG('#2B746E'), 16)}${tr('lgCrew')}`
    + opHtml
    + `<br><span style="color:#6B3FA0">┅</span> ${tr('lgBlocked')}`;
}

export function addLegend() {
  state.legendControl = L.control({ position: 'bottomleft' });
  state.legendControl.onAdd = () => L.DomUtil.create('div', 'legend');
  state.legendControl.addTo(map);
}

/** Colour village and mast markers for hour `t`. */
export function paintMap(t) {
  const { layers } = state;
  if (layers.villages) {
    layers.villages.eachLayer((l) => {
      const p = pick(l.feature.properties, 'p_series')[t] || 0;
      const el = l.getElement && l.getElement();
      if (el) {
        el.style.setProperty('--c', ramp(p));
        el.classList.toggle('hi', p >= 0.5);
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
        color: f.properties.p_fail > 0.3 ? '#A8352A' : f.properties.p_fail > 0.1 ? '#D9824F' : '#A89D8F',
        weight: f.properties.p_fail > 0.1 ? 2.5 : 1.2,
        opacity: 0.85,
      }),
      onEachFeature: (f, l) => l.bindPopup(
        `<b>Power line segment</b><br>P(fail) ${(f.properties.p_fail * 100).toFixed(0)}%<br>`
        + `Forest ${(f.properties.forest * 100).toFixed(0)}% · gust ${f.properties.gust} m/s<br>Class ${f.properties.vclass}`,
      ),
    }).addTo(map);
  }

  if (D.blocked) {
    layers.blocked = L.geoJSON(D.blocked, { style: { color: '#6B3FA0', weight: 3, dashArray: '4 4' } }).addTo(map);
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
      return L.marker(ll, { icon: svgIcon(MAST_SVG + opDot, 'mast-icon', 28, 28) });
    },
    onEachFeature: (f, l) => l.bindPopup(() => {
      const p = f.properties;
      return `<b>Mast ${p.mast_id}</b> (${p.operator})<br>`
        + `P(grid loss) ${(p.p_grid_loss * 100).toFixed(0)}% · battery ${p.battery_h} h (simulated)<br>`
        + `Median off-air at ${fmtH(p.deadline_h)} · P(off air now) ${((pick(p, 'p_down_series')[state.t] || 0) * 100).toFixed(0)}%`;
    }),
  }).addTo(map);
  layers.masts.on('add', () => setTimeout(() => setT(state.t), 0));

  layers.villages = L.geoJSON(D.villages, {
    pointToLayer: (f, ll) => {
      const sz = villageSize(f.properties.population);
      const box = sz + 14; // room for the high-risk halo
      return L.marker(ll, { icon: svgIcon(`<span class="vdot" style="width:${sz}px;height:${sz}px"></span>`, 'village-icon', box, box) });
    },
    onEachFeature: (f, l) => {
      l.on('click', () => showAlert(f.properties.village_id));
      l.bindPopup(() => {
        const p = f.properties;
        return `<b>${p.name}</b> (${p.place})<br>${p.population} people · ${p.n_masts_covering} masts cover it<br>`
          + `${p.baseline_no_coverage ? '<b>No coverage even in normal times</b><br>' : ''}`
          + `P(no 112 now) ${((pick(p, 'p_series')[state.t] || 0) * 100).toFixed(0)}% · within 24 h ${(pick(p, 'p_silent_24h') * 100).toFixed(0)}%${state.usePlan ? ' (with plan)' : ''}<br>`
          + `Median silent from ${fmtH(p.median_silent_start_h)} · expected ${p.expected_silent_h} h without 112`;
      });
    },
  }).addTo(map);
  layers.villages.on('add', () => setTimeout(() => setT(state.t), 0));
  try { map.fitBounds(layers.villages.getBounds().pad(0.08)); } catch { /* keep bbox view */ }

  if (D.routes) {
    const routeLines = L.geoJSON(D.routes, {
      style: (f) => ({
        color: String(f.properties.osnma || '').startsWith('FAILED') ? '#9A6200' : '#2B746E',
        weight: 3,
        opacity: 0.9,
        dashArray: f.properties.on_time ? null : '6 6',
      }),
      onEachFeature: (f, l) => l.bindPopup(
        `<b>${f.properties.crew}</b> job ${f.properties.seq} → ${f.properties.mast_id}<br>`
        + `Arrive T+${f.properties.arrive_h} h · deadline T+${f.properties.deadline_h} h ${f.properties.on_time ? '✔' : '✖ late'}<br>`
        + `OSNMA: ${f.properties.osnma}`,
      ),
    });
    const stops = D.routes.features.filter((f) => f.geometry && f.geometry.coordinates && f.geometry.coordinates.length).map((f) => {
      const cs = f.geometry.type === 'MultiLineString' ? f.geometry.coordinates[f.geometry.coordinates.length - 1] : f.geometry.coordinates;
      const [lon, lat] = cs[cs.length - 1];
      const bad = String(f.properties.osnma || '').startsWith('FAILED');
      return L.marker([lat, lon], { icon: svgIcon(CREW_SVG(bad ? '#9A6200' : '#2B746E'), 'crew-icon', 26, 26) })
        .bindTooltip(`${f.properties.crew} → ${f.properties.mast_id}`);
    });
    layers.routes = L.featureGroup([routeLines, ...stops]).addTo(map);
  }

  if (D.depots) {
    layers.depots = L.geoJSON(D.depots, {
      pointToLayer: (f, ll) => L.marker(ll, { icon: svgIcon(DEPOT_SVG, 'depot-icon', 30, 36, 34) }),
      onEachFeature: (f, l) => l.bindTooltip(f.properties.name),
    }).addTo(map);
  }

  if (D.osnmaTrack && Array.isArray(D.osnmaTrack.features) && D.osnmaTrack.features.length) {
    layers.osnmaTrack = L.geoJSON(D.osnmaTrack, {
      pointToLayer: (f, ll) => {
        const st = f.properties.osnma;
        const c = st === 'AUTHENTICATED' ? '#2B746E' : st === 'FAILED' ? '#A8352A' : '#8C8174';
        return L.circleMarker(ll, { radius: 4, color: '#FFFFFF', weight: 1.5, fillColor: c, fillOpacity: 0.95 });
      },
      onEachFeature: (f, l) => {
        const p = f.properties;
        const tag = p.simulated ? '<span class="badge SIMULATED">SIMULATED</span>' : '<span class="badge REAL">REAL</span>';
        l.bindPopup(`<b>Galileo OSNMA</b> ${tag}<br>Status: <b>${p.osnma}</b> (${p.n_auth_sats} sats)<br>${p.t_utc}<br>${p.source || ''}`);
      },
    }).addTo(map);
  }

  const overlays = {
    'Power lines at risk': layers.lines,
    'Phone masts': layers.masts,
    Villages: layers.villages,
  };
  if (layers.routes) overlays['Crew routes'] = layers.routes;
  if (layers.blocked) overlays['Blocked roads'] = layers.blocked;
  if (layers.s1) overlays['Storm damage (satellite)'] = layers.s1;
  if (layers.depots) overlays['Fire stations'] = layers.depots;
  if (layers.osnmaTrack) {
    // the C01 track is a replay of the sample recording on a demo route unless it came from a crew phone
    const demo = D.osnmaTrack.features.some((f) => f.properties && f.properties.simulated);
    overlays[tr('osnmaTitle') + (demo ? tr('osnmaDemo') : '')] = layers.osnmaTrack;
  }
  if (m.s1_images) {
    const b = m.s1_images.bounds;
    const [d0, d1] = m.s1_images.dates;
    overlays[`Satellite before storm (${d0})`] = L.imageOverlay('data/' + m.s1_images.pre, b, { opacity: 0.8 });
    overlays[`Satellite after storm (${d1})`] = L.imageOverlay('data/' + m.s1_images.post, b, { opacity: 0.8 });
  }
  state.layerControl = L.control.layers(null, overlays, { collapsed: true }).addTo(map);
}
