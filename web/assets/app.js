/* Mobile Signal Blackout Forecaster - Web Command Center (WP09). Entry module: loads web/data, wires the UI. */
import { areaName, stormName } from './labels.js';
import { state, maxHour, getJson } from './state.js';
import { status, getData, renderStatus, finishLoading, REQUIRED } from './status.js';
import { tr, setText } from './i18n.js';
import { map, buildLayers, addLegend, renderLegend, rebuildLayerControl } from './map.js';
import { dataCredits } from './credits.js';
import { renderTimelineChart } from './chart.js';
import { renderDispatch, renderCrewStat } from './dispatch.js';
import { renderNodesLayer, renderSpaceChips, toggleLiveNodes } from './nodes.js';
import { startStory, stopStory, stopPlay, togglePlay } from './story.js';
import { wireResponse, playResponse, responseWindow } from './response.js';
import { setT, setPlan, showTab, showAlert, zoomTo, renderProvenance, renderPlanBox, syncBriefLink } from './panels.js';
import { wireExports, applyExportLabels } from './export.js';
import { readHash, writeHash } from './urlstate.js';
import { wirePopupActions } from './popup.js';
import { renderNationalBox, renderPicker, paintNational } from './national.js';
import { setView, wireViews, renderViewButtons, addDistrictMask, VIEWS } from './views.js';
import { startTour, stopTour, tourRunning, wireTour, retitleTour } from './tour.js';
import { focusRoadblocks, stopResponse } from './response.js';
import { resolveSource, go, isForecast } from './source.js';
import { clock } from './clock.js';
import { renderSourcePicker, renderStatusPill, renderForecastBanner, renderHitFirst, renderWeather, shownStatus } from './live.js';
import { renderOrders, wireOrders } from './orders.js';
import { detectServer, renderOps, renderPlanCompare, refreshOnServer } from './ops.js';
import { forecastNow, cachedWx, storeWx } from './weather.js';

// saved theme before any data loads (no flash of the wrong theme, also on the error page)
try { const theme = localStorage.getItem('theme'); if (theme === 'light' || theme === 'dark') document.documentElement.dataset.theme = theme; } catch { /* storage unavailable */ }

const byId = (id) => document.getElementById(id);

function applyLang() {
  const { D } = state;
  document.documentElement.lang = state.lang;
  setText('titleText', 'title');
  ['tagline', 'introEyebrow', 'introTitle', 'introLead', 'step1h', 'step1d', 'step2h', 'step3h', 'step2d', 'step3d',
    'mapTitle', 'mapSub', 'chartTitle', 'rankSub', 'dispSub', 'provSub', 'ewssQ', 'ewssA', 'osnmaQ', 'osnmaA',
    'hRank', 'hDisp', 'hAlert', 'hProv', 'tabVillages', 'tabCrews', 'tabData', 'tabOrders', 'hOrders', 'ordFooter',
    'hOps', 'opsSub', 'ordPrint', 'ordCopy', 'rankSortSoon', 'rankSortLikely', 'moreShow'].forEach((k) => setText(k));
  setText('emptyHint', isForecast() ? 'emptyHintForecast' : 'emptyHint');
  if (isForecast()) setText('step1d', 'step1dForecast');
  setText('lblPeople', 'peopleLbl'); setText('lblVill', 'villLbl'); setText('lblMasts', 'mastsLbl'); setText('lblCrews', 'crewsLbl');
  setText('hintPeople'); setText('hintVill'); setText('hintMasts'); setText('hintCrews');
  setText('planOff'); setText('planOn');
  setText('lblPlanToggle', 'planToggle');
  setText('introClose', 'introHide'); setText('introOpen', 'introShow');
  setText('reportBtn');
  setText('briefLink');
  applyExportLabels();
  syncBriefLink();
  document.getElementById('storyBtn').textContent = state.storyTimer ? tr('storyStop') : tr('storyBtn');
  document.getElementById('play').textContent = state.playTimer ? tr('pauseBtn') : tr('playBtn');
  document.getElementById('villageSearch').placeholder = searchPlaceholder();
  document.title = tr('docTitle');
  document.getElementById('langBtn').textContent = state.lang === 'en' ? 'LT' : 'EN';
  document.getElementById('presentBtn').textContent = tr(state.present ? 'presentExit' : 'presentBtn');
  document.getElementById('tourBtn').textContent = tr(tourRunning() ? 'tourStop' : 'tourBtn');
  renderViewButtons();
  retitleTour();
  if (state.D && state.D.meta) {
    renderProvenance(state.D.meta); renderSourcePicker(); renderStatusPill(); renderForecastBanner(); renderHitFirst();
    renderOrders(); renderOps(); renderPlanCompare(); renderWeather();
    if (state.D.national && state.D.municipalities) { renderPicker(); renderNationalBox(); }
  }
  document.querySelector('.skip-link').textContent = tr('skipMap');
  for (const [id, key] of [['themeBtn','themeLabel'], ['map','mapLabel'], ['slider','sliderLabel'], ['stepBack','stepBackLabel'], ['stepFwd','stepFwdLabel'], ['speedBtn','speedLabel'],
    ['muniPicker', 'ariaMuni'], ['scenarioPicker', 'ariaScenario'], ['moreSummary', 'ariaMore'], ['viewSeg', 'ariaViews'], ['tabs', 'ariaTabs'],
    ['villageSearch', 'ariaSearch'], ['storyClose', 'storyCloseLabel'], ['introClose', 'introHide']]) { const el = byId(id); if (el) el.setAttribute('aria-label', tr(key)); }
  for (const [id, key] of [['tourBtn', 'tourTitle'], ['presentBtn', 'presentTitle'], ['liveNodesBtn', 'liveNodesTitle'], ['langBtn', 'langTitle'], ['fcNowBtn', 'fcNowTitle']]) byId(id).title = tr(key);
  byId('liveNodesBtn').textContent = tr('liveNodesBtn');
  byId('fcNowBtn').textContent = tr('fcNowBtn');
  document.querySelector('.side .seg').setAttribute('aria-label', tr('ariaPlanSeg'));
  document.querySelector('.rank-sort').setAttribute('aria-label', tr('ariaSort'));
  document.querySelector('#timelineTable caption').textContent = tr('chartCaption');
  const headers = document.querySelectorAll('#timelineTable th');
  [tr('chartHour'), tr('chartNoPlan'), tr('chartPlan')].forEach((label, i) => { headers[i].textContent = label; });
  document.querySelectorAll('#keyMoments button').forEach((button) => { button.textContent = `${tr(button.dataset.label)} · ${clock(button.dataset.hour, 0)}`; });
  document.querySelectorAll('#timelineMarks option').forEach((option) => { option.label = tr(option.dataset.label); });
  document.querySelector('#bottomnav [data-nav="map"]').textContent = tr('navMap');
  [['villages', 'tabVillages'], ['orders', 'navOrders'], ['crews', 'tabCrews'], ['data', 'tabData']].forEach(([k, kk]) => {
    document.querySelector(`#bottomnav [data-nav="${k}"]`).textContent = tr(kk);
  });
  renderStatus();
  updateFooter();
  renderSpaceChips();
  renderLegend();
  rebuildLayerControl();
  document.querySelector('.kbd-hint').textContent = tr('keyboardHint');
  if (D.meta) {
    renderPlanBox(D.meta);
    renderTimelineChart();
    renderDispatch();
    if (D.villages) setT(state.t);
    if (state.selectedVillageId) showAlert(state.selectedVillageId);
    else document.getElementById('alert').textContent = tr('alertPrompt');
  }
  writeHash();
}

function updateFooter() {
  document.getElementById('footerText').textContent = dataCredits(state.D.meta);
}

function wireControls() {
  const slider = document.getElementById('slider');
  slider.max = String(maxHour());
  document.getElementById('themeBtn').addEventListener('click', () => {
    const dark = document.documentElement.dataset.theme === 'dark' || (!document.documentElement.dataset.theme && matchMedia('(prefers-color-scheme: dark)').matches);
    document.documentElement.dataset.theme = dark ? 'light' : 'dark';
    try { localStorage.setItem('theme', document.documentElement.dataset.theme); } catch { /* storage unavailable */ }
  });
  for (const [id, delta] of [['stepBack', -1], ['stepFwd', 1]]) document.getElementById(id).addEventListener('click', () => { stopStory(); stopPlay(); setT(state.t + delta); });
  document.getElementById('speedBtn').addEventListener('click', (ev) => {
    state.playbackSpeed = state.playbackSpeed === 1 ? 2 : state.playbackSpeed === 2 ? 4 : 1;
    ev.currentTarget.textContent = `${state.playbackSpeed}×`;
    if (state.playTimer) { stopPlay(); togglePlay(); }
  });
  const people = state.D.meta.expected_people_without_112 || [];
  const peak = people.length ? people.indexOf(Math.max(...people)) : 0;
  const first = state.D.villages.features.reduce((best, f) => { const i = (f.properties.p_series || []).findIndex((p) => p > .5); return i < 0 ? best : Math.min(best, i); }, Infinity);
  const batteries = state.D.masts.features.map((f) => Number(f.properties.battery_h)).filter((n) => Number.isFinite(n) && n >= 0);
  for (const [label, hour] of [['kmOnset', 0], ['kmFirst', first], ['kmPeak', peak], ['kmBattery', batteries.length ? Math.round(Math.min(...batteries)) : Infinity]]) {
    if (!Number.isFinite(hour) || hour > maxHour()) continue;
    const button = document.createElement('button'); button.type = 'button'; button.className = 'km-btn'; button.dataset.label = label; button.dataset.hour = hour; button.textContent = `${tr(label)} · ${clock(hour, 0)}`;
    button.addEventListener('click', () => { stopStory(); stopPlay(); setT(hour); });
    document.getElementById('keyMoments').appendChild(button);
    const option = document.createElement('option'); option.value = hour; option.dataset.label = label; option.label = tr(label); document.getElementById('timelineMarks').appendChild(option);
  }
  const crewWin = responseWindow();
  if (crewWin) {
    const hour = Math.floor(crewWin[0] + 0.25);
    const button = document.createElement('button'); button.type = 'button'; button.className = 'km-btn km-crews'; button.dataset.label = 'kmCrews'; button.dataset.hour = hour; button.textContent = `${tr('kmCrews')} · ${clock(hour, 0)}`;
    button.addEventListener('click', () => { stopStory(); playResponse(); });
    document.getElementById('keyMoments').appendChild(button);
  }
  wireResponse({ setT, setPlan, before: () => { stopPlay(); if (state.view !== 'crews') setView('crews', { fit: false }); }, user: stopStory });
  document.getElementById('planOff').addEventListener('click', () => setPlan(false));
  document.getElementById('planOn').addEventListener('click', () => setPlan(true));
  document.getElementById('planToggle').addEventListener('change', (ev) => {
    state.usePlan = ev.target.checked;
    setT(state.t);
  });
  document.querySelectorAll('#tabs button').forEach((b) => b.addEventListener('click', () => showTab(b.dataset.tab)));
  document.getElementById('tabs').addEventListener('keydown', (ev) => {
    const buttons = [...document.querySelectorAll('#tabs button')]; const index = buttons.indexOf(document.activeElement);
    if (index < 0) return;
    let next = ev.key === 'ArrowRight' ? (index + 1) % buttons.length : ev.key === 'ArrowLeft' ? (index + buttons.length - 1) % buttons.length : ev.key === 'Home' ? 0 : ev.key === 'End' ? buttons.length - 1 : -1;
    if (next >= 0) { ev.preventDefault(); showTab(buttons[next].dataset.tab); buttons[next].focus(); }
  });
  document.querySelectorAll('#bottomnav button').forEach((b) => b.addEventListener('click', () => {
    const k = b.dataset.nav;
    if (k === 'map') { window.scrollTo({ top: 0, behavior: 'smooth' }); document.querySelectorAll('#bottomnav button').forEach((x) => x.setAttribute('aria-current', String(x === b))); return; }
    showTab(k);
    document.querySelector('.lower').scrollIntoView({ behavior: 'smooth', block: 'start' });
  }));
  const introEl = document.getElementById('intro');
  const introWrap = introEl.parentElement;
  const setIntro = (show) => {
    introWrap.hidden = !show;
    document.getElementById('introOpen').hidden = show;
    try { localStorage.setItem('introHidden', show ? '0' : '1'); } catch { /* storage may be blocked */ }
  };
  document.getElementById('introClose').addEventListener('click', () => setIntro(false));
  document.getElementById('introOpen').addEventListener('click', () => setIntro(true));
  let hidden = false;
  try { hidden = localStorage.getItem('introHidden') !== '0'; /* collapsed by default: map above the fold (UI_PLAN §5.1) */ } catch { /* ignore */ }
  setIntro(!hidden);
  window.addEventListener('resize', () => map.invalidateSize());
  slider.addEventListener('input', (ev) => {
    stopStory();
    setT(+ev.target.value);
  });
  document.getElementById('play').addEventListener('click', togglePlay);
  document.getElementById('storyBtn').addEventListener('click', storyStart);
  // the "more" menu closes once something is picked or clicked elsewhere, so it never covers the map
  const more = document.querySelector('.more-menu');
  document.addEventListener('click', (ev) => {
    if (more.open && (!more.contains(ev.target) || ev.target.closest('.more-pop button'))) more.open = false;
  });
  byId('fcNowBtn').addEventListener('click', forecastNowClick);
  document.getElementById('presentBtn').addEventListener('click', () => setPresent(!state.present));
  document.getElementById('tourBtn').addEventListener('click', () => (tourRunning() ? stopTour() : tourStart()));
  document.getElementById('storyClose').addEventListener('click', stopStory);
  document.getElementById('liveNodesBtn').addEventListener('click', toggleLiveNodes);
  document.getElementById('langBtn').addEventListener('click', () => {
    state.lang = state.lang === 'en' ? 'lt' : 'en';
    applyLang();
  });
  for (const [id, k] of [['rankSortSoon', 'soon'], ['rankSortLikely', 'likely']]) {
    document.getElementById(id).addEventListener('click', () => { state.rankSort = k; setT(state.t); });
  }
  document.getElementById('villageSearch').addEventListener('input', (ev) => {
    state.villageQuery = ev.target.value;
    setT(state.t);
  });

  document.getElementById('timelineSvg').addEventListener('click', (ev) => {
    const rect = ev.currentTarget.getBoundingClientRect();
    const frac = Math.max(0, Math.min(1, (ev.clientX - rect.left) / rect.width));
    stopStory();
    setT(Math.round(frac * maxHour()));
  });

  document.addEventListener('keydown', (ev) => {
    if (ev.key === 'Escape' && tourRunning()) { stopTour(); return; }
    if (ev.key === 'Escape') {
      // the first Esc closes a popup or the story; with nothing else open it leaves presentation mode
      const busy = Boolean(document.querySelector('.leaflet-popup') || state.storyTimer);
      map.closePopup(); stopStory(); if (!introWrap.hidden) setIntro(false);
      if (!busy && state.present) setPresent(false);
      return;
    }
    if (['INPUT', 'TEXTAREA', 'SELECT', 'BUTTON', 'A'].includes(ev.target.tagName) || ev.target.isContentEditable) return;
    if (ev.code === 'Space') { ev.preventDefault(); document.getElementById('play').click(); }
    if (ev.code === 'ArrowRight') { stopStory(); setT(state.t + 1); }
    if (ev.code === 'ArrowLeft') { stopStory(); setT(state.t - 1); }
    if (ev.key === 'p' || ev.key === 'P') {
      const chk = document.getElementById('planToggle');
      if (!chk.disabled) setPlan(!chk.checked);
    }
    if (ev.key === 's' || ev.key === 'S') storyStart();
    if (ev.key === 'f' || ev.key === 'F') setPresent(!state.present);
    if (ev.key === 't' || ev.key === 'T') { if (tourRunning()) stopTour(); else tourStart(); }
    if (/^[1-4]$/.test(ev.key)) { stopStory(); setView(VIEWS[Number(ev.key) - 1]); }
    if (ev.key === 'c' || ev.key === 'C') { stopStory(); playResponse(); }
  });
}

/* Presentation mode (UI_PLAN §5.2): map, two headline numbers, chart and the EWSS warning on one projector screen.
   The warning block is moved into the side column while presenting and put back afterwards. */
const alertParts = ['hAlert', 'alert', 'briefLink'];
let alertHome = null;
function setPresent(on) {
  state.present = Boolean(on);
  document.body.classList.toggle('present', state.present);
  const btn = document.getElementById('presentBtn');
  btn.setAttribute('aria-pressed', String(state.present));
  btn.textContent = tr(state.present ? 'presentExit' : 'presentBtn');
  const nodes = alertParts.map((id) => document.getElementById(id));
  if (state.present && !alertHome) {
    alertHome = { parent: nodes[0].parentNode, before: nodes[nodes.length - 1].nextSibling };
    const box = document.createElement('div');
    box.className = 'present-alert';
    box.append(...nodes);
    document.querySelector('.side .chart-card').before(box); // above the chart, so a clicked village's warning is in view
  } else if (!state.present && alertHome) {
    const box = nodes[0].parentNode;
    for (const n of nodes) alertHome.parent.insertBefore(n, alertHome.before);
    box.remove();
    alertHome = null;
  }
  requestAnimationFrame(() => {
    map.invalidateSize();
    if (state.layers.villages && !state.selectedVillageId) { try { map.fitBounds(state.layers.villages.getBounds().pad(0.04)); } catch { /* keep view */ } }
  });
  writeHash();
}

/** The presentation tour shows the past storm case (it needs a storm); from a forecast it switches over first. */
function tourStart() {
  if (state.mode === 'storm' && !state.allLt) startTour();
  else go({ src: 'storm', tour: '1' });
}

/** Story mode narrates a storm: a calm forecast or All Lithuania switches to the storm case first. */
function storyStart() {
  if (!state.allLt && (state.mode === 'storm' || (shownStatus() && shownStatus() !== 'calm'))) startStory();
  else go({ src: 'storm', story: '1' });
}

/** "Filter villages (e.g. A, B)" with the two largest villages of the area shown. */
function searchPlaceholder() {
  const vs = ((state.D.villages || {}).features || []).map((f) => f.properties).filter((p) => p.name)
    .sort((a, b) => (b.population || 0) - (a.population || 0));
  return vs.length >= 2 ? tr('searchPlaceholderAny').replace('{a}', vs[0].name).replace('{b}', vs[1].name) : tr('searchPlaceholderEmpty');
}

/* ---------- All Lithuania: no municipality loaded, an empty district so every panel still renders ---------- */
const EMPTY_FC = () => ({ type: 'FeatureCollection', features: [] });
function allLtData(D) {
  const n = D.national || {};
  let bbox = [20.9, 53.85, 26.9, 56.45];
  try { const b = L.geoJSON(D.municipalities).getBounds(); bbox = [b.getWest(), b.getSouth(), b.getEast(), b.getNorth()]; } catch { /* Lithuania box */ }
  const hours = n.hours || Array.from({ length: 37 }, (_, i) => i);
  const live = n.scope === 'forecast';
  const c = n.status_counts || {};
  D.meta = {
    all_lt: true, area: tr('allLt'), storm: n.storm || '', bbox, hours, simulations: 0, villages: 0, masts: 0, crews: [], provenance: {},
    // a forecast has no common T+0 across municipalities: no national series (the national box shows the counts)
    expected_people_without_112: live ? hours.map(() => 0) : n.expected_people_without_112 || hours.map(() => 0),
    ...(live ? {} : { expected_people_without_112_plan: n.expected_people_without_112_plan, peak_people_without_112: n.peak_people_without_112,
      people_kept_connected: n.people_kept_connected, people_hours_avoided_0_36: n.people_hours_avoided_0_36
        ?? (n.municipalities || []).reduce((a, r) => a + (r.people_hours_avoided_0_36 || 0), 0) }),
    storm_start_utc: live ? String(n.issued_utc || '').replace(/Z$/, '') : n.storm_start_utc,
    ...(live ? { scenario: { kind: 'forecast', status: c.warning ? 'warning' : c.watch ? 'watch' : 'calm', issued_utc: n.issued_utc } } : {}),
  };
  D.villages = EMPTY_FC();
  D.masts = EMPTY_FC();
}

/* ---------- Forecast now (browser weather; plus the model on serve.py) and the everyday weather ---------- */
function wxMsg(text, cls = '') {
  const el = byId('fcNowMsg');
  el.textContent = text;
  el.className = `fc-now-msg ${cls}`;
  el.hidden = !text;
}

function applyWx(wx) {
  state.wx = wx;
  const n = state.D.national;
  if (n && n.scope === 'forecast') { // only a forecast map takes today's status; the storm case stays the storm
    const by = Object.fromEntries(wx.municipalities.map((r) => [r.slug, r]));
    for (const r of n.municipalities || []) r.wx = by[r.slug] || null;
    paintNational(state.t);
    renderPicker();
    renderStatusPill();
  }
  renderWeather();
}

let pendingWeather;
function loadWx() {
  if (!pendingWeather) pendingWeather = fetchWeather().finally(() => { pendingWeather = null; });
  return pendingWeather;
}

async function fetchWeather() {
  const fc = state.D.municipalities || await getJson('data/municipalities.geojson');
  if (!fc || !fc.features) throw new Error('municipalities.geojson missing');
  const wx = await forecastNow(fc, { onProgress: (phase) => {
    if (wxBusy) wxMsg(tr(phase === 'ensemble' ? 'fcNowEnsemble' : 'fcNowFetching'));
  } });
  storeWx(wx);
  applyWx(wx);
  return wx;
}

let wxBusy = false;
async function forecastNowClick() {
  if (wxBusy) return;
  wxBusy = true;
  const btn = byId('fcNowBtn');
  btn.disabled = true;
  try {
    wxMsg(tr('fcNowFetching'));
    const wx = await loadWx();
    const c = wx.status_counts;
    wxMsg(tr('fcNowDone').replace('{t}', clockNow()).replace('{w}', c.warning).replace('{a}', c.watch).replace('{c}', c.calm));
    if (state.server) {
      wxMsg(tr('fcNowModel'));
      await refreshOnServer((line) => wxMsg(`${tr('fcNowModel')} ${line}`));
    }
  } catch (e) {
    wxMsg(tr('fcNowFail').replace('{e}', String((e && e.message) || e)), 'bad');
  } finally {
    wxBusy = false;
    btn.disabled = false;
  }
}

const clockNow = () => new Intl.DateTimeFormat(state.lang === 'lt' ? 'lt-LT' : 'en-GB', { hour: '2-digit', minute: '2-digit', timeZone: 'Europe/Vilnius' }).format(new Date());

/** Everyday data: the run's own 7-day weather when it is fresh, else a browser fetch (about 2 s with the ensemble). */
async function autoWx() {
  const cached = cachedWx(true);
  if (cached) { applyWx(cached); return; }
  const n = state.D.national;
  const age = state.run ? (Date.now() - Date.parse(state.run.generated_utc || state.run.issued_utc)) / 3600000 : Infinity;
  const fresh = state.mode === 'live' && n && (n.municipalities || []).some((r) => r.daily) && age < 12;
  if (fresh || state.mode === 'plan') return;
  state.wxLoading = true;
  renderWeather();
  try { await loadWx(); } catch { /* offline: the weather card says there is no data yet */ }
  state.wxLoading = false;
  renderWeather();
}

async function init() {
  const { D } = state;
  // data source: the latest live forecast by default, or the past storm case, a saved plan, a municipality
  await resolveSource();
  const [, todayMeta] = await Promise.all([detectServer(), getData('scenarios/today/meta.json', true)]);
  state.todayMeta = todayMeta;
  if (state.mode === 'live') {
    [D.national, D.municipalities, D.fireStations] = await Promise.all([
      state.natPre || getData(state.natBase + 'national.json', 'abs'), getData(state.natBase + 'municipalities.geojson', 'abs'),
      getData('fire_stations.geojson', true)]);
  } else if (state.mode === 'storm') {
    // national layers only when the root meta.json says a national run exists (no 404s in district mode)
    const rootMeta = await getData('meta.json', true);
    if (rootMeta && rootMeta.national) {
      [D.national, D.municipalities, D.fireStations] = await Promise.all(
        ['national.json', 'municipalities.geojson', 'fire_stations.geojson'].map((f) => getData(f, true)));
    }
  }
  if (state.allLt && !D.national) { // no national files (district-only setup): open the detailed district instead
    state.allLt = false; state.muni = null; state.base = 'data/';
  }
  document.body.classList.toggle('all-lt', Boolean(state.allLt));
  document.body.classList.toggle('mode-live', state.mode === 'live');
  if (state.allLt) allLtData(D);
  else [D.meta, D.villages, D.masts, D.lines, D.routes, D.depots, D.blocked, D.s1, D.alerts, D.osnmaTrack, D.nodes, D.detours] = await Promise.all([
    'meta.json',
    'villages.geojson',
    'masts.geojson',
    'lines.geojson',
    'routes.geojson',
    'depots.geojson',
    'blocked_roads.geojson',
    's1_change.geojson',
    'alerts.json',
    'osnma_track.geojson',
    'nodes.json',
    'detours.geojson',
  ].map((f) => getData(f)));

  if (!D.meta || !D.villages || !D.masts) {
    status.fatal = true;
    // a required file that loaded as empty (not missing) still needs a line in the list
    for (const [f, key] of Object.entries(REQUIRED)) {
      if (!D[key] && !status.issues.some((i) => i.file === f)) status.issues.push({ file: f, reason: 'Invalid' });
    }
    document.getElementById('scenario').textContent = '–';
    return;
  }

  for (const fc of [D.villages, D.masts]) {
    for (const f of fc.features) {
      for (const k of ['p_series', 'p_down_series', 'p_series_plan', 'p_down_series_plan']) {
        if (typeof f.properties[k] === 'string') f.properties[k] = JSON.parse(f.properties[k]);
      }
    }
  }

  const m = D.meta;
  document.getElementById('scenario').textContent =
    `${areaName(m.area)} · ${stormName(m.storm)}`;
  document.getElementById('scenario').title = `${m.simulations} Monte Carlo runs · ${m.villages} villages, ${m.masts} masts`;
  renderNationalBox(); // replaces the chip text and title when national data exists
  renderSourcePicker();
  renderStatusPill();
  renderForecastBanner();
  renderHitFirst();

  buildLayers(m);
  if (D.nodes) renderNodesLayer(D.nodes);
  addLegend();
  addDistrictMask();
  wireViews({ setPlan, setT });
  wireTour({ setPresent, setT, setPlan, setView, showTab, showAlert, zoomTo, playResponse, stopResponse,
    focusRoadblocks, stopStory, fitDistrict: () => { try { map.fitBounds(state.layers.villages.getBounds().pad(0.04)); } catch { /* keep view */ } } });
  renderProvenance(m);
  renderDispatch();
  renderCrewStat();
  renderPlanBox(m);
  renderOrders();
  wireOrders();
  renderOps();
  renderPlanCompare();
  wireControls();
  wirePopupActions();
  wireExports();

  // restore a shared view from the URL hash (#63)
  const view = readHash();
  if (view.lang) state.lang = view.lang;
  const chk = document.getElementById('planToggle');
  if (view.plan !== undefined && !chk.disabled) {
    chk.checked = view.plan;
    state.usePlan = view.plan;
  }
  if (view.tab) showTab(view.tab);
  const village = view.village && D.villages.features.some((f) => f.properties.village_id === view.village) ? view.village : null;
  if (village) state.selectedVillageId = village;

  applyLang();
  setT(view.h ?? 0);
  setView(state.allLt ? 'lt' : view.mapView || 'forecast');
  if (village) zoomTo(village);
  if (view.present) setPresent(true);
  if (view.tour && state.mode === 'storm' && !state.allLt) setTimeout(startTour, 600);
  if (/(?:^|[#&])story=1(?:&|$)/.test(location.hash) && state.mode === 'storm' && !state.allLt) setTimeout(startStory, 600);
  autoWx();
  state.hashReady = true;
  writeHash();
  requestAnimationFrame(() => map.invalidateSize());
}

init().catch((err) => {
  console.error(err);
  status.fatal = true;
  if (!status.issues.length) status.issues.push({ file: 'data/*', reason: 'Invalid' });
}).finally(finishLoading);
