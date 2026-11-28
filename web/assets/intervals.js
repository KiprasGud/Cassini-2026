import { h } from './dom.js';

// Conditional Monte Carlo percentiles are not uncertainty in model parameters.
export function intervalSummary(meta, lt = false) {
  const values = meta && meta.headline_intervals;
  if (!values) return null;
  const entries = lt
    ? [['peak_no_plan', 'Pikas be plano'], ['peak_plan', 'Pikas su planu'], ['people_hours_avoided_0_36', 'Išvengta žmogaus valandų'], ['people_kept_connected', 'Išlaiko ryšį']]
    : [['peak_no_plan', 'Peak without plan'], ['peak_plan', 'Peak with plan'], ['people_hours_avoided_0_36', 'Person-hours avoided'], ['people_kept_connected', 'People kept connected']];
  const box = h('div', { className: 'sub' }, lt ? 'Modelio bandymų P10 / P50 / P90 (parametrai fiksuoti):' : 'Simulation P10 / P50 / P90 (fixed parameters):');
  for (const [key, label] of entries) {
    const q = values[key];
    if (q && [q.p10, q.p50, q.p90].every(Number.isFinite)) box.append(h('div', {}, `${label}: ${q.p10.toLocaleString()} / ${q.p50.toLocaleString()} / ${q.p90.toLocaleString()}`));
  }
  box.append(h('div', {}, lt ? 'Kiekvieno bandymo pikas skiriasi nuo vidutinės kreivės piko.' : 'Per-run peaks differ from the peak of the mean curve.'));
  return box;
}
