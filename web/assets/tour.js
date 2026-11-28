/* Auto tour: a hands-free presentation of the whole page with EN/LT subtitles. Starts from the "Auto tour" button,
   the T key or #tour=1; runs in presentation mode, loops forever and stops with Esc or the button.
   Every number in a subtitle comes from meta.json or the loaded layers at run time (no hard-coded figures). */
import { state } from './state.js';
import { tr } from './i18n.js';

const T = { on: false, idx: 0, timers: [], steps: [], loops: 0 };
let H = {}; // hooks from app.js: setPresent, setT, setPlan, setView, showTab, showAlert, zoomTo, playResponse,
//            stopResponse, focusRoadblocks, fitDistrict, stopStory

export function wireTour(hooks) { H = { ...H, ...hooks }; }
export const tourRunning = () => T.on;

const lt = () => state.lang === 'lt';
const fmt = (n) => Math.round(Number(n) || 0).toLocaleString(lt() ? 'lt-LT' : 'en-GB');
const later = (fn, ms) => { const id = setTimeout(() => { if (T.on) fn(); }, ms); T.timers.push(id); return id; };

/* ---------- facts used by the subtitles ---------- */
function facts() {
  const { D } = state;
  const m = D.meta || {};
  const series = m.expected_people_without_112 || [0];
  const peakH = series.indexOf(Math.max(...series));
  const vills = (D.villages && D.villages.features) || [];
  const alertIds = new Set((D.alerts || []).map((a) => a.area && a.area.village_id));
  const ranked = [...vills].sort((a, b) => (b.properties.p_silent_24h || 0) - (a.properties.p_silent_24h || 0));
  const top = ranked[0] && ranked[0].properties;
  const warned = (ranked.find((f) => alertIds.has(f.properties.village_id)) || {}).properties;
  const prov = Object.values(m.provenance || {});
  const count = (s) => prov.filter((p) => p.status === s).length;
  const legs = (D.routes && D.routes.features) || [];
  return {
    m, peakH,
    peak: (m.peak_people_without_112 || {}).no_plan ?? Math.max(...series),
    peakPlan: (m.peak_people_without_112 || {}).plan,
    kept: m.people_kept_connected,
    top, warned,
    crews: new Set(legs.map((f) => f.properties.crew)).size,
    masts: legs.length,
    det: m.detours || { legs: 0, blocks_avoided: 0, crossed: 0 },
    prov: { real: count('REAL'), partial: count('PARTIAL'), inferred: count('INFERRED'), sim: count('SIMULATED') },
    munis: (D.national && D.national.municipalities_run) || null,
    today: state.todayMeta || null,
  };
}

/* ---------- overlays ---------- */
function subtitle(text, label) {
  const el = document.getElementById('subtitle');
  if (!el) return;
  el.hidden = !text;
  el.querySelector('.sub-step').textContent = label || '';
  el.querySelector('.sub-text').textContent = text || '';
}

function showPanel(name) {
  document.body.classList.toggle('tour-lower', Boolean(name));
  document.querySelectorAll('.lower .panel').forEach((p) => p.classList.toggle('tour-focus', p.dataset.panel === name));
  if (name) H.showTab(name);
}

function showReport(on) {
  let fr = document.getElementById('tourReport');
  if (on && !fr) {
    fr = document.createElement('iframe');
    fr.id = 'tourReport'; fr.className = 'tour-report'; fr.title = 'Report';
    fr.src = `report.html#lang=${state.lang}`;
    document.body.append(fr);
  } else if (!on && fr) fr.remove();
}

/** Sentinel-1 before image, then the after image halfway through the step (off: both removed). */
function satellite(on, ms = 9000) {
  const { layers, map } = state;
  const pre = layers.s1Pre, post = layers.s1Post;
  if (!post || !map) return false;
  if (!on) { if (pre) pre.remove(); post.remove(); return true; }
  if (pre) { pre.addTo(map); later(() => { pre.remove(); post.addTo(map); }, ms / 2); } else post.addTo(map);
  return true;
}

/** Move the hour smoothly from a to b over ms (one setT per hour). */
function animateHours(a, b, ms) {
  const steps = Math.max(1, Math.abs(b - a));
  for (let i = 0; i <= steps; i += 1) later(() => H.setT(Math.round(a + ((b - a) * i) / steps)), (ms * i) / steps);
}

function reset() {
  showPanel(null); showReport(false); satellite(false);
  if (state.map) state.map.closePopup();
}

/* ---------- the script ---------- */
function buildSteps() {
  const f = facts();
  const m = f.m;
  const steps = [];
  const add = (s) => steps.push(s);
  add({ ms: 9000, run: () => { H.setView('forecast'); H.setPlan(false); H.setT(0); H.fitDistrict(); },
    en: 'When a storm cuts the power, phone masts keep working on batteries for 2 to 12 hours. When the batteries are empty, the mobile signal is gone, and nobody nearby can call 112.',
    lt: 'Kai audra nutraukia elektrą, ryšio bokštai dirba iš baterijų nuo 2 iki 12 valandų. Kai baterijos išsikrauna, dingsta mobilusis ryšys ir niekas aplinkui negali paskambinti 112.' });
  add({ ms: 8000, run: () => {},
    en: `This is ${m.area}, during the ${m.storm}. We follow ${fmt(m.villages)} villages and ${fmt(m.masts)} mobile masts, hour by hour.`,
    lt: `Tai ${m.area}, audra ${String(m.storm_start_utc || "").slice(0, 10)}. Stebime ${fmt(m.villages)} gyvenvietes ir ${fmt(m.masts)} mobiliojo ryšio bokštus kas valandą.` });
  add({ ms: 11000, run: () => animateHours(0, f.peakH, 9000),
    en: 'Hour by hour the storm breaks power lines. Masts switch to battery (grey), then lose power (black). Villages turn red when they are likely to lose signal.',
    lt: 'Kas valandą audra traukia elektros linijas. Bokštai pereina į baterijas (pilka), vėliau lieka be elektros (juoda). Gyvenvietės raudonuoja, kai joms gresia likti be ryšio.' });
  add({ ms: 9000, run: () => H.setT(f.peakH),
    en: f.peak > 0 ? `At the worst moment, about ${f.peakH} hours after the start, about ${fmt(f.peak)} people may have no mobile signal (model estimate).`
      : 'In this scenario no village is expected to lose mobile signal.',
    lt: f.peak > 0 ? `Blogiausiu metu, praėjus maždaug ${f.peakH} val. nuo pradžios, apie ${fmt(f.peak)} žmonių gali likti be mobiliojo ryšio (modelio įvertis).`
      : 'Šiame scenarijuje nė viena gyvenvietė neturėtų likti be mobiliojo ryšio.' });
  if (f.top) {
    add({ ms: 8000, run: () => H.zoomTo(f.top.village_id),
      en: `${f.top.name} is among the most exposed: a ${Math.round(f.top.p_silent_24h * 100)} % chance of losing signal within 24 hours. A village goes silent only when every mast covering it is down.`,
      lt: `${f.top.name} – viena labiausiai pažeidžiamų: ${Math.round(f.top.p_silent_24h * 100)} % tikimybė per 24 val. likti be ryšio. Gyvenvietė lieka be ryšio tik tada, kai neveikia visi ją dengiantys bokštai.` });
  }
  add({ ms: 9000, run: () => { state.map.closePopup(); H.setView('why'); H.fitDistrict(); },
    en: 'Why? Power lines that run through forest fail first: darker lines are more likely to break. Purple roads are forest roads that falling trees may block.',
    lt: 'Kodėl? Pirmiausia nutrūksta per mišką einančios linijos: kuo tamsesnė linija, tuo didesnė tikimybė. Violetiniai keliai – miško keliai, kuriuos gali užversti medžiai.' });
  if (state.layers.s1Post) {
    add({ ms: 9000, run: () => satellite(true), done: () => satellite(false),
      en: `Copernicus Sentinel-1 radar sees through clouds. First the image from before the storm${(m.s1_images || {}).dates ? ` (${m.s1_images.dates[0]})` : ''}, then after it${(m.s1_images || {}).dates ? ` (${m.s1_images.dates[1]})` : ''}: the change shows where forest was damaged.`,
      lt: `Copernicus Sentinel-1 radaras mato pro debesis. Pirma vaizdas prieš audrą${(m.s1_images || {}).dates ? ` (${m.s1_images.dates[0]})` : ''}, tada po jos${(m.s1_images || {}).dates ? ` (${m.s1_images.dates[1]})` : ''}: pokytis rodo, kur pažeistas miškas.` });
  }
  if (f.masts) {
    add({ ms: 22000, run: () => { H.setView('crews'); H.playResponse(); },
      en: `Without help, nobody is sent. With the plan, ${fmt(f.crews)} fire-station crews drive generators to the ${fmt(f.masts)} masts that serve the most people, before their batteries run out.`,
      lt: `Be pagalbos niekas nevyksta. Pagal planą ${fmt(f.crews)} gaisrinių ekipažai veža generatorius į ${fmt(f.masts)} bokštus, kurie aptarnauja daugiausia žmonių, kol neišsikrovė baterijos.` });
  }
  if (f.det.blocks_avoided || f.det.crossed) {
    const enDet = f.det.legs ? `${fmt(f.det.legs)} crew takes another road around a likely block` : 'no crew needs another road';
    const ltDet = f.det.legs ? `${fmt(f.det.legs)} ekipažas važiuoja kitu keliu aplink tikėtiną užtvarą` : 'nė vienam ekipažui nereikia kito kelio';
    add({ ms: 14000, run: () => { H.stopResponse(); H.setPlan(true); H.setT(2); H.focusRoadblocks('detour'); later(() => { H.setT(3); H.focusRoadblocks('all'); }, 6000); later(() => H.setT(5), 10000); },
      en: `Trees may block roads on the way. Purple marks show where; ${enDet}. On ${fmt(f.det.crossed)} roads there is no faster way round: the expected delay is already in the arrival times. Marks turn green when crews get through or the road is cleared.`,
      lt: `Kelyje medžiai gali užversti kelius. Violetinės žymos rodo kur; ${ltDet}. ${fmt(f.det.crossed)} keliuose greitesnio aplinkkelio nėra: tikėtinas vėlavimas jau įskaičiuotas į atvykimo laiką. Žymos tampa žalios, kai ekipažai pravažiuoja arba kelias išvalomas.` });
  }
  if (f.peakPlan != null) {
    add({ ms: 10000, run: () => { H.setView('crews'); H.setPlan(true); H.setT(f.peakH); H.fitDistrict(); },
      en: `With the plan, the worst moment drops from ${fmt(f.peak)} to ${fmt(f.peakPlan)} people without signal. About ${fmt(f.kept)} people stay connected (model estimate, with generator failures and refuelling).`,
      lt: `Su planu blogiausias momentas sumažėja nuo ${fmt(f.peak)} iki ${fmt(f.peakPlan)} žmonių be ryšio. Apie ${fmt(f.kept)} žmonių išlaiko ryšį (modelio įvertis, įskaičiuoti generatorių gedimai ir pildymas).` });
  }
  if (f.warned) {
    add({ ms: 11000, run: () => { H.setView('forecast'); H.showAlert(f.warned.village_id); },
      en: `Villages still at risk, like ${f.warned.name}, get a Galileo EWSS warning in Lithuanian and English, sent from satellites even when masts are down. Here the broadcast is simulated.`,
      lt: `Vis dar rizikingos gyvenvietės, pvz. ${f.warned.name}, gauna Galileo EWSS įspėjimą lietuvių ir anglų kalbomis – iš palydovų, net kai bokštai neveikia. Čia transliacija imituojama.` });
  }
  if (f.masts) {
    add({ ms: 10000, run: () => showPanel('crews'), done: () => showPanel(null),
      en: 'Every crew is listed with its arrival time and spare time before the battery runs out. Galileo OSNMA checks that each crew\'s position is genuine; a crew that cannot be verified is not sent.',
      lt: 'Kiekvienas ekipažas pateiktas su atvykimo laiku ir laiko atsarga iki baterijos išsikrovimo. Galileo OSNMA tikrina, ar ekipažo padėtis tikra; nepatikrintas ekipažas nesiunčiamas.' });
  }
  add({ ms: 9000, run: () => showPanel('data'), done: () => showPanel(null),
    en: `Every data layer says what it is: ${f.prov.real} measured, ${f.prov.partial} partly measured, ${f.prov.inferred} inferred by the model and ${f.prov.sim} simulated.`,
    lt: `Kiekvienas duomenų sluoksnis pažymėtas: ${f.prov.real} išmatuoti, ${f.prov.partial} iš dalies, ${f.prov.inferred} apskaičiuoti modeliu ir ${f.prov.sim} imituoti.` });
  if (state.layers.municipalities) {
    add({ ms: 9000, run: () => H.setView('lt'),
      en: `The same model runs for ${f.munis ? `all ${fmt(f.munis)} municipalities of` : 'all of'} Lithuania. Colour shows the share of people without signal.`,
      lt: `Tas pats modelis skaičiuojamas ${f.munis ? `visoms ${fmt(f.munis)} Lietuvos savivaldybėms` : 'visai Lietuvai'}. Spalva rodo žmonių be ryšio dalį.` });
  }
  add({ ms: 9000, run: () => showReport(true), done: () => showReport(false),
    en: 'Each run ends in a one-page report for the duty officer: headline numbers, the villages first at risk, the crew plan and the data sources.',
    lt: 'Kiekvienas skaičiavimas baigiasi vieno puslapio ataskaita budinčiajam: pagrindiniai skaičiai, pirmiausia rizikuojančios gyvenvietės, ekipažų planas ir duomenų šaltiniai.' });
  if (f.today && !state.scenario) {
    const t = f.today;
    const tp = (t.peak_people_without_112 || {}).no_plan;
    add({ ms: 10000, run: () => H.setView('forecast'),
      en: `The same model also runs on today's weather forecast (issued ${String((t.scenario || {}).issued_utc || '').slice(0, 16).replace('T', ' ')} UTC): at most about ${fmt(tp)} people may lose signal in the next ${(t.hours || []).length ? t.hours.length - 1 : 36} hours. Open "Today's forecast" to see it.`,
      lt: `Tas pats modelis skaičiuojamas ir pagal šiandienos orų prognozę (paskelbta ${String((t.scenario || {}).issued_utc || '').slice(0, 16).replace('T', ' ')} UTC): artimiausiomis valandomis be ryšio gali likti iki ~${fmt(tp)} žmonių. Atidarykite „Šiandienos prognozė“.` });
  }
  add({ ms: 7000, run: () => { H.setView('forecast'); H.setPlan(false); H.setT(0); H.fitDistrict(); },
    en: 'Mobile Signal Blackout Forecaster: see which villages will lose signal before it happens, and send help in time.',
    lt: 'Mobiliojo ryšio nutrūkimų prognozė: iš anksto matykite, kurios gyvenvietės liks be ryšio, ir laiku siųskite pagalbą.' });
  return steps;
}

function runStep() {
  if (!T.on) return;
  if (T.idx >= T.steps.length) { T.idx = 0; T.loops += 1; T.steps = buildSteps(); }
  const prev = T.steps[T.idx - 1];
  if (prev && prev.done) prev.done();
  const st = T.steps[T.idx];
  try { st.run(); } catch (e) { console.warn('tour step failed', e); }
  subtitle(lt() ? st.lt : st.en, `${T.idx + 1}/${T.steps.length}`);
  T.idx += 1;
  later(() => { if (st.done) st.done(); runStep(); }, st.ms * (state.speed && state.speed > 1 ? 1 / state.speed : 1));
}

export function startTour() {
  if (T.on) return;
  if (H.stopStory) H.stopStory();
  T.on = true; T.idx = 0; T.loops = 0; T.steps = buildSteps();
  document.body.classList.add('touring');
  const btn = document.getElementById('tourBtn');
  if (btn) { btn.textContent = tr('tourStop'); btn.setAttribute('aria-pressed', 'true'); }
  if (!state.present && H.setPresent) H.setPresent(true);
  runStep();
}

export function stopTour() {
  if (!T.on) return;
  T.on = false;
  T.timers.forEach(clearTimeout); T.timers = [];
  if (H.stopResponse) H.stopResponse();
  reset();
  subtitle('');
  document.body.classList.remove('touring');
  const btn = document.getElementById('tourBtn');
  if (btn) { btn.textContent = tr('tourBtn'); btn.setAttribute('aria-pressed', 'false'); }
}

/** Re-render the current subtitle in the other language. */
export function retitleTour() {
  if (!T.on || !T.idx) return;
  T.steps = buildSteps().map((s, i) => (i < T.steps.length ? s : s));
  const st = T.steps[Math.min(T.idx - 1, T.steps.length - 1)];
  subtitle(lt() ? st.lt : st.en, `${T.idx}/${T.steps.length}`);
}
