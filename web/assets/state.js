/* The one shared, mutable state object of the page, plus small pure helpers used by every module. */

export const state = {
  D: {}, // loaded web/data files (meta, villages, masts, lines, routes, depots, blocked, s1, alerts, osnmaTrack, nodes)
  map: null, // Leaflet map (map.js)
  layers: {},
  layerControl: null,
  legendControl: null,
  t: 0, // hour shown on the timeline
  playTimer: null,
  playbackSpeed: 1,
  storyTimer: null,
  liveTimer: null,
  usePlan: false,
  present: false, // presentation mode (app.js setPresent)
  lang: 'en',
  selectedVillageId: null,
  tab: 'villages', // open details tab: villages | crews | data
  hashReady: false, // set once the URL hash has been applied (urlstate.js)
  villageQuery: '',
  base: 'data/', // where this view's files live: data/ (Varėna, default) or data/m/<slug>/
  muni: null, // slug of the municipality shown, null = the default Varėna district run
  mode: 'storm', // data source (source.js): live | storm | plan | today
  natBase: 'data/', // folder of national.json / municipalities.geojson / lt/ for this source
  latest: null, runs: [], run: null, planInfo: null, server: null, rankSort: 'soon',
};

export const normText = (s) => String(s || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();

export const OP_COLOR = {
  Telia: '#7B5EA7',
  'Bitė': '#C9A227',
  Bite: '#C9A227',
  Tele2: '#2B746E',
  unknown: '#8C8174',
};

export const getJson = async (url) => {
  try {
    const r = await fetch(url, { cache: 'no-store' });
    return r.ok ? await r.json() : null;
  } catch {
    return null;
  }
};

export const ramp = (p) => getComputedStyle(document.documentElement).getPropertyValue(p >= 0.75 ? '--risk-5' : p >= 0.5 ? '--risk-4' : p >= 0.25 ? '--risk-3' : p >= 0.05 ? '--risk-2' : '--risk-1').trim();
export const pick = (o, k) => (state.usePlan && o[k + '_plan'] !== undefined) ? o[k + '_plan'] : o[k];
export const maxHour = () => (state.D.meta.hours ? state.D.meta.hours.length : 37) - 1;
