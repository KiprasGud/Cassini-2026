/* 112 Blackout Forecaster - Web Command Center (WP09). Entry module: loads web/data, wires the UI. */
import { state, maxHour } from './state.js';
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
import { DETAIL_SLUG, renderNationalBox } from './national.js';

function applyLang() {
  const { D } = state;
  document.documentElement.lang = state.lang;
  setText('titleText', 'title');
  ['tagline', 'introEyebrow', 'introTitle', 'introLead', 'step1h', 'step1d', 'step2h', 'step3h', 'step2d', 'step3d',
    'mapTitle', 'mapSub', 'chartTitle', 'rankSub', 'dispSub', 'provSub', 'ewssQ', 'ewssA', 'osnmaQ', 'osnmaA',
    'hRank', 'hDisp', 'hAlert', 'hProv', 'emptyHint', 'tabVillages', 'tabCrews', 'tabData'].forEach((k) => setText(k));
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
  document.getElementById('villageSearch').placeholder = tr('searchPlaceholder');
  document.getElementById('langBtn').textContent = state.lang === 'en' ? 'LT' : 'EN';
  document.querySelector('.skip-link').textContent = tr('skipMap');
  for (const [id, key] of [['themeBtn','themeLabel'], ['map','mapLabel'], ['slider','sliderLabel'], ['stepBack','stepBackLabel'], ['stepFwd','stepFwdLabel'], ['speedBtn','speedLabel']]) document.getElementById(id).setAttribute('aria-label', tr(key));
  document.querySelector('#timelineTable caption').textContent = tr('chartCaption');
  const headers = document.querySelectorAll('#timelineTable th');
  [tr('chartHour'), tr('chartNoPlan'), tr('chartPlan')].forEach((label, i) => { headers[i].textContent = label; });
  document.querySelectorAll('#keyMoments button').forEach((button) => { button.textContent = `${tr(button.dataset.label)} · T+${button.dataset.hour}`; });
  document.querySelectorAll('#timelineMarks option').forEach((option) => { option.label = tr(option.dataset.label); });
  document.querySelector('#bottomnav [data-nav="map"]').textContent = tr('navMap');
  [['villages', 'tabVillages'], ['crews', 'tabCrews'], ['data', 'tabData']].forEach(([k, kk]) => {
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
  try { const theme = localStorage.getItem('theme'); if (theme === 'light' || theme === 'dark') document.documentElement.dataset.theme = theme; } catch { /* storage unavailable */ }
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
    const button = document.createElement('button'); button.type = 'button'; button.className = 'km-btn'; button.dataset.label = label; button.dataset.hour = hour; button.textContent = `${tr(label)} · T+${hour}`;
    button.addEventListener('click', () => { stopStory(); stopPlay(); setT(hour); });
    document.getElementById('keyMoments').appendChild(button);
    const option = document.createElement('option'); option.value = hour; option.dataset.label = label; option.label = tr(label); document.getElementById('timelineMarks').appendChild(option);
  }
  const crewWin = responseWindow();
  if (crewWin) {
    const hour = Math.floor(crewWin[0] + 0.25);
    const button = document.createElement('button'); button.type = 'button'; button.className = 'km-btn km-crews'; button.dataset.label = 'kmCrews'; button.dataset.hour = hour; button.textContent = `${tr('kmCrews')} · T+${hour}`;
    button.addEventListener('click', () => { stopStory(); playResponse(); });
    document.getElementById('keyMoments').appendChild(button);
  }
  wireResponse({ setT, setPlan, before: stopPlay, user: stopStory });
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
  try { hidden = localStorage.getItem('introHidden') === '1'; } catch { /* ignore */ }
  setIntro(!hidden);
  window.addEventListener('resize', () => map.invalidateSize());
  slider.addEventListener('input', (ev) => {
    stopStory();
    setT(+ev.target.value);
  });
  document.getElementById('play').addEventListener('click', togglePlay);
  document.getElementById('storyBtn').addEventListener('click', startStory);
  document.getElementById('storyClose').addEventListener('click', stopStory);
  document.getElementById('liveNodesBtn').addEventListener('click', toggleLiveNodes);
  document.getElementById('langBtn').addEventListener('click', () => {
    state.lang = state.lang === 'en' ? 'lt' : 'en';
    applyLang();
  });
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
    if (ev.key === 'Escape') { map.closePopup(); stopStory(); if (!introWrap.hidden) setIntro(false); return; }
    if (['INPUT', 'TEXTAREA', 'SELECT', 'BUTTON', 'A'].includes(ev.target.tagName) || ev.target.isContentEditable) return;
    if (ev.code === 'Space') { ev.preventDefault(); document.getElementById('play').click(); }
    if (ev.code === 'ArrowRight') { stopStory(); setT(state.t + 1); }
    if (ev.code === 'ArrowLeft') { stopStory(); setT(state.t - 1); }
    if (ev.key === 'p' || ev.key === 'P') {
      const chk = document.getElementById('planToggle');
      if (!chk.disabled) setPlan(!chk.checked);
    }
    if (ev.key === 's' || ev.key === 'S') startStory();
    if (ev.key === 'c' || ev.key === 'C') { stopStory(); playResponse(); }
  });
}

async function init() {
  const { D } = state;
  // a municipality chosen on the national map (#m=<slug>) loads its own data folder (C09 v2)
  const view0 = readHash();
  if (view0.m && view0.m !== DETAIL_SLUG) {
    state.muni = view0.m;
    state.base = `data/m/${view0.m}/`;
  }
  // national layers only when the root meta.json says a national run exists (no 404s in district mode)
  const rootMeta = await getData('meta.json', true);
  if (rootMeta && rootMeta.national) {
    [D.national, D.municipalities, D.fireStations] = await Promise.all(
      ['national.json', 'municipalities.geojson', 'fire_stations.geojson'].map((f) => getData(f, true)));
  }
  [D.meta, D.villages, D.masts, D.lines, D.routes, D.depots, D.blocked, D.s1, D.alerts, D.osnmaTrack, D.nodes] = await Promise.all([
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
    `${m.area} · ${m.storm}`;
  document.getElementById('scenario').title = `${m.simulations} Monte Carlo runs · ${m.villages} villages, ${m.masts} masts`;
  renderNationalBox();

  buildLayers(m);
  if (D.nodes) renderNodesLayer(D.nodes);
  addLegend();
  renderProvenance(m);
  renderDispatch();
  renderCrewStat();
  renderPlanBox(m);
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
  if (village) zoomTo(village);
  state.hashReady = true;
  writeHash();
  requestAnimationFrame(() => map.invalidateSize());
}

init().catch((err) => {
  console.error(err);
  status.fatal = true;
  if (!status.issues.length) status.issues.push({ file: 'data/*', reason: 'Invalid' });
}).finally(finishLoading);
