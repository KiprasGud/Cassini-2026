# WP07 — Galileo EWSS / CAMF encoder

**Context.** Villages about to lose mobile coverage get a warning via the Galileo Emergency Warning
Satellite Service (EWSS), which reaches receivers without terrestrial networks. EWSS is not operational
yet (EUSPA: "under development"); the message format is the Common Alert Message Format (CAMF), published by
the GSC (EWSS documents page, CAMF v1.2, March 2026). Today `web/data/alerts.json` holds readable JSON
labelled SIMULATED. This WP produces genuine CAMF bitstreams, so the Galileo part is spec-accurate.

**You own:** `blackout/ewss.py` (new), `tests/test_ewss.py`, `tests/fixtures/wp07/**`, `docs/EWSS.md`,
`docs/handoff/WP07.md`.
**Read only:** `blackout/alerts.py` (alert dict schema), `web/data/alerts.json` (examples).

## Contract C07
`encode_camf(alert) -> hex str`, `decode_camf(hex) -> dict`, `FIELDS` table.

## M1 (Sat 20:00)
1. Get the CAMF specification from https://www.gsc-europa.eu/electronic-library/programme-reference-documents
   (EWSS section). Build `FIELDS` with names, bit lengths and value tables **from the document only** —
   cite section numbers in `docs/EWSS.md`. If a field is unclear, mark it `TODO` rather than guessing.
2. Map our alert dict → CAMF fields: hazard category (closest match to "utility/telecom outage"), severity,
   onset/duration, target area (centre + radius → the spec's area encoding), language, guidance library
   index (pre-defined instructions) where the spec offers one.
3. Round-trip tests: encode→decode preserves every encodable field; fixed hex vectors in fixtures.

## M2 (Tue 12:00)
- Compare against any test vectors or examples in the spec / AWARE project material; document mismatches.
- `docs/EWSS.md`: what fits in one message, what does not (free text vs library instructions), how a
  Lithuanian-language instruction would be delivered.

## M3 — tiny receiver demo: decode a hex message and render it as the phone would (HTML snippet for WP09).

**Acceptance:** spec-cited field table, passing round-trip tests, honest list of assumptions.
