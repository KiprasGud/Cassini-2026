/* Side panels driven by the timeline hour: headline stats, village ranking, EWSS alert, plan box, provenance, tabs. */
import { state, normText, ramp, pick } from './state.js';
import { tr, ltPlural } from './i18n.js';
import { map, paintMap } from './map.js';
import { renderTimelineChart } from './chart.js';
import { writeHash } from './urlstate.js';
import { compareVillages } from './export.js';
import { refreshOpenPopups } from './popup.js';
import { h } from './dom.js';
import { intervalSummary } from './intervals.js';
import { clock, hoursFromNow } from './clock.js';

let announcementTimer = null;
let latestAnnouncement = '';
function localTime(t) {
  const raw = state.D.meta.storm_start_utc;
  const date = raw && new Date(/(?:Z|[+-]\d\d:\d\d)$/i.test(raw) ? raw : raw + 'Z');
  if (!date || Number.isNaN(date.getTime())) return `T+${t} h`;
  return new Intl.DateTimeFormat(state.lang === 'lt' ? 'lt-LT' : 'en-GB', { day:'2-digit', month:'short', hour:'2-digit', minute:'2-digit', timeZone:'Europe/Vilnius', timeZoneName:'short' }).format(new Date(date.getTime() + t * 3600000));
}

/** Move the timeline to hour `nt` and redraw everything that depends on it. */
export function setT(nt) {
  const { D } = state;
  const maxH = (D.meta && D.meta.hours) ? D.meta.hours.length - 1 : 36;
  state.t = Math.max(0, Math.min(maxH, nt));
  const { t } = state;
  document.getElementById('slider').value = t;
  document.getElementById('slider').setAttribute('aria-valuetext', `${state.lang === 'lt' ? 'valanda' : 'hour'} ${t}, ${localTime(t)}`);
  document.getElementById('tlabel').textContent = `T+${t} h · ${localTime(t)}`;
  if (t > 0) hideEmptyHint();

  paintMap(t);

  const peopleVal = pick(D.meta, 'expected_people_without_112')[t] ?? 0;
  document.getElementById('sPeople').textContent = peopleVal.toLocaleString();
  document.getElementById('sPeopleCard').classList.toggle('critical', peopleVal >= 500);
  const vs = D.villages.features.map((f) => f.properties);
  const count = vs.filter((p) => (pick(p, 'p_series')[t] || 0) > 0.5).length;
  document.getElementById('sVill').textContent = count;
  latestAnnouncement = state.lang === 'lt' ? `Valanda ${t}, ${localTime(t)}: ${count} gyvenvietės be ryšio, ${peopleVal} gyventojų be ryšio${state.usePlan ? ', su planu' : ''}.` : `Hour ${t}, ${localTime(t)}: ${count} villages likely cut off, ${peopleVal} people without mobile signal${state.usePlan ? ', with plan' : ''}.`;
  if (state.playTimer) {
    if (!announcementTimer) announcementTimer = setTimeout(() => { document.getElementById('srLive').textContent = latestAnnouncement; announcementTimer = null; }, 1000);
  } else { if (announcementTimer) clearTimeout(announcementTimer); announcementTimer = null; document.getElementById('srLive').textContent = latestAnnouncement; }
  document.getElementById('sMasts').textContent =
    `${Math.round(D.masts.features.reduce((a, f) => a + (pick(f.properties, 'p_down_series')[t] || 0), 0))} / ${D.masts.features.length}`;

  renderRank(vs);
  syncPlanUI();
  renderTimelineChart();
  refreshOpenPopups();
  writeHash();
}

function renderRank(vs) {
  const q = normText(state.villageQuery.trim());
  const pool = q ? vs.filter((p) => normText(p.name).includes(q)) : vs.filter((p) => p.p_silent_24h > 0.05);
  // "Soonest first": likely villages (p >= 0.3) by expected start of silence, then the rest by priority
  const soon = (a, b) => {
    const la = a.p_silent_24h >= 0.3 && a.median_silent_start_h != null, lb = b.p_silent_24h >= 0.3 && b.median_silent_start_h != null;
    if (la !== lb) return la ? -1 : 1;
    return (la ? a.median_silent_start_h - b.median_silent_start_h : 0) || compareVillages(a, b);
  };
  const likely = (a, b) => (b.p_silent_24h - a.p_silent_24h) || (b.population - a.population);
  const rank = pool.sort(state.rankSort === 'likely' ? likely : soon).slice(0, 12);
  for (const [id, k] of [['rankSortSoon', 'soon'], ['rankSortLikely', 'likely']]) {
    const b = document.getElementById(id);
    if (b) b.setAttribute('aria-pressed', String((state.rankSort || 'soon') === k));
  }
  const rankEl = document.getElementById('rank');
  if (!rank.length) {
    const empty = document.createElement('div');
    empty.className = 'rank-empty';
    empty.textContent = tr(q ? 'rankNoMatch' : 'rankEmpty');
    rankEl.replaceChildren(empty);
    return;
  }
  rankEl.replaceChildren(...rank.map((p) => {
    const bar = h('span', { className:'risk-bar', 'aria-hidden':'true' }); bar.style.background = ramp(p.p_silent_24h);
    const name = h('b', {}, String(p.name || ''));
    if (p.vulnerability > 1) name.append(h('span', { className:'care' }, tr('careTag')));
    const nearby = state.lang === 'lt' ? `${ltPlural(p.n_masts_covering, 'bokštas', 'bokštai', 'bokštų')} netoliese` : tr('mastsNear');
    const when = p.median_silent_start_h == null ? '–' : clock(Math.round(p.median_silent_start_h * 2) / 2, 0);
    const lead = p.median_silent_start_h == null ? null : hoursFromNow(p.median_silent_start_h);
    return h('button', { type:'button', className:'v-row', onclick:() => zoomTo(p.village_id) }, bar,
      h('span', { className:'v-main' }, name, h('span', { className:'sub' }, `${p.population.toLocaleString()} ${tr('people')} · ${p.n_masts_covering} ${nearby}`)),
      h('span', { className:'v-when' }, h('b', {}, when), h('span', { className:'sub' }, `${(p.p_silent_24h * 100).toFixed(0)}% · `
        + (lead !== null && lead > 0 ? tr('inHoursShort').replace('{n}', Math.round(lead)) : tr('cutOffAt')))));
  }));
}

export function syncPlanUI() {
  const on = document.getElementById('planToggle').checked;
  document.getElementById('planOn').setAttribute('aria-pressed', String(on));
  document.getElementById('planOff').setAttribute('aria-pressed', String(!on));
}

export function hideEmptyHint() {
  const h = document.getElementById('emptyHint');
  if (h) h.style.display = 'none';
}

export function setPlan(on) {
  const chk = document.getElementById('planToggle');
  if (chk.disabled) return;
  chk.checked = on;
  state.usePlan = on;
  hideEmptyHint();
  setT(state.t);
}

export function showTab(name) {
  state.tab = name;
  document.querySelectorAll('.lower .panel').forEach((p) => p.classList.toggle('on', p.dataset.panel === name));
  document.querySelectorAll('#tabs button').forEach((b) => { const active = b.dataset.tab === name; b.setAttribute('aria-selected', String(active)); b.tabIndex = active ? 0 : -1; });
  document.querySelectorAll('#bottomnav button').forEach((b) => b.setAttribute('aria-current', String(b.dataset.nav === name)));
  writeHash();
}

/** Shows the one-page briefing link for the selected village (report.html in briefing mode). */
export function syncBriefLink() {
  const el = document.getElementById('briefLink');
  if (!el) return;
  const id = state.selectedVillageId;
  el.hidden = !id;
  const base = state.base && state.base !== 'data/' ? `&base=${encodeURIComponent(state.base)}` : '';
  if (id) el.href = `report.html#v=${encodeURIComponent(id)}&lang=${state.lang}${base}`;
  const rep = document.getElementById('reportBtn');
  if (rep) rep.href = `report.html#lang=${state.lang}${base}`;
}

export function zoomTo(id) {
  state.layers.villages.eachLayer((l) => {
    if (l.feature.properties.village_id === id) {
      map.setView(l.getLatLng(), 12);
      l.openPopup();
    }
  });
  showAlert(id, true);
}

export function showAlert(id, focus = false) {
  state.selectedVillageId = id;
  syncBriefLink();
  const a = (state.D.alerts || []).find((x) => x.area && x.area.village_id === id);
  const el = document.getElementById('alert');
  writeHash();
  if (!a) {
    el.textContent = tr('noAlert');
    if (focus) el.focus();
    return;
  }
  const levelLabel = String(a.alert_code || a.severity || '').toUpperCase();
  const content = [h('div', { className:'ewss-phone-head' }, h('span', {}, h('span', { className:'badge SIMULATED' }, 'SIMULATED'), ` EWSS · ${levelLabel}`), h('span', { className:'sub' }, `${String(a.onset_utc || '').slice(0, 16).replace('T', ' ')} UTC`)), h('p', { lang:'lt' }, a.instruction_lt || ''), h('p', { lang:'en', className:'sub' }, a.instruction_en || '')];
  if (a.instruction_pl) content.push(h('p', { lang:'pl', className:'sub' }, a.instruction_pl));
  if (a.instruction_ru) content.push(h('p', { lang:'ru', className:'sub' }, a.instruction_ru));
  if (a.translation_review) content.push(h('p', { className:'sub' }, a.translation_review));
  if (a.camf_hex) content.push(h('div', { className:'camf-box' }, 'CAMF hex: ', String(a.camf_hex)));
  content.push(h('p', { className:'sub' }, `${state.lang === 'lt' ? 'Siuntėjas' : 'Sender'}: ${a.sender || ''}`));
  el.replaceChildren(...content);
  if (focus) el.focus();
  // presentation mode: the warning sits in the side column; bring it into view for the audience
  if (state.present) {
    // scroll only the side column (scrollIntoView would also move the page and hide the header)
    const side = document.querySelector('.side');
    side.scrollBy({ top: document.getElementById('hAlert').getBoundingClientRect().top - side.getBoundingClientRect().top, behavior: 'smooth' });
  }
}

export function renderProvenance(m) {
  // a one-line count first, then one collapsed row per layer: name + badge, source and detail on click (UI_PLAN §7.5)
  const STATUSES = ['REAL','PARTIAL','INFERRED','SIMULATED'];
  const entries = Object.entries(m.provenance || {}).map(([k, v]) => [k, v, STATUSES.includes(v.status) ? v.status : 'SIMULATED']);
  const counts = STATUSES.map((st) => [st, entries.filter((e) => e[2] === st).length]).filter(([, n]) => n);
  const summary = h('p', { className:'prov-summary' }, `${entries.length} ${tr('provLayers')}: `,
    ...counts.flatMap(([st, n], i) => [i ? ' · ' : '', h('span', { className:`badge ${st}` }, `${n} ${st}`)]));
  document.getElementById('prov').replaceChildren(summary, ...entries.map(([k, v, status]) =>
    h('details', { className:'prov-row' },
      h('summary', {}, h('span', {}, k.replace(/_/g, ' ')), h('span', { className:`badge ${status}` }, status)),
      h('p', { className:'sub' }, `${v.source || ''}${v.detail ? ' – ' + v.detail : ''}`))));
}

/** Plan-effect box; disables the plan toggle when meta.json has no plan series. */
export function renderPlanBox(m) {
  if (m.expected_people_without_112_plan && m.peak_people_without_112) {
    const lt = state.lang === 'lt';
    const pb = document.getElementById('planBox');
    pb.style.display = 'block';
    pb.replaceChildren(h('div', { className:'l' }, lt ? 'Plano poveikis (modelis, 0–36 val.) ' : 'What the plan changes (model, 0–36 h) ', h('span', { className:'badge INFERRED' }, 'Inferred')),
      h('div', {}, `${lt ? 'Daugiausia žmonių be ryšio' : 'Peak without mobile signal'}: ${m.peak_people_without_112.no_plan.toLocaleString()} → ${m.peak_people_without_112.plan.toLocaleString()}`),
      h('div', {}, `${(m.people_kept_connected ?? 0).toLocaleString()} ${lt ? 'išlaiko ryšį' : 'kept connected'} · ${(m.people_hours_avoided_0_36 ?? 0).toLocaleString()} ${lt ? 'išvengta žmogaus valandų be ryšio' : 'person-hours saved'}`));
    const intervals = intervalSummary(m, lt, true);
    if (intervals) pb.append(intervals);
    if (m.osnma_unauthenticated_crews_excluded) pb.append(h('div', { className:'sub' },
      lt ? `${m.osnma_unauthenticated_crews_excluded} ekipažų neįtraukta: OSNMA neautentifikuota.` :
        `${m.osnma_unauthenticated_crews_excluded} crew(s) excluded: OSNMA not authenticated.`));
  } else {
    document.getElementById('planToggle').disabled = true;
  }
}
