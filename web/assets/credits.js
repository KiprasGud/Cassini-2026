/* Credits follow reported input provenance, not optional exported columns. */
export function dataCredits(meta = {}) {
  const provenance = meta?.provenance || {};
  const text = Object.values(provenance).map((entry) => `${entry?.source || ''} ${entry?.detail || ''}`).join(' ');
  const credits = ['© OpenStreetMap contributors (ODbL)'];
  if (/copernicus|sentinel|era5/i.test(text)) credits.push('Copernicus data');
  if (/ghsl/i.test(text)) credits.push('GHSL © European Commission, JRC');
  if (/\blhmt\b/i.test(text)) credits.push('LHMT (CC BY-SA 4.0)');
  if (/^opencellid\b/i.test(provenance.masts?.source || '')) credits.push('OpenCelliD (CC BY-SA 4.0)');
  if (/osnmalib/i.test(text)) credits.push('OSNMAlib (EUPL-1.2)');
  return credits.join(' · ');
}
