/* Village resilience nodes (nodes.json / live poll) and the space-data status chips. */
import { state, getJson } from './state.js';
import { tr } from './i18n.js';
import { map, svgIcon, NODE_SVG } from './map.js';

export function renderSpaceChips(nodesOverride = null) {
  const { D } = state;
  const el = document.getElementById('spaceChips');
  if (!el || !D.meta) return;
  const prov = D.meta.provenance || {};
  const dotColor = {
    REAL: '#2B746E',
    PARTIAL: '#9A6200',
    INFERRED: '#9A6200',
    SIMULATED: '#A8352A',
  };
  const nodeList = nodesOverride || D.nodes;
  const chips = [
    ['Sentinel-1', prov.s1_change ? prov.s1_change.status : 'SIMULATED'],
    ['DEM', prov.dem ? prov.dem.status : 'SIMULATED'],
    ['GHSL', prov.population ? prov.population.status : 'SIMULATED'],
    ['OSNMA', prov.osnma ? prov.osnma.status : 'SIMULATED'],
    ['EWSS', prov.ewss_alerts ? prov.ewss_alerts.status : 'SIMULATED'],
  ];
  if (Array.isArray(nodeList) && nodeList.length) {
    const anyReal = nodeList.some((n) => !n.simulated);
    chips.push([`Nodes (${nodeList.length})`, anyReal ? 'REAL' : 'SIMULATED']);
  }
  el.innerHTML = chips.map(([lbl, st]) => (
    `<span class="chip" title="${lbl}: ${st}"><span class="chip-dot" style="background:${dotColor[st] || '#8C8174'}"></span>${lbl}</span>`
  )).join('');
}

export function renderNodesLayer(nodesList) {
  const { layers } = state;
  if (layers.nodes) {
    if (state.layerControl) state.layerControl.removeLayer(layers.nodes);
    map.removeLayer(layers.nodes);
    layers.nodes = null;
  }
  if (!Array.isArray(nodesList) || !nodesList.length) return;
  const grp = L.layerGroup();
  for (const n of nodesList) {
    if (typeof n.lat !== 'number' || typeof n.lon !== 'number') continue;
    const color = n.mains ? '#2B746E' : (n.battery_pct <= 25 ? '#A8352A' : '#D9824F');
    const icon = svgIcon(`<span title="${n.node_id}">${NODE_SVG(color)}</span>`, 'node-icon', 28, 28);
    const badge = n.simulated ? '<span class="badge SIMULATED">SIMULATED</span>' : '<span class="badge REAL">LIVE</span>';
    const marker = L.marker([n.lat, n.lon], { icon });
    marker.bindPopup(
      `<b>Node ${n.node_id}</b> ${badge}<br>`
      + (n.village_name ? `${n.village_name} (${n.village_id || ''})<br>` : '')
      + `Mains: <b>${n.mains ? 'ON' : 'OFF (on battery)'}</b><br>`
      + `Battery: <b>${n.battery_pct}%</b> · ${n.ts_utc}`,
    );
    marker.addTo(grp);
  }
  layers.nodes = grp.addTo(map);
  if (state.layerControl) state.layerControl.addOverlay(layers.nodes, tr('nodesTitle'));
}

export function toggleLiveNodes() {
  const btn = document.getElementById('liveNodesBtn');
  if (state.liveTimer) {
    clearInterval(state.liveTimer);
    state.liveTimer = null;
    btn.classList.remove('active');
    btn.textContent = tr('liveBtn');
    return;
  }
  btn.classList.add('active');
  const poll = async () => {
    const live = await getJson('http://127.0.0.1:8080/nodes');
    if (Array.isArray(live)) {
      renderNodesLayer(live);
      renderSpaceChips(live);
      btn.textContent = `${tr('liveBtn')} (${live.length})`;
    } else {
      btn.textContent = `${tr('liveBtn')} (offline)`;
    }
  };
  poll();
  state.liveTimer = setInterval(poll, 2500);
}
