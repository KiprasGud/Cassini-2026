# Pitch outline — 3 minutes, 7 slides

Every number on a slide is traced in the "Source" column: **F-ID** = row in `docs/RESEARCH.md` (with URL);
**meta** = `web/data/meta.json` key; **VAL** = `docs/VALIDATION.md` (WP06 audit, branch `wp/06-calibration`
until merged). meta/VAL numbers are model output (INFERRED) and must be said as "our model estimates".
Spoken script: `docs/PITCH.md`. Speakers: **TODO (team)**.

| # | Time | Slide title | On the slide | Numbers → source |
|---|---|---|---|---|
| 1 | 0:00–0:25 | **When the mast dies, 112 dies** | Photo/map of storm damage (own screenshot, no copyrighted press photos); three numbers | ~268,000 customers without power → F01 · ~800 of ~6,000 base stations out of service → F03 · batteries 2–12 h → F04 · date 22 Aug 2026 → F01 |
| 2 | 0:25–0:40 | **Nobody sees the whole chain** | Diagram: storm → forest line → feeder → mast battery → village 112 (operator / ESO / municipality each see one box) | phone can use another operator's mast for emergency calls → F12 (no other numbers) |
| 3 | 0:40–1:30 | **Live demo: who goes silent next** | Switch to `web/index.html`, Story mode | 324 settlements, 126 masts, 19,824 people → meta `villages`, `masts`, `people_in_area_model` · 300 simulations → meta `simulations` · peak 1,235 at T+14 h → meta `expected_people_without_112[14]` · Sentinel-1 21 & 27 Aug → meta `s1_images.dates` · 86 blocked road segments → meta `provenance.road_blockage.detail` |
| 4 | 1:30–2:00 | **Copernicus + Galileo** | Two columns. Copernicus: Sentinel-1, DEM, GHSL (REAL). Galileo: OSNMA crew trust, EWSS warning. Status chips: REAL / INFERRED / SIMULATED | 8 crews / fire stations → meta `crews` · OSNMA: 11 satellites, 155 subframes, 90 s on OSNMAlib's bundled 2025-12-12 Septentrio recording (real signal, not a crew device) → `docs/OSNMA.md` (branch `wp/01-osnma`) · crew flags SIMULATED → meta `crews[].osnma` · OSNMA Initial Service 24 Jul 2025 → F09 · EWSS under development → F10 · CAMF v1.2 → F11 |
| 5 | 2:00–2:25 | **What a plan is worth (honestly)** | Bar: no plan vs plan with refuelling; small print "model output, not validated" | ~1,200 (range 870–1,800) → VAL §1 · ~100 with refuelling (range 15–600) → VAL §1 · ~18,000 people-hours avoided → VAL §2 "Realistic + refuel" (18,104) · ~1,050 without refuel → VAL §2 (1,048) · 24 generators / 8 crews → VAL §1. **Do not show 15 alone** (meta `peak_people_without_112.plan` is the infinite-fuel case). |
| 6 | 2:25–2:40 | **Who pays** | Buyers: PAGD/municipalities, operators, ESO, RRT. Products: audit, Storm-Ops licence, Village Kit — labelled "pricing hypotheses" | 60 municipalities → F15 · RRT mid-2028 requirement → F06 · ESO 72 h compensation, €6 m forecast → F08 · funding: EEA civil protection €54 m → F14, ESA BIC €50k → F13. No prices. |
| 7 | 2:40–3:00 | **Pilot ask** | One municipality + RRT-facilitated operator mast/battery data. Roadmap: Lithuania → Latvia, Estonia. Team names + roles. Repo URL | Latvia & Estonia hit by the same storm → F16 · Team → **TODO (team)** |

## Backup slides (not timed)
- B1 — What is real / simulated: table copied from `docs/SUBMISSION.md` (source: meta `provenance`).
- B2 — WP06 range table (VAL §2).
- B3 — Security: "demo uses only public OSM data; in the pilot, operator and ESO asset data stays inside the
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
