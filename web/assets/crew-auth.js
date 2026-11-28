import { state } from './state.js';
import { tr } from './i18n.js';

/** C01 records authentication of navigation data. Demo recordings are reused across crews. */
export function crewAuth(raw, source = state.D.meta?.provenance?.osnma?.status) {
  const status = String(raw || '').trim();
  const simulated = /simulated/i.test(status) || source === 'SIMULATED';
  const sample = /sample recording/i.test(status);
  const verified = status === 'AUTHENTICATED' && source === 'REAL';
  const key = simulated ? (status.startsWith('FAILED') ? 'authDemoFailed' : 'authDemo')
    : sample ? 'authSample' : verified ? 'authDevice' : 'authUnverified';
  const badge = simulated ? 'SIMULATED' : verified ? 'REAL' : sample || source === 'PARTIAL' ? 'PARTIAL' : 'UNKNOWN';
  return { verified, label: tr(key), badge };
}
