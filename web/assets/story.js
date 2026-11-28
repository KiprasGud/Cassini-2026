/* Play/pause of the storm timeline and the captioned story mode. */
import { state, maxHour } from './state.js';
import { tr } from './i18n.js';
import { setT, hideEmptyHint } from './panels.js';

export function stopPlay() {
  if (state.playTimer) {
    clearInterval(state.playTimer);
    state.playTimer = null;
    document.getElementById('play').textContent = tr('playBtn');
  }
}

export function stopStory() {
  if (state.storyTimer) {
    clearTimeout(state.storyTimer);
    state.storyTimer = null;
  }
  document.getElementById('storyBanner').classList.remove('show');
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

  const steps = state.lang === 'lt'
    ? [
      { h: 0, plan: false, delay: 2200, label: '1/4 · Audros pradžia (T+0 val.)', text: `${D.meta.area}: prieš audrą stebima gyvenviečių – ${D.meta.villages}, ryšio bokštų – ${D.meta.masts}.` },
      { h: Math.min(6, peakH), plan: false, delay: 2600, label: `2/4 · Senka pirmosios baterijos (T+${Math.min(6, peakH)} val.)`, text: `Miškingose vietose nutrūksta elektros linijos; be 112 lieka apie ${(noPlan[Math.min(6, peakH)] || 0).toLocaleString()} gyv.` },
      { h: peakH, plan: false, delay: 3000, label: `3/4 · Pikas be plano (T+${peakH} val.)`, text: `Daugiausia be plano: apie ${peakNo.toLocaleString()} gyv. be 112 ryšio.` },
      { h: peakH, plan: true, delay: 4500, label: '4/4 · Taikomas generatorių planas', text: `Su generatorių planu pikas sumažėja: ${peakNo.toLocaleString()} → ${peakPlan.toLocaleString()} gyv. (ryšį išlaiko ${kept.toLocaleString()} gyv.).` },
    ]
    : [
      { h: 0, plan: false, delay: 2200, label: '1/4 · Storm onset (T+0 h)', text: `${D.meta.area}: monitoring ${D.meta.villages} settlements and ${D.meta.masts} mobile masts before landfall.` },
      { h: Math.min(6, peakH), plan: false, delay: 2600, label: `2/4 · First batteries drain (T+${Math.min(6, peakH)} h)`, text: `Forested distribution feeders fail; expected people without 112 reaches ${(noPlan[Math.min(6, peakH)] || 0).toLocaleString()}.` },
      { h: peakH, plan: false, delay: 3000, label: `3/4 · Unmitigated peak (T+${peakH} h)`, text: `Without dispatch, peak outage hits ${peakNo.toLocaleString()} people unable to reach 112.` },
      { h: peakH, plan: true, delay: 4500, label: '4/4 · Generator dispatch plan ON', text: `With the generator plan: peak drops ${peakNo.toLocaleString()} → ${peakPlan.toLocaleString()} (${kept.toLocaleString()} kept connected).` },
    ];

  const banner = document.getElementById('storyBanner');
  document.getElementById('storyBtn').textContent = tr('storyStop');
  document.getElementById('storyBtn').classList.add('active');
  banner.classList.add('show');

  let idx = 0;
  const runStep = () => {
    if (idx >= steps.length) {
      state.storyTimer = null;
      document.getElementById('storyBtn').textContent = tr('storyBtn');
      document.getElementById('storyBtn').classList.remove('active');
      return;
    }
    const st = steps[idx];
    state.usePlan = st.plan;
    document.getElementById('planToggle').checked = state.usePlan;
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
