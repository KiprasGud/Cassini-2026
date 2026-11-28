/* Clock times for model hours. A forecast is about real upcoming hours, so every "T+h" becomes a local time
   (Europe/Vilnius), e.g. "Mon 14:30"; the past storm case keeps "T+h h". */
import { state } from './state.js';
import { isForecast } from './source.js';

const TZ = 'Europe/Vilnius';
const loc = () => (state.lang === 'lt' ? 'lt-LT' : 'en-GB');

export function parseUtc(raw) {
  if (!raw) return null;
  const d = new Date(/(?:Z|[+-]\d\d:\d\d)$/i.test(raw) ? raw : raw + 'Z');
  return Number.isNaN(d.getTime()) ? null : d;
}

/** Date of model hour h (hours after meta.storm_start_utc), or null. */
export function dateAt(h) {
  const t0 = parseUtc(state.D.meta && state.D.meta.storm_start_utc);
  return t0 && Number.isFinite(Number(h)) ? new Date(t0.getTime() + Number(h) * 3600000) : null;
}

/** "Mon 14:30" (local) for a Date. */
export function fmtClock(d, withDay = true) {
  if (!d) return '–';
  return new Intl.DateTimeFormat(loc(), { ...(withDay ? { weekday: 'short' } : {}), hour: '2-digit', minute: '2-digit', timeZone: TZ }).format(d);
}

/** "Mon 1 Dec, 14:30" (local) for a Date or a UTC string. */
export function fmtDate(d) {
  const x = typeof d === 'string' ? parseUtc(d) : d;
  if (!x) return '–';
  return new Intl.DateTimeFormat(loc(), { weekday: 'short', day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit', timeZone: TZ }).format(x);
}

/** Model hour as the page shows it: a clock time for a forecast, "T+h h" for the past case. */
export function clock(h, digits = 1) {
  if (h === null || h === undefined || Number.isNaN(Number(h))) return '–';
  if (isForecast()) return fmtClock(dateAt(h));
  const v = Number(h).toLocaleString(loc(), { maximumFractionDigits: digits });
  return `T+${v} h`;
}

/** Hours from now until model hour h (negative = past); null when not a forecast. */
export function hoursFromNow(h) {
  const d = isForecast() ? dateAt(h) : null;
  return d ? (d.getTime() - Date.now()) / 3600000 : null;
}
