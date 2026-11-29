# Pitch outline — 3 minutes, 7 slides

Every number on a slide is traced in the "Source" column: **F-ID** = row in `docs/RESEARCH.md` (with URL);
**meta** = `web/data/meta.json` key (pipeline output on the integrated model, commit 9e0d083). meta numbers are
model output (INFERRED) and must be said as "our model estimates". Spoken script: `docs/PITCH.md`.
Speakers: **TODO (team)**.

| # | Time | Slide title | On the slide | Numbers → source |
|---|---|---|---|---|
| 1 | 0:00–0:25 | **When signal dies, 112 dies** | Photo/map of storm damage (own screenshot, no copyrighted press photos); clear 3-step chain (grid fails → mobile signal dies → cannot call 112) + three numbers | ~268,000 customers without power → F01 · ~800 of ~6,000 base stations out of service → F03 · batteries 2–12 h → F04 · date 22 Aug 2026 → F01 |
| 2 | 0:25–0:40 | **Nobody sees the whole chain — 112 Blackout Forecaster** | Diagram: forest density + population density + terrain + weather → power line → mast battery → mobile signal lost → **no 112** (operator / ESO / municipality each see one box); callout: RRT confirmed zero cross-operator visibility due to commercial secrecy | phone can use another operator's mast for emergency calls → F12 · no cross-operator visibility today due to commercial secrecy; pre-storm prognosis praised → mentor conversation, RRT, 28 Nov 2026 (`docs/RESEARCH.md` §4) |
| 3 | 0:40–1:30 | **Live demo: 112 Blackout Forecaster — who goes silent next** | Switch to `index.html#src=storm`, ⋯ → Story mode — show synced layers (ESO power lines, forest, DEM terrain, GHSL population density, ERA5 wind/soil, grid, masts) pinpointing high-risk villages *before* the storm to prevent blackouts | 324 settlements, 39 masts in the district (91 modelled, including neighbours), 19,824 people → meta `villages`, `masts`, `masts_modelled`, `people_in_area_model` · 300 simulations → meta `simulations` · peak 1,582 at T+16 h → meta `peak_people_without_112.no_plan`, `expected_people_without_112[16]` · onset 22 Aug 09:00 UTC (ERA5, REAL; LHMT agrees) → meta `provenance.storm_onset` · ERA5 gusts 23.4–24.5 m/s + ERA5-Land soil (REAL) → meta `provenance.wind` · Sentinel-1 15, 21 & 27 Aug (20 m RTC) → meta `s1_images.dates` · Sentinel-1 = post-event update: forest damage signal (drops 19:1 over rises, ~2:1 bias-corrected, 7:1 at 4 dB) but 0 rural road closures inside the district at 20 m → meta `provenance.road_blockage_s1`, `docs/S1_VALIDATION.md` §1, §4 · small print: 7,043 people in 207 villages with no mapped mast not counted → meta `people_without_mapped_coverage`, `baseline_no_coverage_villages` |
| 4 | 1:30–2:00 | **Copernicus + Galileo** | Two columns. Copernicus: ERA5, DEM, GHSL, Sentinel-1 (REAL). Galileo: OSNMA crew trust (true real-time crew locations so dispatchers immediately assign the next mission once one finishes), targeted EWSS area warnings (Code Yellow / Code Red severity, closest help point, planned crew ETA). Status chips: REAL / PARTIAL / INFERRED / SIMULATED | 21 crews with jobs, 16 fire stations → `web/data/routes.geojson`, meta `provenance.depots` · OSNMA: 11 satellites, 155 subframes, 90 s on OSNMAlib's bundled 2025-12-12 Septentrio recording (real signal, not a crew device) → meta `osnma`, `provenance.osnma` (PARTIAL) · C2 spoofing alert SIMULATED → meta `provenance.osnma_spoof_demo` · crew track on map = sample status replayed on a demo route (SIMULATED) → `web/data/osnma_track.geojson` · OSNMA dispatch/rerouting value → mentor conversation, RRT, 28 Nov 2026 (`docs/RESEARCH.md` §4) · OSNMA Initial Service 24 Jul 2025 → F09 · EWSS under development → F10 · CAMF Issue 1.2 → F11 · 29 alerts, each with a 122-bit CAMF-structured draft (`camf_hex`, e.g. `4fc06f203b0122cd1b915ca5301da400`; placeholders for provider ID and library version; broadcast SIMULATED) → meta `provenance.ewss_alerts`, `provenance.ewss_camf`, `web/data/alerts.json` · never "CAMF-compliant", "bit-exact" or "sent via Galileo" |
| 5 | 2:00–2:25 | **Preventing blackouts: before & during a storm** | Bar: no plan 1,582 vs plan 263; assumptions listed under the bar; callout: 112 Blackout Forecaster lets operators/ESO upgrade high-risk zones in advance + live rescue dispatch during storms; small print "model output, not validated" | 1,582 → 263 → meta `peak_people_without_112` · assumptions (refuel, 20 % failure, T+2 h, travel ×1.5, OSNMA-failed crew excluded) → meta `plan_assumptions` · 25 masts served → meta `provenance.dispatch_effect` · plan peak 0–838 across runs (P10–P90) → meta `headline_intervals` · 25,736 people-hours avoided → meta `people_hours_avoided_0_36` · 1,467 people kept connected → meta `people_kept_connected`. |
| 6 | 2:25–2:40 | **Who pays** | Buyers: PAGD/municipalities, mobile operators, ESO, RRT (RRT mentor confirmed relevance for both ESO and operators). Products: Resilience Audit, Storm-Ops licence — labelled "pricing hypotheses" (village power-loss sensors as future efficiency add-on) | 60 municipalities → F15 · RRT mid-2028 requirement → F06 · ESO 72 h compensation, €6 m forecast → F08 · relevance to ESO & operators → mentor conversation, RRT, 28 Nov 2026 (`docs/RESEARCH.md` §4) · funding: EEA civil protection €54 m → F14, ESA BIC €50k → F13. No prices. |
| 7 | 2:40–3:00 | **Pilot ask** | One municipality + RRT open coverage data + RRT-facilitated operator mast/battery data (inside authority environment). Roadmap: Lithuania → Latvia, Estonia. Team names + roles. Repo URL | RRT open coverage data available → mentor conversation, RRT, 28 Nov 2026 (`docs/RESEARCH.md` §4) · Latvia & Estonia hit by the same storm → F16 · Team → **TODO (team)** |

## Backup slides (not timed)
- B1 — What is real / simulated: table copied from `docs/SUBMISSION.md` (source: meta `provenance`).
- B2 — WP06 range table (`docs/VALIDATION.md` §2; note it was run on the earlier 126-mast model).
- B3 — Security: "demo uses public OSM data and ESO grid data published with ESO's permission; in the pilot, operator and ESO asset data stays inside the
  authority's environment; public outputs are village-level."
- B4 — Village Resilience Node: server + simulator built, Teltonika integration documented, hardware test
  pending (`docs/NODE.md`).

## 3-minute backup video script (record Sunday morning with WP09)
Same order as slides 1–7; screen recording of Story mode for slides 3–5. Voice-over = `docs/PITCH.md` text.
Say "simulated" over every simulated layer. Target length 2:50. File goes to `pitch/` only if < 25 MB,
otherwise upload and link (TODO team).

## Rehearsal log (TODO team)
| Run | Time | Over/under | Fixes |
|---|---|---|---|
| 1 | | | |
| 2 | | | |
| 3 | | | |
