# Galileo OSNMA in this project (WP01)

## What runs today
`python osnma/run_osnma.py --sample` runs [OSNMAlib](https://github.com/Algafix/OSNMA) (EUPL-1.2) on the
Septentrio SBF recording bundled in its `custom_run/` folder, with the official Merkle tree and public key
ID 2 shipped there. Result on 2026-11-28 (`data/processed/osnma_status.json`):

| field | value |
|---|---|
| recording | 2025-12-12 13:21–14:38 UTC (GST WN 1372), 155 subframes |
| NMA status | OPERATIONAL, public key ID 2 |
| authenticated ADKD0 satellites (max) | 11 |
| time to first authenticated fix (>= 4 sats) | 90 s after first logged subframe (warm start: public key pre-loaded, KROOT received over the air) |

This is a **real cryptographic verification of real Galileo signals**, but it is OSNMAlib's recording, **not a
crew device**. The summary JSON says so (`source_kind: osnmalib_sample_sbf`, `crew_device: false`).

## GnssLogger path (phone)
`python osnma/run_osnma.py --gnsslogger <file> [--chipset broadcom|mediatek]` uses OSNMAlib's `AndroidGNSSLog`.
Until a phone log exists, it is tested with `tests/fixtures/wp01/gnsslogger_from_sbf_5min.txt`, produced by
`osnma/sbf_to_gnsslogger.py`: the real E1-B pages of the SBF sample re-encoded in GnssLogger `Raw`/`Nav`
layout (first line `# SYNTHETIC ...`, detected and labelled `gnsslogger_synthetic`). Running OSNMAlib on the
full re-encoded file gives exactly the same result as the SBF run (11 sats, TTFAF 90 s); the 5-minute
fixture authenticates 9 satellites. This proves the parser path, not that a given phone outputs usable Nav
bits — many phones/chipsets do not report Galileo I/NAV pages at all.

One to three authenticated satellites are reported as PARTIALLY AUTHENTICATED, not as a complete
authenticated fix; TTFAF remains unknown until at least four authenticate. Even a complete result
does not establish that other crews or later timestamps are authenticated. A real crew-field
recording has not yet been supplied, so the included synthetic-format fixture is not field validation.

## Recording on a phone (to make it real)
1. Android phone with Galileo; Developer options → "Force full GNSS measurements" on.
2. App *GnssLogger* (Google): enable Raw measurements, Navigation messages, Fix; log to file.
3. ≥ 30 min outdoors, open sky. Phone clock must be within the OSNMA time-sync bound (TS = 30 s is used;
   keep automatic network time on).
4. Copy the `.txt` to `data/raw/gnss/` and run `--gnsslogger data/raw/gnss/<file>.txt`; if parsing fails
   or nothing authenticates, retry with `--chipset mediatek`.

## What OSNMA proves and does not prove
OSNMA authenticates the Galileo **navigation message** (ephemeris, clock, status: ADKD0/12, timing ADKD4)
with TESLA keys anchored in a public key. It does not authenticate the receiver's measured ranges, so a
meaconing/relay attacker can still shift a position; it raises the bar against forged-signal spoofing.
