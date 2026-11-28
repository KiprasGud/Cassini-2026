/* Side panels driven by the timeline hour: headline stats, village ranking, EWSS alert, plan box, provenance, tabs. */
import { state, normText, ramp, pick } from './state.js';
import { tr, ltPlural } from './i18n.js';
import { map, paintMap } from './map.js';
import { renderTimelineChart } from './chart.js';
import { writeHash } from './urlstate.js';
import { refreshOpenPopups } from './popup.js';

/** Move the timeline to hour `nt` and redraw everything that depends on it. */
export function setT(nt) {
  const { D } = state;
  const maxH = (D.meta && D.meta.hours) ? D.meta.hours.length - 1 : 36;
  state.t = Math.max(0, Math.min(maxH, nt));
  const { t } = state;
  document.getElementById('slider').value = t;
  document.getElementById('tlabel').textContent = `T+${t} h`;
  if (t > 0) hideEmptyHint();

  paintMap(t);

  const peopleVal = pick(D.meta, 'expected_people_without_112')[t] ?? 0;
  document.getElementById('sPeople').textContent = peopleVal.toLocaleString();
  document.getElementById('sPeopleCard').classList.toggle('critical', peopleVal >= 500);
  const vs = D.villages.features.map((f) => f.properties);
  document.getElementById('sVill').textContent = vs.filter((p) => (pick(p, 'p_series')[t] || 0) > 0.5).length;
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
  const rank = pool.sort((a, b) => b.priority - a.priority || b.population - a.population).slice(0, 12);
  const rankEl = document.getElementById('rank');
  if (!rank.length) {
    const empty = document.createElement('div');
    empty.className = 'rank-empty';
    empty.textContent = tr(q ? 'rankNoMatch' : 'rankEmpty');
    rankEl.replaceChildren(empty);
    return;
  }
  rankEl.innerHTML = rank.map((p) => (
    `<button type="button" class="v-row" data-id="${p.village_id}">
      <span class="risk-bar" style="background:${ramp(p.p_silent_24h)}"></span>
      <span class="v-main"><b>${p.name}${p.vulnerability > 1 ? `<span class="care">${tr('careTag')}</span>` : ''}</b>
        <span class="sub">${p.population.toLocaleString()} ${tr('people')} · ${p.n_masts_covering} ${state.lang === 'lt' ? `${ltPlural(p.n_masts_covering, 'bokštas', 'bokštai', 'bokštų')} netoliese` : tr('mastsNear')}</span></span>
      <span class="v-when"><b style="color:${p.p_silent_24h >= 0.5 ? '#A8352A' : 'inherit'}">${p.median_silent_start_h === null || p.median_silent_start_h === undefined ? '–' : 'T+' + Math.round(p.median_silent_start_h) + ' h'}</b>
        <span class="sub">${(p.p_silent_24h * 100).toFixed(0)}% · ${tr('cutOffAt')}</span></span>
    </button>`
  )).join('');
  document.querySelectorAll('#rank .v-row').forEach((row) => {
    row.onclick = () => zoomTo(row.dataset.id);
  });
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
  document.querySelectorAll('#tabs button').forEach((b) => b.setAttribute('aria-selected', String(b.dataset.tab === name)));
  document.querySelectorAll('#bottomnav button').forEach((b) => b.setAttribute('aria-current', String(b.dataset.nav === name)));
  writeHash();
}

export function zoomTo(id) {
  state.layers.villages.eachLayer((l) => {
    if (l.feature.properties.village_id === id) {
      map.setView(l.getLatLng(), 12);
      l.openPopup();
    }
  });
  showAlert(id);
}

export function showAlert(id) {
  state.selectedVillageId = id;
  const a = (state.D.alerts || []).find((x) => x.area && x.area.village_id === id);
  const el = document.getElementById('alert');
  writeHash();
  if (!a) {
    el.textContent = tr('noAlert');
    return;
  }
  const camfHtml = a.camf_hex
    ? `<div class="camf-box"><b>CAMF hex (122-bit EWSS):</b> ${a.camf_hex}</div>`
    : '';
  el.innerHTML =
    `<div class="ewss-phone-head"><span><span class="badge SIMULATED">SIMULATED</span> <b>EWSS</b> · ${a.severity.toUpperCase()}</span>`
    + `<span class="sub">${String(a.onset_utc || '').slice(0, 16).replace('T', ' ')} UTC</span></div>`
    + `<p style="margin:6px 0 4px">🇱🇹 ${a.instruction_lt}</p>`
    + `<p style="margin:0" class="sub">🇬🇧 ${a.instruction_en}</p>`
    + camfHtml
    + `<p class="sub" style="margin:6px 0 0">${state.lang === 'lt' ? 'Transliuojama per Galileo EWSS · Siuntėjas' : 'Broadcast via Galileo EWSS · Sender'}: ${a.sender}</p>`;
}

export function renderProvenance(m) {
  document.getElementById('prov').innerHTML = Object.entries(m.provenance || {}).map(([k, v]) => (
    `<div class="prov-row"><span>${k.replace(/_/g, ' ')}<span class="sub">${v.source}${v.detail ? ' – ' + v.detail : ''}</span></span>`
    + `<span class="badge ${v.status}">${v.status.charAt(0) + v.status.slice(1).toLowerCase()}</span></div>`
  )).join('');
}

/** Plan-effect box; disables the plan toggle when meta.json has no plan series. */
export function renderPlanBox(m) {
  if (m.expected_people_without_112_plan && m.peak_people_without_112) {
    const lt = state.lang === 'lt';
    const pb = document.getElementById('planBox');
    pb.style.display = 'block';
    pb.innerHTML =
      `<div class="l">${lt ? 'Plano poveikis (modelis, 0–36 val.)' : 'What the plan changes (model, 0–36 h)'} <span class="badge INFERRED">Inferred</span></div>`
      + `<div>${lt ? 'Daugiausia žmonių be 112' : 'Peak without 112'}: <b>${m.peak_people_without_112.no_plan.toLocaleString()}</b> → <b>${m.peak_people_without_112.plan.toLocaleString()}</b></div>`
      + `<div><b>${(m.people_kept_connected ?? 0).toLocaleString()}</b> ${lt ? 'išlaiko ryšį' : 'kept connected'} · ${(m.people_hours_avoided_0_36 ?? 0).toLocaleString()} ${lt ? 'išvengta žmogaus valandų be ryšio' : 'person-hours saved'}</div>`;
  } else {
    document.getElementById('planToggle').disabled = true;
  }
}
