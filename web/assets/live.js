/* Live forecast UI: data-source picker, storm status pill, "forecast, not observed" banner, the national
   "hit first" table (municipalities ordered by forecast status, expected first loss of signal and peak) and the
   7-day weather (every day, also when calm: from the model run, or fetched in the browser by "Forecast now"). */
import { state } from './state.js';
import { tr } from './i18n.js';
import { h, onSelectCommit } from './dom.js';
import { go, isForecast } from './source.js';
import { fmtDate, parseUtc } from './clock.js';
import { openable, selectMuni, DETAIL_SLUG } from './national.js';

const num = (v, d = 0) => (v !== null && v !== undefined && Number.isFinite(Number(v)) ? Number(v).toLocaleString(state.lang === 'lt' ? 'lt-LT' : 'en-GB', { maximumFractionDigits: d }) : '–');
const deg = (v) => (Number.isFinite(v) ? num(Math.round(v) + 0, 0) : '–'); // + 0: no "-0"
const pct = (p) => (p === null || p === undefined ? '–' : `${num(p * 100)} %`);
const short = (name) => String(name || '').replace(' savivaldybė', '').replace(' rajono', ' r.');
const ORDER = { warning: 0, watch: 1, calm: 2 };
const STALE_H = 12;

/** calm | watch | warning of the data shown (meta.scenario), or null for the past case. */
export function shownStatus() {
  const sc = state.D.meta && state.D.meta.scenario;
  if (!sc || sc.kind !== 'forecast') return null;
  return sc.status || (sc.storm_in_forecast ? 'warning' : 'calm');
}

export function renderSourcePicker() {
  const sel = document.getElementById('scenarioPicker');
  if (!sel) return;
  const opts = [];
  const live = h('optgroup', { label: tr('srcLiveGroup') });
  state.runs.forEach((r, i) => {
    const o = new Option(`${i === 0 ? tr('srcLatest') : tr('srcEarlier')} · ${fmtDate(r.issued_utc)}`, `live:${r.run}`);
    live.append(o);
  });
  if (state.runs.length) opts.push(live);
  const past = h('optgroup', { label: tr('srcPastGroup') });
  past.append(new Option(tr('srcStorm'), 'storm'));
  if (state.todayMeta && state.todayMeta.scenario && (!state.runs.length || state.mode === 'today')) past.append(new Option(tr('srcToday'), 'today'));
  opts.push(past);
  const plans = ((state.server && state.server.plans) || []).filter((p) => p.state === 'done');
  if (plans.length || state.mode === 'plan') {
    const g = h('optgroup', { label: tr('srcPlanGroup') });
    const list = plans.length ? plans : [state.planInfo];
    for (const p of list.slice(0, 15)) g.append(new Option(`${p.created_utc} · ${short(p.slug) || 'Varėna'} (${tr(p.scenario === 'storm' ? 'srcPlanStorm' : 'srcPlanForecast')})`, `plan:${p.id}`));
    opts.push(g);
  }
  sel.replaceChildren(...opts);
  sel.value = state.mode === 'live' ? `live:${state.run.run}` : state.mode === 'plan' ? `plan:${state.planInfo.id}` : state.mode;
  sel.setAttribute('aria-label', tr('ariaScenario'));
  sel.hidden = false;
  onSelectCommit(sel, (value) => {
    const [kind, id] = value.split(':');
    // the municipality may not be modelled in the other run: source.js then falls back to All Lithuania
    if (kind === 'live') go({ src: 'live', run: id === (state.runs[0] || {}).run ? '' : id, m: state.mode === 'live' ? state.muni : '' });
    else if (kind === 'plan') go({ src: 'plan', op: id, tab: 'orders' });
    else go({ src: kind });
  });
}

export function renderStatusPill() {
  const el = document.getElementById('opsStatus');
  if (!el) return;
  const n = state.D.national;
  if (state.allLt && state.mode === 'live' && n) {
    const c = (state.wx && state.wx.status_counts) || n.status_counts || {};
    const st = c.warning ? 'warning' : c.watch ? 'watch' : 'calm';
    el.className = `ops-status ${st}`;
    el.textContent = `${tr('st_' + st)}${st !== 'calm' ? ` · ${num(c[st])} / ${num((n.municipalities || []).length)}` : ''}`;
    el.title = tr('stHelp');
    el.hidden = false;
    return;
  }
  const st = shownStatus();
  if (!st) {
    el.className = 'ops-status past';
    el.textContent = tr('stPast');
    el.hidden = state.mode !== 'storm' || !state.latest;
    return;
  }
  const sc = state.D.meta.scenario;
  const onset = sc.onset_utc || sc.ensemble_onset_utc;
  let txt = tr('st_' + st);
  if (st !== 'calm' && onset) txt += ` · ${tr('stFrom')} ${fmtDate(onset)}`;
  if (sc.p_storm !== null && sc.p_storm !== undefined && st !== 'calm') txt += ` · ${pct(Math.max(sc.p_storm, sc.p_storm_any || 0))} ${tr('stOfForecasts')}`;
  el.className = `ops-status ${st}`;
  el.textContent = txt;
  el.title = tr('stHelp');
  el.hidden = false;
}

/** Age of the live run and the last failed refresh, if any (index.json last_attempt). */
function staleNote() {
  if (state.mode !== 'live' || !state.run) return '';
  const parts = [];
  const age = (Date.now() - (parseUtc(state.run.generated_utc || state.run.issued_utc) || new Date()).getTime()) / 3600000;
  if (age > STALE_H) parts.push(tr('staleRun').replace('{n}', num(age)));
  const la = state.lastAttempt;
  if (la && la.error) parts.push(tr('lastAttemptFail').replace('{e}', String(la.error).slice(0, 160)));
  return parts.join(' ');
}

export function renderForecastBanner() {
  const banner = document.getElementById('forecastBanner');
  if (!banner) return;
  const stale = staleNote();
  const notice = state.notice ? tr(state.notice.key).replace('{m}', short(state.notice.m)) + ' ' : '';
  if (state.allLt) {
    banner.textContent = notice + tr('allLtBanner') + (stale ? ` ${stale}` : '');
    banner.className = `forecast-banner ${stale ? 'watch' : 'calm'}`;
    banner.hidden = false;
    return;
  }
  const sc = state.D.meta && state.D.meta.scenario;
  if (!isForecast()) {
    banner.hidden = true;
    if (state.mode === 'plan') { banner.textContent = tr('planBanner'); banner.hidden = false; }
    return;
  }
  const st = shownStatus();
  // the banner names the 48 h model window, so it shows that window's peak (the 7-day peak is in the weather table)
  banner.textContent = notice + tr('fcBanner').replaceAll('{i}', fmtDate(sc.issued_utc)).replaceAll('{g}', num(sc.peak_gust_ms ?? sc.forecast_peak_gust_ms, 1))
    + ' ' + tr('fcBanner_' + st) + (state.mode === 'plan' ? ` ${tr('planBanner')}` : '') + (stale ? ` ${stale}` : '');
  banner.className = `forecast-banner ${st}`;
  banner.hidden = false;
}

/** Table rows that act as links: click, Enter or Space. */
function linkRow(row, go_) {
  row.setAttribute('role', 'link');
  row.tabIndex = 0;
  row.addEventListener('click', go_);
  row.addEventListener('keydown', (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); go_(); } });
  return row;
}

/** Municipalities ordered by when they are hit (live forecast only). */
export function renderHitFirst() {
  const box = document.getElementById('hitFirst');
  if (!box) return;
  const n = state.D.national;
  if (state.mode !== 'live' || !n || n.scope !== 'forecast') { box.hidden = true; return; }
  const rows = (n.municipalities || []).filter((r) => r.forecast_status === 'warning' || r.forecast_status === 'watch');
  const counts = n.status_counts || {};
  const head = h('p', { className: 'sub' }, tr('hitSub').replace('{w}', num(counts.warning || 0)).replace('{a}', num(counts.watch || 0))
    .replace('{c}', num(counts.calm || 0)).replace('{i}', fmtDate(n.issued_utc)));
  if (!rows.length) {
    box.replaceChildren(h('h2', {}, tr('hitTitle')), head, h('div', { className: 'rank-empty' }, tr('hitNone')));
    box.hidden = false;
    return;
  }
  const tr_ = (r) => {
    const peak = (r.peak_people_without_112 || {}).no_plan;
    const first = r.first_loss_utc ? `${fmtDate(r.first_loss_utc)}${r.first_loss_village ? ` · ${r.first_loss_village}` : ''}` : (r.status === 'ok' ? tr('hitNoVillage') : tr('hitNotRun'));
    const cur = !state.allLt && r.slug === state.muni;
    const row = h('tr', { className: cur ? 'cur' : '' },
      h('th', { scope: 'row' }, short(r.name)),
      h('td', {}, h('span', { className: `st-chip ${r.forecast_status}` }, tr('st_' + r.forecast_status))),
      h('td', {}, r.onset_utc ? fmtDate(r.onset_utc) : '–', r.onset_from === 'ensemble' ? h('span', { className: 'sub' }, ` (${tr('hitEns')})`) : null),
      h('td', { className: 'num' }, pct(r.p_storm_any ?? r.p_storm)),
      h('td', { className: 'num' }, num(r.forecast_peak_gust_ms, 1)),
      h('td', { className: 'num' }, num(peak)),
      h('td', {}, first));
    return cur || !openable(r.slug) ? row : linkRow(row, () => selectMuni(r.slug));
  };
  const cols = ['hitMuni', 'hitStatus', 'hitOnset', 'hitP', 'hitGust', 'hitPeak', 'hitFirstLoss'];
  box.replaceChildren(h('h2', {}, tr('hitTitle')), head,
    h('div', { className: 'crew-table-wrap', tabindex: 0 }, h('table', { className: 'crew-table hit-table' },
      h('thead', {}, h('tr', {}, ...cols.map((k) => h('th', { scope: 'col' }, tr(k))))),
      h('tbody', {}, ...rows.slice(0, 20).map(tr_)))));
  box.hidden = false;
}

/* ---------- 7-day weather ---------- */
const dayFmt = () => new Intl.DateTimeFormat(state.lang === 'lt' ? 'lt-LT' : 'en-GB', { weekday: 'short', day: 'numeric', month: 'short', timeZone: 'UTC' });
const dayLabel = (iso) => dayFmt().format(new Date(`${iso}T12:00:00Z`));
const gustCls = (g) => (g >= 20 ? 'wx-storm' : g >= 15 ? 'wx-windy' : '');
const showDays = (daily) => (daily || []).filter((d) => d.hours >= 6);   // drop the last hour of today etc.

/** Weather rows per slug: the browser fetch wins (newer), else the run's national.json, else this area's meta. */
function wxRows() {
  const out = {};
  for (const r of ((state.D.national || {}).municipalities || [])) if (r.daily) out[r.slug] = { ...r, src: 'run' };
  const sc = state.D.meta && state.D.meta.scenario;
  const cur = state.muni || DETAIL_SLUG;
  if (sc && sc.daily && !state.allLt) out[cur] = { ...(out[cur] || {}), ...sc, name: (out[cur] || {}).name || state.D.meta.area, daily: sc.daily, forecast_status: sc.status, src: 'run' };
  for (const r of ((state.wx || {}).municipalities || [])) out[r.slug] = { ...(out[r.slug] || {}), ...r, src: 'browser' };
  return out;
}

function sourceLine(rows) {
  const any = Object.values(rows)[0];
  if (!any) return null;
  const wx = state.wx;
  const txt = any.src === 'browser' && wx
    ? tr('wxSrcBrowser').replace('{t}', fmtDate(wx.fetched_utc)) + (wx.ensemble ? '' : ` ${tr('wxNoEns')}`)
    : tr('wxSrcRun').replace('{t}', fmtDate((state.D.national || {}).issued_utc || (state.D.meta.scenario || {}).issued_utc));
  return h('p', { className: 'sub wx-src' }, `${txt} ${tr('wxCredit')}.`);
}

/** The weather card: 7 day columns for one municipality, or a table of every municipality on All Lithuania. */
export function renderWeather() {
  const box = document.getElementById('wxBox');
  if (!box) return;
  const rows = wxRows();
  const title = h('h2', { id: 'wxTitle' }, tr('wxTitle'));
  if (!Object.keys(rows).length) {
    box.replaceChildren(title, h('p', { className: 'sub' }, state.wxLoading ? tr('wxLoading') : tr('wxNone')));
    box.hidden = false;
    return;
  }
  const one = !state.allLt ? rows[state.muni || DETAIL_SLUG] || null : null;
  if (one || (!state.allLt && !state.D.national)) {
    const r = one || {};
    const days = showDays(r.daily);
    const cell = (d, k, dig = 1) => h('td', { className: `num ${k === 'gust_max' ? gustCls(d.gust_max) : ''}` }, num(d[k], dig));
    const head = h('tr', {}, h('th', { scope: 'col' }, tr('wxDay')), ...days.map((d) => h('th', { scope: 'col', title: d.partial ? tr('wxPartial') : '' }, dayLabel(d.date) + (d.partial ? '*' : ''))));
    const line = (label, k) => h('tr', {}, h('th', { scope: 'row' }, tr(label)), ...days.map((d) => cell(d, k)));
    const temp = h('tr', {}, h('th', { scope: 'row' }, tr('wxTemp')), ...days.map((d) => h('td', { className: 'num' }, `${deg(d.t_min)}…${deg(d.t_max)}`)));
    box.replaceChildren(...[title,
      h('p', { className: 'sub' }, tr('wxSubMuni').replace('{m}', short(r.name || (state.D.meta || {}).area))),
      h('div', { className: 'crew-table-wrap', tabindex: 0 }, h('table', { className: 'crew-table wx-table' }, h('thead', {}, head),
        h('tbody', {}, line('wxGust', 'gust_max'), line('wxWind', 'wind_mean'), line('wxRain', 'precip_mm'), temp))),
      days.some((d) => d.gust_max >= 20) ? h('p', { className: 'sub wx-storm-note' }, `■ ${tr('wxStorm')}`) : null,
      sourceLine(rows)].filter(Boolean));
    box.hidden = false;
    return;
  }
  const list = Object.values(rows).filter((r) => r.name).sort((a, b) => (ORDER[a.forecast_status] ?? 3) - (ORDER[b.forecast_status] ?? 3)
    || (b.forecast_peak_gust_ms || 0) - (a.forecast_peak_gust_ms || 0));
  const tr_ = (r) => {
    const days = showDays(r.daily);
    const top = days.reduce((a, d) => (!a || d.gust_max > a.gust_max ? d : a), null);
    const rain = days.length && days.every((d) => Number.isFinite(d.precip_mm))
      ? days.reduce((sum, d) => sum + d.precip_mm, 0) : null;
    const tmin = Math.min(...days.map((d) => d.t_min).filter(Number.isFinite));
    const tmax = Math.max(...days.map((d) => d.t_max).filter(Number.isFinite));
    const row = h('tr', {},
      h('th', { scope: 'row' }, short(r.name)),
      h('td', {}, h('span', { className: `st-chip ${r.forecast_status || 'unknown'}` }, tr('st_' + (r.forecast_status || 'unknown')))),
      h('td', {}, top ? dayLabel(top.date) : '–'),
      h('td', { className: `num ${gustCls(top && top.gust_max)}` }, num(top && top.gust_max, 1)),
      h('td', { className: 'num' }, num(rain, 0)),
      h('td', { className: 'num' }, Number.isFinite(tmin) ? `${deg(tmin)}…${deg(tmax)}` : '–'));
    return openable(r.slug) ? linkRow(row, () => selectMuni(r.slug)) : row;
  };
  const cols = ['hitMuni', 'hitStatus', 'wxWindiest', 'wxGust', 'wxRainSum', 'wxTemp'];
  box.replaceChildren(title, h('p', { className: 'sub' }, tr('wxSubLt')),
    h('div', { className: 'crew-table-wrap wx-lt', tabindex: 0 }, h('table', { className: 'crew-table wx-table' },
      h('thead', {}, h('tr', {}, ...cols.map((k) => h('th', { scope: 'col' }, tr(k))))),
      h('tbody', {}, ...list.map(tr_)))),
    ...[sourceLine(rows)].filter(Boolean));
  box.hidden = false;
}
