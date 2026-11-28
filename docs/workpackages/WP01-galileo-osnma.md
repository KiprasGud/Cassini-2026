# WP01 — Galileo OSNMA (mandatory Galileo use — top priority)

**Context.** Crews driving generators to masts near the Kaliningrad/Belarus borders must not be dispatched on
spoofed GNSS positions. Galileo OSNMA (Open Service Navigation Message Authentication, operational since
24 July 2025) authenticates navigation data. Today the app shows "AUTHENTICATED (simulated)" — this WP makes
it real. CASSINI requires real use of Galileo/Copernicus, so this is the most important WP for winning.

**You own:** `osnma/**` (incl. `osnma/run_osnma.py`; `osnma/OSNMA/` is the gitignored OSNMAlib clone),
`data/raw/gnss/**`, `tests/test_osnma.py`, `tests/fixtures/wp01/**`, `docs/OSNMA.md`, `docs/handoff/WP01.md`.
**Read only:** `config.py`, `docs/CONTRACTS.md` (C01).

**Background facts.** OSNMAlib (github.com/Algafix/OSNMA, EUPL) reads Android GnssLogger logs
(`AndroidGNSSLog(path, gnss_chipset='broadcom'|'mediatek')`), SBF, UBX and live Galmon. Its `custom_run/`
folder ships the official Merkle tree and public keys; **public key ID 2 is valid from 2025-12-10**. It writes
`logs_*/status_log.json` (list of per-subframe dicts with `metadata.GST_subframe`, `metadata.OSNMAlib_status`,
`authenticated_nav_data.ADKD0` keyed by satellite). The existing `osnma/run_osnma.py` wraps this but has
**never been executed**.

## M1 (Sat 20:00)
1. `pip install -r osnma/OSNMA/requirements.txt` (first run clones it). Run `python osnma/run_osnma.py --sample`;
   fix the wrapper until `data/processed/osnma_status.json` shows `authenticated: true` (C01 keys).
2. Phone recording: Android, Developer options → "Force full GNSS measurements"; GnssLogger with Raw +
   Navigation messages; ≥ 30 min outdoors, open sky. Save to `data/raw/gnss/`. Run
   `--gnsslogger <file>` (try `--chipset mediatek` if Broadcom parsing fails). If it cannot authenticate,
   document why in `docs/OSNMA.md` and keep the `--sample` result (still a real verification).
3. `tests/test_osnma.py`: unit-test `summarise()` on a tiny fake `status_log.json` fixture (no network).

## M2 (Tue 12:00)
- `data/processed/osnma_track.geojson` (C01): per-epoch position from the GnssLogger `Fix` lines with the
  OSNMA status of that time; a `--spoof-replay` option that offsets positions after minute N and marks them
  `FAILED` — **clearly flagged `"simulated": true`** — for the demo.
- `docs/OSNMA.md`: what OSNMA proves and does not prove (it authenticates navigation data, not the
  receiver's measured ranges), time-sync requirement (TS = 30 s), TTFAF achieved.

## M3 — live mode from Galmon (`live_galmon_run`) writing the status file every 30 s.

**Acceptance:** `osnma_status.json` produced by a real OSNMAlib run; tests pass; hand-off note tells WP00 the
exact command and the expected output.
