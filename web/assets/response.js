/* Crew-response simulation: fire-station crews drive their routes (routes.geojson) minute by minute, masts switch
   to generator power on arrival, and a map panel counts crews, generators and people protected. Plays as a replay
   ("Watch crews respond") and follows the normal hourly timeline otherwise. Only shows what the dispatch plan says;
   positions between depot and mast are interpolated at constant speed along the road route. */
import { fmtN } from './labels.js';
import { state } from './state.js';
import { tr } from './i18n.js';
import { h } from './dom.js';
import { crewPopup, blockedPopup } from './popup.js';

const TEAL = '#2B746E';
const AMBER = '#9A6200';
const IDLE = '#8C8174';
const REPLAY_MS = 20000; // replay length at 1x speed

const R = { legs: [], crews: [], held: [], events: [], group: null, hud: null, raf: null, onDone: null, mastEls: null, pulsed: new Set() };

const crewSvg = (c, glyph) => `<svg viewBox="0 0 40 40" aria-hidden="true"><circle cx="20" cy="20" r="17" fill="#FFFFFF"/><circle cx="20" cy="20" r="14" fill="${c}"/>${glyph}</svg>`;
const BOLT = '<path d="M22.5 9 L14 22 H20 L18 31 L27 17.5 H21Z" fill="#FFFFFF"/>';
const CROSS = '<path d="M14 14 L26 26 M26 14 L14 26" stroke="#FFFFFF" stroke-width="3.4" stroke-linecap="round"/>';
const icon = (html, cls, s) => L.divIcon({ className: cls, html, iconSize: [s, s], iconAnchor: [s / 2, s / 2], popupAnchor: [0, -s / 2] });
const failed = (p) => String((p && p.osnma) || '').startsWith('FAILED');

/* Roadblocks on the crews' way (pipeline: routes.geojson avoided_ids / crossed_ids, detours.geojson, blocked_roads
   block_id). Purple = road trees may block (same hue as the blocked-road layer). */
const PURPLE = '#6B3FA0';
const NO_ENTRY = `<svg viewBox="0 0 40 40" aria-hidden="true"><circle cx="20" cy="20" r="17" fill="#FFFFFF"/><circle cx="20" cy="20" r="14" fill="${PURPLE}"/><rect x="11" y="17" width="18" height="6" rx="2" fill="#FFFFFF"/></svg>`;
const CLEARED = `<svg viewBox="0 0 40 40" aria-hidden="true"><circle cx="20" cy="20" r="17" fill="#FFFFFF"/><circle cx="20" cy="20" r="14" fill="${TEAL}"/><path d="M13 20.5 L18 25.5 L27.5 15" fill="none" stroke="#FFFFFF" stroke-width="3.6" stroke-linecap="round" stroke-linejoin="round"/></svg>`;
export const RB_ICONS = { NO_ENTRY, CLEARED };
const ids = (v) => String(v || '').split(',').filter(Boolean);
const midpoint = (pts) => pts[Math.floor(pts.length / 2)] || pts[0];

/** Fraction (0..1) of the leg's road distance at the route vertex nearest to `ll`. */
function fracNear(leg, ll) {
  let best = 0, bd = Infinity;
  leg.pts.forEach((p, i) => { const d = p.distanceTo(ll); if (d < bd) { bd = d; best = i; } });
  const total = leg.cum[leg.cum.length - 1] || 1;
  return leg.cum[best] / total;
}

/** Block markers and the route a crew did not take, per leg. */
function buildRoadblocks(group) {
  const { D } = state;
  const byId = new Map(((D.blocked || {}).features || []).filter((f) => f.properties.block_id).map((f) => [String(f.properties.block_id), f]));
  R.blocks = [];
  if (!byId.size) return;
  const drawn = new Map();
  const blockMarker = (id) => {
    if (drawn.has(id)) return drawn.get(id);
    const f = byId.get(id);
    if (!f) return null;
    const pts = flatten(f.geometry);
    if (!pts.length) return null;
    L.polyline(pts, { color: '#FFFFFF', weight: 9, opacity: 0.9, interactive: false }).addTo(group);
    L.polyline(pts, { color: PURPLE, weight: 5, opacity: 1, dashArray: '6 5' }).bindPopup(() => blockedPopup(f.properties)).addTo(group);
    const m = L.marker(midpoint(pts), { icon: icon(NO_ENTRY, 'rb-icon rb-open', 24), zIndexOffset: 1500, keyboard: false,
      title: tr('rbTitle') }).bindPopup(() => blockedPopup(f.properties))
      // short permanent label so the audience can read what the symbol means without clicking
      .bindTooltip('', { permanent: true, direction: drawn.size % 2 ? 'left' : 'right', offset: [drawn.size % 2 ? -12 : 12, 0], className: 'rb-label', interactive: false }).addTo(group);
    const b = { id, f, marker: m, at: midpoint(pts), state: 'open', passedAt: Infinity };
    drawn.set(id, b);
    R.blocks.push(b);
    return b;
  };
  const naive = new Map(((D.detours || {}).features || []).map((f) => [`${f.properties.crew}|${f.properties.mast_id}`, f]));
  for (const leg of R.legs) {
    leg.blocks = [];
    for (const id of ids(leg.p.avoided_ids)) { const b = blockMarker(id); if (b) leg.blocks.push({ b, kind: 'avoided' }); }
    for (const id of ids(leg.p.crossed_ids)) {
      const b = blockMarker(id);
      if (!b) continue;
      const frac = fracNear(leg, b.at);
      b.passedAt = Math.min(b.passedAt, leg.p.depart_h + frac * (leg.p.arrive_h - leg.p.depart_h));
      leg.blocks.push({ b, kind: 'crossed', frac });
    }
    const nf = naive.get(`${leg.p.crew}|${leg.p.mast_id}`);
    if (nf) {
      leg.naive = L.polyline(flatten(nf.geometry), { color: PURPLE, weight: 3, opacity: 0.8, dashArray: '2 6', lineCap: 'round' })
        .bindTooltip(() => h('span', {}, tr('rbNaive'))).addTo(group);
    }
  }
}

/** Fly the map to the roadblocks on crew routes and the roads not taken (used by the auto tour). Returns false when there are none. */
export function focusRoadblocks(mode = 'all') {
  if (!state.map || !(R.blocks || []).length) return false;
  // 'detour': the road a crew did not take, its block and the route it drove instead (falls back to 'all')
  const det = mode === 'detour' ? R.legs.find((l) => l.naive) : null;
  if (det) {
    const b = det.naive.getBounds();
    (det.blocks || []).forEach((x) => b.extend(x.b.at));
    b.extend(det.done.getBounds().isValid() ? det.done.getBounds() : L.latLngBounds(det.pts));
    state.map.flyToBounds(b.pad(0.25), { duration: 0.9, maxZoom: 14 });
    return true;
  }
  const b = L.latLngBounds(R.blocks.map((x) => x.at));
  R.legs.forEach((l) => { if (l.naive) b.extend(l.naive.getBounds()); });
  state.map.flyToBounds(b.pad(0.3), { duration: 0.9, maxZoom: 13 });
  return true;
}

/** Block marker state at hour tf: a crossed road turns "passed" when the first crew gets there (plan on); any block
    turns "cleared" at its cleared_by_h (model estimate). */
function paintRoadblocks(tf, on) {
  for (const leg of R.legs) if (leg.naive) leg.naive.setStyle({ opacity: on ? 0.85 : 0.3 });
  for (const b of R.blocks || []) {
    const cl = Number(b.f.properties.cleared_by_h);
    const st = on && tf >= b.passedAt ? 'passed' : (Number.isFinite(cl) && tf >= cl ? 'cleared' : 'open');
    const pb = Math.round(Number(b.f.properties.p_block) * 100);
    const text = st === 'open' ? tr('rbLabelOpen').replaceAll('{p}', Number.isFinite(pb) ? pb : '–')
      : tr(st === 'passed' ? 'rbLabelPassed' : 'rbLabelCleared');
    if (b.label !== text) { b.label = text; b.marker.setTooltipContent(text); }
    const te = b.marker.getTooltip() && b.marker.getTooltip().getElement();
    if (te) te.classList.toggle('rb-ok', st !== 'open');
    if (st === b.state) continue;
    b.state = st;
    b.marker.setIcon(icon(st === 'open' ? NO_ENTRY : CLEARED, `rb-icon rb-${st}`, 24));
    const el = b.marker.getElement && b.marker.getElement();
    if (el) el.title = tr(st === 'open' ? 'rbTitle' : st === 'passed' ? 'rbPassed' : 'rbCleared');
  }
}

/** "T+2:34" style clock for a fractional hour. */
export function clock(tf) {
  const m = Math.round(tf * 60);
  return `T+${Math.floor(m / 60)}:${String(m % 60).padStart(2, '0')}`;
}

function flatten(g) {
  if (!g || !g.coordinates) return [];
  const cs = g.type === 'MultiLineString' ? g.coordinates.flat() : g.coordinates;
  return cs.map(([lon, lat]) => L.latLng(lat, lon));
}

/** Point `frac` (0..1) of the way along `leg` by road distance, plus the travelled part of the line. */
function along(leg, frac) {
  const { pts, cum } = leg;
  const total = cum[cum.length - 1];
  if (pts.length < 2 || total <= 0) return { pos: pts[pts.length - 1], done: pts };
  const d = Math.max(0, Math.min(1, frac)) * total;
  let i = 1;
  while (i < cum.length - 1 && cum[i] < d) i += 1;
  const seg = cum[i] - cum[i - 1] || 1;
  const k = (d - cum[i - 1]) / seg;
  const a = pts[i - 1], b = pts[i];
  const pos = L.latLng(a.lat + (b.lat - a.lat) * k, a.lng + (b.lng - a.lng) * k);
  return { pos, done: [...pts.slice(0, i), pos] };
}

function depotLatLng(name) {
  const f = ((state.D.depots || {}).features || []).find((x) => x.properties.name === name);
  return f && f.geometry ? L.latLng(f.geometry.coordinates[1], f.geometry.coordinates[0]) : null;
}

function buildEvents() {
  const ev = [];
  const legs = R.legs;
  if (!legs.length) return ev;
  const start = Math.min(...legs.map((l) => l.p.depart_h));
  const stations = new Set(R.crews.map((c) => c.legs[0].p.depot)).size;
  ev.push({ t: 0, kind: 'info', text: tr('rsAlerted') });
  ev.push({ t: start, kind: 'go', text: tr('rsLeave').replaceAll('{n}', R.crews.length).replaceAll('{s}', stations) });
  R.held.forEach((c) => ev.push({ t: start, kind: 'held', text: tr('rsHeld').replaceAll('{c}', c.crew) }));
  legs.forEach((l) => ev.push({ t: l.p.arrive_h, kind: l.p.on_time ? 'ok' : 'late', leg: l,
    text: tr(l.p.on_time ? 'rsArrive' : 'rsArriveLate').replaceAll('{c}', l.p.crew).replaceAll('{m}', l.p.mast_id).replaceAll('{p}', fmtN(Math.round(l.p.people_value || 0)))
      .replaceAll('{b}', Math.abs(l.p.deadline_h - l.p.arrive_h).toFixed(1)) }));
  const fmt1 = (v) => Number(v).toLocaleString(state.lang === 'lt' ? 'lt-LT' : 'en-GB', { maximumFractionDigits: 1 });
  legs.filter((l) => Number(l.p.avoided_blocks) > 0).forEach((l) => ev.push({ t: l.p.depart_h + 0.02, kind: 'detour', leg: l,
    text: tr('rsDetour').replaceAll('{c}', l.p.crew).replaceAll('{n}', l.p.avoided_blocks)
      .replaceAll('{p}', Math.round(Number(l.p.avoided_p_max) * 100)).replaceAll('{d}', fmt1(l.p.detour_min)) }));
  legs.forEach((l) => (l.blocks || []).filter((x) => x.kind === 'crossed').forEach((x) => ev.push({
    t: l.p.depart_h + x.frac * (l.p.arrive_h - l.p.depart_h), kind: 'cross', leg: l,
    text: tr('rsCross').replaceAll('{c}', l.p.crew).replaceAll('{p}', Math.round(Number(x.b.f.properties.p_block) * 100)) })));
  const last = legs.reduce((a, b) => (b.p.arrive_h > a.p.arrive_h ? b : a));
  const onTime = legs.filter((l) => l.p.on_time).length;
  ev.push({ t: last.p.arrive_h + 0.01, kind: 'done', text: tr('rsAllDone').replaceAll('{n}', legs.length).replaceAll('{k}', onTime) });
  return ev.sort((a, b) => a.t - b.t);
}

/** Build the routes layer (planned road lines, travelled lines, crew markers, held-back crews). Returns a featureGroup or null. */
export function buildResponseLayer() {
  const { D } = state;
  R.legs = []; R.crews = []; R.held = []; R.mastEls = null; R.pulsed = new Set();
  if (!D.routes || !Array.isArray(D.routes.features)) return null;
  const group = L.featureGroup();
  D.routes.features.forEach((f) => {
    const pts = flatten(f.geometry);
    if (pts.length < 1) return;
    const cum = [0];
    for (let i = 1; i < pts.length; i += 1) cum.push(cum[i - 1] + pts[i - 1].distanceTo(pts[i]));
    const bad = failed(f.properties);
    const plan = L.polyline(pts, { color: bad ? AMBER : TEAL, weight: 3, opacity: 0.35, dashArray: '2 7', lineCap: 'round' })
      .bindPopup(() => crewPopup(f.properties)).addTo(group);
    const casing = L.polyline([], { color: '#FFFFFF', weight: 7, opacity: 0.85, lineCap: 'round', lineJoin: 'round', interactive: false }).addTo(group);
    const done = L.polyline([], { color: bad ? AMBER : TEAL, weight: 4, opacity: 1, lineCap: 'round', lineJoin: 'round', dashArray: f.properties.on_time ? null : '6 6' })
      .bindPopup(() => crewPopup(f.properties)).addTo(group);
    R.legs.push({ p: f.properties, pts, cum, plan, casing, done });
  });
  const byCrew = new Map();
  R.legs.forEach((l) => { const k = String(l.p.crew); if (!byCrew.has(k)) byCrew.set(k, []); byCrew.get(k).push(l); });
  for (const [crew, legs] of byCrew) {
    legs.sort((a, b) => (a.p.seq || 0) - (b.p.seq || 0) || a.p.depart_h - b.p.depart_h);
    const marker = L.marker(legs[0].pts[0], { title: `Crew ${crew}`, icon: icon(crewSvg(IDLE, BOLT), 'crew-icon rs-crew', 26), zIndexOffset: 2000, keyboard: false })
      .bindTooltip(() => h('span', {}, `${crew} → ${legs.map((l) => l.p.mast_id).join(' → ')}`))
      .bindPopup(() => crewPopup(legs[0].p)).addTo(group);
    R.crews.push({ crew, legs, marker, mode: '' });
  }
  // crews the plan left at the station because Galileo OSNMA could not verify their position (meta.crews)
  ((D.meta && D.meta.crews) || []).filter((c) => failed(c) && !byCrew.has(String(c.crew))).forEach((c) => {
    const ll = depotLatLng(c.depot);
    if (!ll) return;
    const m = L.marker(ll, { title: `Crew ${c.crew}`, icon: icon(crewSvg(AMBER, CROSS), 'crew-icon rs-held', 22), keyboard: false })
      .bindTooltip(() => h('span', {}, `${c.crew}: ${tr('rsHeldShort')}`));
    R.held.push({ crew: c.crew, depot: c.depot, marker: m });
    m.addTo(group);
  });
  buildRoadblocks(group);
  R.events = buildEvents();
  R.group = group;
  return group;
}

/** Window of the replay: just before the first departure to just after the last arrival. */
export function responseWindow() {
  if (!R.legs.length) return null;
  const a = Math.min(...R.legs.map((l) => l.p.depart_h));
  const b = Math.max(...R.legs.map((l) => l.p.arrive_h));
  return [Math.max(0, a - 0.25), b + 0.4];
}

function mastElements() {
  if (R.mastEls) return R.mastEls;
  const out = new Map();
  if (state.layers.masts) state.layers.masts.eachLayer((l) => out.set(l.feature.properties.mast_id, l));
  R.mastEls = out;
  return out;
}

function pulse(leg) {
  if (!state.map || R.pulsed.has(leg) || matchMedia('(prefers-reduced-motion: reduce)').matches) return;
  R.pulsed.add(leg);
  const at = leg.pts[leg.pts.length - 1];
  const m = L.marker(at, { icon: L.divIcon({ className: 'rs-pulse', html: '<i></i>', iconSize: [60, 60], iconAnchor: [30, 30] }), interactive: false, keyboard: false }).addTo(state.map);
  setTimeout(() => m.remove(), 1800);
}

/** Put every crew, route and mast in its state at fractional hour `tf`. */
export function paintResponse(tf) {
  if (!R.legs.length) { renderHud(tf); return; }
  if (R.raf && R.lastHud && Math.abs(R.lastHud - tf) < 1 / 120) return;
  R.lastHud = tf;
  const on = state.usePlan;
  const replaying = Boolean(R.raf);
  const masts = mastElements();
  for (const leg of R.legs) {
    const { p } = leg;
    const started = on && tf >= p.depart_h;
    const arrived = on && tf >= p.arrive_h;
    leg.plan.setStyle({ opacity: on ? 0.45 : 0.22 });
    if (!started) { leg.done.setLatLngs([]); leg.casing.setLatLngs([]); } else {
      const pts = arrived ? leg.pts : along(leg, (tf - p.depart_h) / Math.max(0.01, p.arrive_h - p.depart_h)).done;
      leg.done.setLatLngs(pts); leg.casing.setLatLngs(pts);
    }
    const ml = masts.get(p.mast_id);
    const el = ml && ml.getElement && ml.getElement();
    if (el) { el.classList.toggle('gen', arrived); el.classList.toggle('awaited', on && started && !arrived); }
    if (arrived && replaying && tf - p.arrive_h < 0.2) pulse(leg);
  }
  for (const c of R.crews) {
    let pos = c.legs[0].pts[0], mode = 'idle', active = c.legs[0];
    if (on) {
      for (const leg of c.legs) {
        if (tf < leg.p.depart_h) break;
        active = leg;
        if (tf < leg.p.arrive_h) { pos = along(leg, (tf - leg.p.depart_h) / Math.max(0.01, leg.p.arrive_h - leg.p.depart_h)).pos; mode = 'drive'; } else { pos = leg.pts[leg.pts.length - 1]; mode = 'work'; }
      }
      if (mode === 'idle') mode = 'ready';
    }
    c.marker.setLatLng(pos);
    c.active = active;
    if (c.mode !== mode) {
      c.mode = mode;
      const bad = failed(active.p);
      c.marker.setIcon(icon(crewSvg(mode === 'idle' ? IDLE : bad ? AMBER : TEAL, BOLT), `crew-icon rs-crew rs-${mode}`, mode === 'drive' ? 30 : 26));
      c.marker.setPopupContent(() => crewPopup(c.active.p));
    }
  }
  paintRoadblocks(tf, on);
  if (replaying) document.getElementById('tlabel').textContent = `${clock(tf)} · ${tr('rsReplayTag')}`;
  renderHud(tf);
  paintGantt(tf);
}

/* ---------- map panel ---------- */
export function addResponseHud(map) {
  if (R.hud) return;
  const ctl = L.control({ position: 'topright' }); // the tall legend owns the left side
  ctl.onAdd = () => {
    const el = L.DomUtil.create('div', 'rs-hud');
    L.DomEvent.disableClickPropagation(el); L.DomEvent.disableScrollPropagation(el);
    R.hudBody = h('div', { className: 'rs-body' });
    R.hudBtn = h('button', { type: 'button', className: 'rs-play', onclick: () => {
      const running = Boolean(R.raf);
      if (hooks.user) hooks.user(); // stops story mode / playback first
      if (running) stopResponse(); else playResponse();
    } });
    el.append(R.hudBody, R.hudBtn);
    return el;
  };
  ctl.addTo(map);
  R.hud = ctl.getContainer();
}

function stat(v, l, cls) { return h('div', { className: `rs-stat ${cls || ''}` }, h('b', {}, String(v)), h('span', {}, l)); }

function renderHud(tf) {
  const el = R.hud;
  if (!el) return;
  // only the crew view shows the panel (UI_PLAN §4.8); a running replay always does
  if (!R.legs.length || (state.view && state.view !== 'crews' && !R.raf)) { el.hidden = true; return; }
  el.hidden = false;
  const on = state.usePlan;
  R.hudBtn.textContent = R.raf ? tr('rsStop') : tr('rsPlay');
  R.hudBtn.removeAttribute('title');
  el.classList.toggle('off', !on && !R.raf);
  if (!on && !R.raf) {
    // plan off: only the replay button shows (UI_PLAN §4.8); the explanation stays as its tooltip
    R.hudBody.replaceChildren();
    R.hudBtn.title = tr('rsOffNote').replaceAll('{n}', R.crews.length);
    return;
  }
  const arrived = R.legs.filter((l) => tf >= l.p.arrive_h);
  const driving = R.crews.filter((c) => c.mode === 'drive').length;
  const ready = R.crews.filter((c) => c.mode === 'ready').length;
  const kids = [h('div', { className: 'rs-title' }, `${tr('rsTitle')} · `, h('span', { className: 'rs-clock' }, clock(tf))),
    h('div', { className: 'rs-stats' }, stat(ready, tr('rsReady'), 'idle'), stat(driving, tr('rsDriving'), 'drive'), stat(`${arrived.length}/${R.legs.length}`, tr('rsGens'), 'gen'))];
  // the planner's people_value sum is not shown here: the headline is meta.people_kept_connected (UI_PLAN §6)
  const bar = h('div', { className: 'rs-progress', role: 'progressbar', 'aria-valuemin': 0, 'aria-valuemax': R.legs.length, 'aria-valuenow': arrived.length });
  const fill = h('i'); fill.style.width = `${(arrived.length / R.legs.length * 100).toFixed(0)}%`; bar.append(fill);
  kids.push(bar);
  const seen = R.events.filter((e) => e.t <= tf + 1e-6).slice(-3).reverse();
  if (seen.length) kids.push(h('ol', { className: 'rs-feed', 'aria-live': R.raf ? 'off' : 'polite' }, ...seen.map((e, i) => h('li', { className: `rs-ev ${e.kind}${i === 0 ? ' new' : ''}` }, h('time', {}, clock(e.t)), h('span', {}, e.text)))));
  const final = arrived.length === R.legs.length && state.D.meta && state.D.meta.people_kept_connected != null;
  if (final) kids.push(h('p', { className: 'rs-note' }, tr('rsModel').replaceAll('{k}', fmtN(state.D.meta.people_kept_connected))));
  R.hudBody.replaceChildren(...kids);
}

/* ---------- replay ---------- */
let hooks = { setT: null, setPlan: null, before: null, user: null };
/** app.js passes the timeline functions in (avoids an import cycle with panels.js). */
export function wireResponse(h0) { hooks = { ...hooks, ...h0 }; }
export const responseRunning = () => Boolean(R.raf);

export function stopResponse() {
  if (R.raf) cancelAnimationFrame(R.raf);
  const wasRunning = Boolean(R.raf);
  R.raf = null;
  if (wasRunning && hooks.setT) hooks.setT(state.t);
  const done = R.onDone; R.onDone = null;
  if (done) done(false);
}

/** Animate the dispatch from just before departure to after the last arrival; `onDone(true)` when it finishes. */
export function playResponse(onDone) {
  const win = responseWindow();
  if (!win) { if (onDone) onDone(false); return; }
  if (hooks.before) hooks.before();
  stopResponse();
  if (!state.usePlan && hooks.setPlan) hooks.setPlan(true);
  R.pulsed = new Set();
  if (state.map && R.group) { try { state.map.flyToBounds(R.group.getBounds().pad(0.05), { duration: 0.8, paddingBottomRight: [R.hud && R.hud.offsetWidth < state.map.getSize().x / 2 ? R.hud.offsetWidth + 10 : 0, 0] }); } catch { /* keep view */ } }
  const [a, b] = win;
  if (matchMedia('(prefers-reduced-motion: reduce)').matches) {
    state.tf = b; hooks.setT(Math.floor(b)); paintResponse(b);
    if (onDone) onDone(true);
    return;
  }
  R.onDone = onDone || null;
  const t0 = performance.now();
  const frame = (now) => {
    const tf = Math.min(b, a + (now - t0) / (REPLAY_MS / state.playbackSpeed) * (b - a));
    state.tf = tf;
    if (Math.floor(tf) !== state.t) hooks.setT(Math.floor(tf)); // hourly layers (villages, stats, chart)
    paintResponse(tf);
    if (tf < b) { R.raf = requestAnimationFrame(frame); return; }
    R.raf = null;
    document.getElementById('tlabel').textContent = clock(tf);
    renderHud(tf);
    const done = R.onDone; R.onDone = null;
    if (done) done(true);
  };
  R.raf = requestAnimationFrame(frame);
  renderHud(a);
}

/* ---------- Crews tab: who arrives when, against each mast's battery ---------- */
export function renderResponseGantt() {
  const host = document.getElementById('dispGantt');
  if (!host) return;
  const legs = [...R.legs].sort((x, y) => x.p.arrive_h - y.p.arrive_h);
  if (!legs.length) { host.replaceChildren(); host.hidden = true; return; }
  host.hidden = false;
  const maxH = Math.ceil(Math.max(...legs.map((l) => Math.max(l.p.deadline_h, l.p.arrive_h))) + 0.5);
  const rowH = 17, top = 22, left = 78, W = 380, plotW = W - left - 8, H = top + legs.length * rowH + 8;
  const x = (t) => left + (t / maxH) * plotW;
  const NS = 'http://www.w3.org/2000/svg';
  const n = (tag, attrs, text) => { const e = document.createElementNS(NS, tag); Object.entries(attrs).forEach(([k, v]) => e.setAttribute(k, v)); if (text != null) e.textContent = text; return e; };
  const svg = n('svg', { viewBox: `0 0 ${W} ${H}`, class: 'rs-gantt', role: 'img', 'aria-label': tr('rsGanttTitle') });
  for (let t = 0; t <= maxH; t += 2) {
    svg.append(n('line', { x1: x(t), x2: x(t), y1: top - 4, y2: H - 6, stroke: 'var(--line)', 'stroke-width': 1 }), n('text', { x: x(t), y: 12, 'text-anchor': 'middle', 'font-size': 10, fill: 'var(--muted)' }, `T+${t}`));
  }
  legs.forEach((l, i) => {
    const y = top + i * rowH;
    const { p } = l;
    const g = n('g', {});
    g.append(n('title', {}, `${p.crew} → ${p.mast_id}: ${tr('rsGDrive')} ${clock(p.depart_h)}–${clock(p.arrive_h)}, ${tr('rsGBattery')} ${clock(p.deadline_h)}`));
    g.append(n('text', { x: left - 6, y: y + 12, 'text-anchor': 'end', 'font-size': 10, fill: 'var(--text)' }, `${p.crew} → ${p.mast_id}`));
    g.append(n('rect', { x: x(0), y: y + 4, width: x(p.deadline_h) - x(0), height: 8, rx: 4, fill: 'var(--warn-soft)' }));
    g.append(n('line', { x1: x(p.deadline_h), x2: x(p.deadline_h), y1: y + 2, y2: y + 14, stroke: 'var(--bad)', 'stroke-width': 2 }));
    g.append(n('rect', { x: x(p.depart_h), y: y + 3, width: Math.max(2, x(p.arrive_h) - x(p.depart_h)), height: 10, rx: 3, fill: failed(p) ? AMBER : 'var(--good)' }));
    g.append(n('circle', { cx: x(p.arrive_h), cy: y + 8, r: 4, fill: p.on_time ? 'var(--good)' : 'var(--bad)', stroke: 'var(--card)', 'stroke-width': 1.5 }));
    svg.append(g);
  });
  const cur = n('line', { x1: x(0), x2: x(0), y1: top - 6, y2: H - 4, stroke: 'var(--primary)', 'stroke-width': 2, class: 'rs-cursor' });
  svg.append(cur);
  const key = h('div', { className: 'rs-gkey' },
    h('span', { className: 'k drive' }), tr('rsGDrive'), h('span', { className: 'k batt' }), tr('rsGBattery'), h('span', { className: 'k dead' }), tr('rsGEmpty'));
  host.replaceChildren(h('h3', {}, tr('rsGanttTitle')), h('p', { className: 'sub' }, tr('rsGanttSub')), key, svg);
  R.gantt = { cur, x, maxH };
  paintGantt(state.tf ?? state.t);
}

export function paintGantt(tf) {
  if (!R.gantt) return;
  const { cur, x, maxH } = R.gantt;
  if (!cur.isConnected) return;
  const xx = x(Math.max(0, Math.min(tf, maxH)));
  cur.setAttribute('x1', xx); cur.setAttribute('x2', xx);
}

