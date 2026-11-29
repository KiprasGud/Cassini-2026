/* Play/pause of the storm timeline and the captioned story mode. */
import { fmtN, areaName } from './labels.js';
import { state, maxHour } from './state.js';
import { tr } from './i18n.js';
import { setT, hideEmptyHint } from './panels.js';
import { playResponse, stopResponse, responseWindow } from './response.js';
import { setView } from './views.js';
import { renderLegend } from './map.js';

export function stopPlay() {
  if (state.playTimer) {
    clearInterval(state.playTimer);
    state.playTimer = null;
    document.getElementById('play').textContent = tr('playBtn');
  }
}

// the legend would sit under the story caption: fold it while the story runs, then put it back
let legendBefore = null;
function foldLegend(fold) {
  if (fold) { legendBefore ??= state.legendCollapsed; state.legendCollapsed = true; }
  else if (legendBefore !== null) { state.legendCollapsed = legendBefore; legendBefore = null; }
  else return;
  renderLegend();
}

export function stopStory() {
  if (state.storyTimer) {
    clearTimeout(state.storyTimer);
    state.storyTimer = null;
  }
  stopResponse();
  document.getElementById('storyBanner').classList.remove('show');
  foldLegend(false);
  document.getElementById('storyBtn').textContent = tr('storyBtn');
  document.getElementById('storyBtn').classList.remove('active');
}

export function startStory() {
  const { D } = state;
  if (!D.meta) return;
  stopPlay();
  if (state.storyTimer) {
    stopStory();
    return;
  }
  const noPlan = D.meta.expected_people_without_112 || [];
  let peakH = 0;
  for (let i = 1; i < noPlan.length; i += 1) {
    if (noPlan[i] > noPlan[peakH]) peakH = i;
  }
  const peakNo = D.meta.peak_people_without_112 ? D.meta.peak_people_without_112.no_plan : (noPlan[peakH] || 0);
  const peakPlan = D.meta.peak_people_without_112 ? D.meta.peak_people_without_112.plan : 0;
  const kept = D.meta.people_kept_connected ?? 0;
  const crews = new Set((D.routes ? D.routes.features : []).map((f) => f.properties.crew)).size;

  const steps = state.lang === 'lt'
    ? [
      { h: 0, plan: false, delay: 2200, label: '1/5 · Audros pradžia (T+0 val.)', text: `${areaName(D.meta.area)}: prieš audrą stebima gyvenviečių – ${D.meta.villages}, ryšio bokštų – ${D.meta.masts}.` },
      { h: Math.min(6, peakH), plan: false, delay: 2600, label: `2/5 · Senka pirmosios baterijos (T+${Math.min(6, peakH)} val.)`, text: `Miškingose vietose nutrūksta elektros linijos; be ryšio lieka apie ${fmtN(noPlan[Math.min(6, peakH)] || 0)} gyv.` },
      { h: peakH, plan: false, delay: 3000, label: `3/5 · Pikas be plano (T+${peakH} val.)`, text: `Daugiausia be plano: apie ${fmtN(peakNo)} gyv. be mobiliojo ryšio.` },
      { replay: true, plan: true, label: '4/5 · Ekipažai išvyksta su generatoriais', text: `Iš gaisrinių išvyksta ${crews} ekipažų. Stebėkite, kaip jie keliais pasiekia bokštus, kol dar veikia baterijos.` },
      { h: peakH, plan: true, delay: 4500, label: '5/5 · Taikomas generatorių planas', text: `Su generatorių planu pikas sumažėja: ${fmtN(peakNo)} → ${fmtN(peakPlan)} gyv. (ryšį išlaiko ${fmtN(kept)} gyv.).` },
    ]
    : [
      { h: 0, plan: false, delay: 2200, label: '1/5 · Storm onset (T+0 h)', text: `${areaName(D.meta.area)}: monitoring ${D.meta.villages} settlements and ${D.meta.masts} mobile masts before landfall.` },
      { h: Math.min(6, peakH), plan: false, delay: 2600, label: `2/5 · First batteries drain (T+${Math.min(6, peakH)} h)`, text: `Forested distribution feeders fail; expected people without mobile signal reaches ${fmtN(noPlan[Math.min(6, peakH)] || 0)}.` },
      { h: peakH, plan: false, delay: 3000, label: `3/5 · Unmitigated peak (T+${peakH} h)`, text: `Without dispatch, peak outage hits ${fmtN(peakNo)} people without mobile signal.` },
      { replay: true, plan: true, label: '4/5 · Crews drive out with generators', text: `${crews} fire-station crews set off. Watch them reach the masts by road before the batteries run out.` },
      { h: peakH, plan: true, delay: 4500, label: '5/5 · Generator dispatch plan ON', text: `With the generator plan: peak drops ${fmtN(peakNo)} → ${fmtN(peakPlan)} (${fmtN(kept)} kept connected).` },
    ];

  const banner = document.getElementById('storyBanner');
  document.getElementById('storyBtn').textContent = tr('storyStop');
  document.getElementById('storyBtn').classList.add('active');
  banner.classList.add('show');
  hideEmptyHint();
  foldLegend(true);

  let idx = 0;
  const runStep = () => {
    if (idx >= steps.length) {
      state.storyTimer = null;
      document.getElementById('storyBtn').textContent = tr('storyBtn');
      document.getElementById('storyBtn').classList.remove('active');
      return;
    }
    const st = steps[idx];
    if (st.replay) {
      idx += 1;
      if (!responseWindow()) { runStep(); return; }
      document.getElementById('storyStep').textContent = st.label;
      document.getElementById('storyText').textContent = st.text;
      state.storyTimer = -1; // story is running while the crew replay plays
      playResponse((finished) => { if (finished && state.storyTimer === -1) state.storyTimer = setTimeout(runStep, 1800); });
      return;
    }
    state.usePlan = st.plan;
    document.getElementById('planToggle').checked = state.usePlan;
    setView(st.plan ? 'crews' : 'forecast', { fit: false }); // story steps follow the map views (UI_PLAN §4.1)
    setT(st.h);
    document.getElementById('storyStep').textContent = st.label;
    document.getElementById('storyText').textContent = st.text;
    idx += 1;
    state.storyTimer = setTimeout(runStep, st.delay);
  };
  if (matchMedia('(prefers-reduced-motion: reduce)').matches) idx = steps.length - 1;
  runStep();
}

export function togglePlay() {
  stopStory();
  if (state.playTimer) {
    stopPlay();
    return;
  }
  document.getElementById('play').textContent = tr('pauseBtn');
  hideEmptyHint();
  state.playTimer = setInterval(() => {
    setT((state.t + 1) % (maxHour() + 1));
  }, 450 / state.playbackSpeed);
}
