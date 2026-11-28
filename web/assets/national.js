/* National view (PLAN_V2 A7): municipality choropleth, municipality picker, Lithuania-wide fire stations and
   totals. Optional: the page works unchanged when web/data/national.json is absent (district mode). */
import { state, ramp } from './state.js';
import { tr } from './i18n.js';
import { h } from './dom.js';
import { num } from './popup.js';

export const DETAIL_SLUG = 'varenos-r';
const CHORO_MAX_ZOOM = 9; // below this zoom the choropleth is filled; above it only outlines stay

const esc = (s) => String(s ?? '').replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const byslug = () => Object.fromEntries(((state.D.national || {}).municipalities || []).map((r) => [r.slug, r]));

/** Share of a municipality's people expected without 112 at the hour shown (falls back to the peak). */
function shareAt(row, t) {
  if (!row || !row.population) return null;
  const s = row[state.usePlan ? 'expected_people_without_112_plan' : 'expected_people_without_112'];
  const v = s && s[t] !== undefined ? s[t] : (row.peak_people_without_112 || {}).no_plan;
  return v === undefined || v === null ? null : v / row.population;
}

/** Reload the page on another municipality (every panel, chart and layer is built from one dataset). */
export function selectMuni(slug) {
  const q = new URLSearchParams(location.hash.replace(/^#/, ''));
  if (!slug || slug === DETAIL_SLUG) q.delete('m'); else q.set('m', slug);
  q.delete('v');
  location.hash = q.toString();
  location.reload();
}

function muniTooltip(p, row) {
  const peak = row && row.peak_people_without_112 ? row.peak_people_without_112.no_plan : null;
  const share = shareAt(row, state.t);
  return `<b>${esc(p.name)}</b>${p.detail ? ` · <i>${tr('natDetail')}</i>` : ''}<br>`
    + (row && row.status === 'ok'
      ? `${tr('natAtHour')} T+${state.t}: ${num(share === null ? 0 : share * 100, 1)} %<br>${tr('natPeak')}: ${num(peak)}`
        + `<br>${tr('natMastsRisk')}: ${num(row.masts_at_risk)} / ${num(row.masts)}`
      : tr('natNotRun'));
}

/** Fill colour per municipality: share of people without 112 at hour t, on the village risk ramp
    (stretched x5, a municipality-wide share is much smaller than a village probability). */
export function paintNational(t) {
  const L1 = state.layers.municipalities;
  if (!L1) return;
  const rows = byslug();
  const far = state.map.getZoom() < CHORO_MAX_ZOOM;
  L1.eachLayer((l) => {
    const row = rows[l.feature.properties.slug];
    const s = shareAt(row, t);
    const current = l.feature.properties.slug === (state.muni || DETAIL_SLUG);
    l.setStyle({
      fillColor: s === null ? '#BDB5AA' : ramp(Math.min(1, s * 5)),
      fillOpacity: far ? (s === null ? 0.15 : 0.6) : 0,
      color: current ? '#2B2620' : '#6E655B',
      weight: current ? 2.5 : 0.8,
      opacity: far || current ? 0.9 : 0.5,
    });
  });
}

function stationColor(kind) { return kind === 'PGT' ? '#B8472F' : kind === 'UK' ? '#D9824F' : '#8C8174'; }

/** Build the national layers; returns overlays for the layer control. */
export function buildNational() {
  const { D, layers, map } = state;
  const overlays = {};
  if (D.municipalities && D.national) {
    const rows = byslug();
    layers.municipalities = L.geoJSON(D.municipalities, {
      style: { weight: 0.8, fillOpacity: 0.6 },
      onEachFeature: (f, l) => {
        l.bindTooltip(() => muniTooltip(f.properties, rows[f.properties.slug]), { sticky: true });
        l.on('click', () => { if (f.properties.slug !== (state.muni || DETAIL_SLUG)) selectMuni(f.properties.slug); });
      },
    }).addTo(map);
    layers.municipalities.bringToBack();
    map.on('zoomend', () => paintNational(state.t));
    overlays[tr('natLayer')] = layers.municipalities;
    renderPicker();
    renderNationalBox();
  }
  if (D.fireStations && D.fireStations.features && D.fireStations.features.length) {
    layers.fireStations = L.geoJSON(D.fireStations, {
      pointToLayer: (f, ll) => L.circleMarker(ll, {
        radius: 4, color: '#FFFFFF', weight: 1, fillColor: stationColor(f.properties.kind), fillOpacity: 0.95,
      }),
      onEachFeature: (f, l) => l.bindPopup(() => {
        const p = f.properties;
        return `<b>${esc(p.name)}</b><br>${tr('kind' + (p.kind || 'other'))} · ${esc(p.municipality || '')}`
          + `<br>${tr('popCrews')}: ${num(p.crews)} · ${tr('popSource')}: ${esc(p.source)}`;
      }),
    });
    const toggle = () => {
      if (map.getZoom() < CHORO_MAX_ZOOM) layers.fireStations.addTo(map); else map.removeLayer(layers.fireStations);
    };
    map.on('zoomend', toggle); toggle();
    overlays[tr('natStations')] = layers.fireStations;
  }
  return overlays;
}

function renderPicker() {
  const sel = document.getElementById('muniPicker');
  if (!sel) return;
  const rows = [...state.D.national.municipalities].sort((a, b) => a.name.localeCompare(b.name, 'lt'));
  sel.replaceChildren(...rows.map((r) => {
    const o = h('option', { value: r.slug }, r.name.replace(' savivaldybė', '') + (r.slug === DETAIL_SLUG ? ` (${tr('natDetail')})` : ''));
    if (r.status !== 'ok' && r.slug !== DETAIL_SLUG) o.disabled = true;
    return o;
  }));
  sel.value = state.muni || DETAIL_SLUG;
  sel.hidden = false;
  sel.onchange = () => selectMuni(sel.value);
}

/** One-line national summary under the scenario chip. */
export function renderNationalBox() {
  const n = state.D.national;
  const el = document.getElementById('scenario');
  if (!n || !el) return;
  const peak = n.peak_people_without_112 || {};
  el.title = `${tr('natTitle')}: ${num(n.municipalities_run)} / ${num(n.municipalities_total)} ${tr('natMunis')} · `
    + `${tr('natPeak')} ${num(peak.no_plan)} (${tr('planOn')}: ${num(peak.plan)}) · `
    + `${tr('natMastShare')} ${num((n.peak_mast_share || 0) * 100, 1)} %`;
  const detail = (state.muni || DETAIL_SLUG) === DETAIL_SLUG;
  el.textContent = `${state.D.meta.area} · ${state.D.meta.storm}${detail ? ` · ${tr('natDetail')}` : ''}`;
}
