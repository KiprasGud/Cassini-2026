/* Timeline chart: expected people without 112 per hour, with and without the plan. */
import { state, pick } from './state.js';
import { tr } from './i18n.js';

export function renderTimelineChart() {
  const { D, t } = state;
  const svg = document.getElementById('timelineSvg');
  if (!svg || !D.meta || !D.meta.expected_people_without_112) return;
  const noPlan = D.meta.expected_people_without_112;
  const withPlan = D.meta.expected_people_without_112_plan;
  const n = noPlan.length;
  const maxY = Math.max(10, ...noPlan, ...(withPlan || [0]));
  const W = 360;
  const H = 120;
  const padL = 6;
  const padR = 6;
  const padT = 8;
  const padB = 14;
  const cw = W - padL - padR;
  const ch = H - padT - padB;
  const xAt = (i) => padL + (i / Math.max(1, n - 1)) * cw;
  const yAt = (v) => padT + ch - (v / maxY) * ch;

  const ptsNo = noPlan.map((v, i) => `${xAt(i).toFixed(1)},${yAt(v).toFixed(1)}`).join(' ');
  let areaHtml = `<polygon points="${xAt(0).toFixed(1)},${(padT + ch).toFixed(1)} ${ptsNo} ${xAt(n - 1).toFixed(1)},${(padT + ch).toFixed(1)}" fill="#F6DAD6" />`;
  let planHtml = '';
  if (withPlan && withPlan.length === n) {
    const ptsPlan = withPlan.map((v, i) => `${xAt(i).toFixed(1)},${yAt(v).toFixed(1)}`).join(' ');
    planHtml = `<polyline fill="none" stroke="#2B746E" stroke-width="2.5" points="${ptsPlan}" />`;
  }
  const curX = xAt(t).toFixed(1);
  const curY = yAt(pick(D.meta, 'expected_people_without_112')[t] || 0).toFixed(1);

  svg.innerHTML =
    areaHtml
    + `<polyline fill="none" stroke="#A8352A" stroke-width="2.5" points="${ptsNo}" />`
    + planHtml
    + `<line x1="${curX}" y1="${padT}" x2="${curX}" y2="${padT + ch}" stroke="#6E645A" stroke-width="1" stroke-dasharray="3 2" />`
    + `<circle cx="${curX}" cy="${curY}" r="3.5" fill="${state.usePlan ? '#2B746E' : '#A8352A'}" stroke="#FFFFFF" stroke-width="1.5" />`
    + `<text x="${padL}" y="${H - 2}" fill="#6E645A" font-size="10">T+0</text>`
    + `<text x="${(W / 2 - 12).toFixed(0)}" y="${H - 2}" fill="#6E645A" font-size="10">T+18</text>`
    + `<text x="${(W - 32).toFixed(0)}" y="${H - 2}" fill="#6E645A" font-size="10">T+${n - 1}h</text>`;

  document.getElementById('chartLegend').innerHTML =
    `<span><span style="color:#A8352A">━</span> ${tr('chartNoPlan')} (${Math.max(...noPlan).toLocaleString()})</span>`
    + (withPlan ? `<span><span style="color:#2B746E">━</span> ${tr('chartPlan')} (${Math.max(...withPlan).toLocaleString()})</span>` : '');
}
