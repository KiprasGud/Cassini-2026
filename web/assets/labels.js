/* Wording for values that arrive as data: numbers, place and storm names, provenance layer keys.
   Everything follows the page language, not the browser locale. */
import { state } from './state.js';
import { fmtDate } from './clock.js';

const lt = () => state.lang === 'lt';

/** A number in the page language ("1,582" / "1 582"). */
export const fmtN = (v, digits = 3) => Number(v).toLocaleString(lt() ? 'lt-LT' : 'en-GB', { maximumFractionDigits: digits });

const MONTHS_LT = ['sausio', 'vasario', 'kovo', 'balandžio', 'gegužės', 'birželio', 'liepos', 'rugpjūčio', 'rugsėjo', 'spalio', 'lapkričio', 'gruodžio'];
const MONTHS_EN = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'];

/** meta.area: the detailed district is written in English in the data. */
export const areaName = (area) => (lt() && area === 'Varėna district' ? 'Varėnos rajonas' : String(area || ''));

/** meta.storm: "22 August 2026 storm" or "weather forecast fetched <UTC>"; any other text is shown as it is. */
export function stormName(storm) {
  const f = /^weather forecast fetched (\d{4}-\d\d-\d\d) (\d\d:\d\d(?::\d\d)?) UTC$/.exec(storm || '');
  if (f) return `${lt() ? 'orų prognozė gauta' : 'weather forecast fetched'} ${fmtDate(`${f[1]}T${f[2]}Z`)}`;
  const m = /^(\d{1,2}) (\w+) (\d{4}) storm$/.exec(storm || '');
  const month = m ? MONTHS_EN.indexOf(m[2]) : -1;
  return lt() && month >= 0 ? `${m[3]} m. ${MONTHS_LT[month]} ${m[1]} d. audra` : String(storm || '');
}

/* meta.json provenance keys -> [English, Lithuanian] */
const LAYERS = {
  calibration: ['Model calibration', 'Modelio kalibravimas'],
  power_lines: ['Power lines', 'Elektros linijos'],
  grid_topology: ['Grid topology', 'Tinklo struktūra'],
  forest: ['Forest', 'Miškai'],
  wind: ['Wind', 'Vėjas'],
  soil: ['Soil wetness', 'Dirvožemio drėgmė'],
  storm_onset: ['Storm onset', 'Audros pradžia'],
  storm_time_used: ['Storm time used', 'Naudotas audros laikas'],
  storm_correlation: ['Correlated failures', 'Susiję gedimai'],
  dem: ['Terrain height', 'Reljefo aukštis'],
  s1_change: ['Sentinel-1 change', 'Sentinel-1 pokyčiai'],
  s1_lines: ['Sentinel-1 on power lines', 'Sentinel-1 ties linijomis'],
  masts: ['Phone masts', 'Ryšio bokštai'],
  battery: ['Mast battery life', 'Bokštų baterijų trukmė'],
  study_area: ['Study area', 'Tiriama teritorija'],
  population: ['Population', 'Gyventojai'],
  facilities: ['Care facilities', 'Globos įstaigos'],
  backhaul: ['Mast backhaul links', 'Bokštų perdavimo ryšiai'],
  feeders: ['Power feeders', 'Maitinimo linijos'],
  coverage: ['Mobile coverage', 'Ryšio aprėptis'],
  road_blockage: ['Blocked roads', 'Užtverti keliai'],
  road_blockage_s1: ['Sentinel-1 on roads', 'Sentinel-1 ties keliais'],
  depots: ['Fire stations', 'Ugniagesių komandos'],
  depot_inventory: ['Crews and generators', 'Ekipažai ir generatoriai'],
  osnma: ['Galileo OSNMA', 'Galileo OSNMA'],
  osnma_spoof_demo: ['OSNMA spoofing demo', 'OSNMA klastojimo demonstracija'],
  dispatch_effect: ['Repair-crew plan effect', 'Remonto plano poveikis'],
  ewss_alerts: ['Galileo EWSS warnings', 'Galileo EWSS įspėjimai'],
  ewss_camf: ['Warning message bits (CAMF)', 'Įspėjimo pranešimo bitai (CAMF)'],
};

export const layerName = (key) => (LAYERS[key] ? LAYERS[key][lt() ? 1 : 0] : String(key).replace(/_/g, ' '));
