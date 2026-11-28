# 3-Minute Pitch + Live Demo Script

Slide-by-slide outline with number sources: `pitch/OUTLINE.md`. External facts: `docs/RESEARCH.md` (F-IDs).
Model numbers: `web/data/meta.json` keys in brackets (model output, INFERRED).
Speakers: **TODO (team)** — assign names to "Business lead", "Demo driver", "GNSS / hardware".

| Time | Who | Say / Show |
|---|---|---|
| 0:00–0:25 | Business lead | "On 22 August this year a storm left about 268,000 customers in Lithuania without power [F01]. Around 800 of the country's ~6,000 mobile base stations went out of service [F03]. Their backup batteries last 2 to 12 hours [F04]. When power fails and batteries die, people **lose mobile signal** — and with it, the ability to call **112**. Today nobody can forecast **before the storm** which high-risk villages will go silent next so we can prevent it." |
| 0:25–0:40 | Business lead | "Each operator sees only its own towers, ESO only its lines — an RRT representative confirmed here today that zero cross-operator visibility exists due to commercial secrecy [mentor conversation, 28 Nov 2026]. Yet a phone can call 112 through another operator's mast [F12], so a village goes silent only when **every** mast covering it dies. That is why we built **112 Blackout Forecaster**." |
| 0:40–1:30 | Demo driver | Open `web/index.html` → **▶ Story mode**. `T+0 → T+6 → T+16 h`: "Here is **112 Blackout Forecaster** on Varėna district. Before the storm hits, it syncs forest density, Copernicus DEM terrain, GHSL population density, and real Copernicus ERA5 storm wind and soil moisture — with 2–12 h battery times **simulated** — to flag high-risk villages early." Villages turn amber → red; peak `1,089` people expected without 112 at `T+16 h` in Varėna [`peak_people_without_112.no_plan`] — "a model estimate". Toggle **Sentinel-1 change** and **Blocked roads**: "Sentinel-1 is our post-event update, from the 27 August image. At 20 m (terrain-corrected RTC, 15/21/27 Aug), Sentinel-1 shows a forest damage signal (forest VV drops 19:1 over rises at 3 dB; about 2:1 after removing the S1D/S1C calibration bias, 7:1 at 4 dB) but confirms no road closure inside the district [`provenance.road_blockage`]." |
| 1:30–2:00 | GNSS / hardware | **OSNMA** + **EWSS**: "Near Belarus, GNSS spoofing is a real risk. **Galileo OSNMA** verifies every rescue team's **true real-time location** so dispatchers can immediately assign their next mission the moment they finish one [mentor conversation, 28 Nov 2026]. What is real: we ran OSNMAlib on a real Galileo recording — OSNMAlib's own Septentrio sample, not a crew device — and authenticated 11 satellites in 90 seconds [`osnma`]. For the demo that result is applied to every crew; C2's spoofing alert is **simulated**, and its masts are not counted in the plan." Click a red village → LT/EN warning + CAMF hex (e.g. `4fc06ea1670122cd0691322530192400`): "For people in specific high-risk areas — including villages we cannot reach in time — we generate targeted severity-coded alerts (such as **Code Yellow** or **Code Red** based on risk level): *'Code Red: high chance your area loses electricity and 112 in 9 hours — closest help point is here'*, and we are extending this to include estimated crew arrival time, such as 3.5 hours. Each alert is also encoded as a 122-bit message following the Galileo EWSS CAMF Issue 1.2 field layout — a structured draft targeting that area once EWSS is operational [F10]; for now the broadcast is **simulated**." |
| 2:00–2:40 | Business lead | "Story mode switches the generator plan on: 24 masts get generators to prevent blackouts before batteries die. With refuelling, 20 % generator failures and crews leaving two hours in, the peak falls from 1,089 to **88** people, and about 16,500 people-hours of 112 access are saved [`peak_people_without_112`, `people_hours_avoided_0_36`]. Without refuelling most of that is lost. Better yet, **112 Blackout Forecaster** lets mobile operators and ESO **upgrade high-risk zones in advance** before the next storm — directly guiding their mid-2028 resilience mandate [F06] and cutting ESO's >72 h compensations [F08], which RRT confirmed today is relevant for **both mobile operators and ESO** [mentor conversation, 28 Nov 2026]. We offer **Resilience Audits** and a live **Storm-Ops licence** — pricing still to be validated — with optional village power-loss sensors as a future efficiency upgrade." |
| 2:40–3:00 | Business lead | "Copernicus forecasts where the grid breaks before the storm; Galileo checks crew positions and prepares satellite warnings. Pilot ask: one municipality, RRT open coverage data, and RRT-facilitated operator mast data inside a neutral environment. Lithuania first, then Latvia and Estonia, hit by the same storm [F16]." |

## Demo Rules
- Say **simulated** out loud for: 2–12 h batteries, C2 spoofing alert, the crew
  track on the map (sample OSNMA status replayed on a demo route), EWSS alerts, CAMF encoding (draft) and broadcast, any node shown.
- CAMF wording: say "122-bit CAMF-structured draft". Never say "CAMF-compliant", "bit-exact" or "sent via
  Galileo".
- Headline = "1,089 → 88 with refuelling, 20 % generator failures, T+2 h departure". The ideal-case numbers
  (e.g. a plan peak of 1 in `plan_range`) may only be said if labelled **ideal**.
- Keep `web/report.html` open in a second tab as a backup, plus `python -m http.server 8000 --directory web`
  in case venue Wi-Fi drops.

## Hard Judge Questions & Concise Answers
- *"1,089 → 88 looks too good."* — "It already includes refuelling, 20 % generator failures, a 2 h departure,
  ×1.5 travel time and drops the crew with a failed OSNMA check [`plan_assumptions`]. Across WP06's variants the
  plan peak ranges from 0 to 1,000 [`plan_range`]; refuelling is the deciding factor (`docs/VALIDATION.md`).
  All model output, not yet checked against observed outages."
- *"Who is missing from your count?"* — "2,651 people in 98 villages have no mapped mast within 5 km. We don't
  know their coverage, so we don't count them [`people_without_mapped_coverage`]. RRT open coverage data
  [mentor conversation, 28 Nov 2026] and operator data fix that."
- *"Is the weather real?"* — "Yes: Copernicus ERA5 hourly gusts, 23–24.5 m/s across the district, and ERA5-Land
  soil moisture [`provenance.wind`, `provenance.soil`]. Onset 09:00 UTC on 22 Aug from ERA5; the LHMT Varėna
  station agrees within an hour [`provenance.storm_onset`]. The risk model is recalibrated on that wind."
- *"Is it really cross-operator?"* — "The model is; the data isn't yet. All 91 OSM masts have operator
  'unknown' until we import OpenCelliD or get operator data via RRT."
- *"Is the OSNMA real?"* — "The cryptographic check is real, on a real Galileo recording bundled with OSNMAlib
  (12 Dec 2025, 11 satellites, first authenticated fix after 90 s). It is not from a crew device; in the demo
  that result is applied to all crews until we process a phone GnssLogger log. OSNMA Initial Service has been
  declared since 24 July 2025 [F09]."
- *"EWSS isn't operational — vapourware?"* — "Forecast and dispatch deliver value today without EWSS. Each
  alert is also encoded as a 122-bit message following the field layout of the published Galileo EWSS Common
  Alert Message Format (CAMF Issue 1.2, March 2026 [F11]). This is a structured draft: the provider ID and
  library version are placeholders, and there is no official test message to check it against. Lithuanian
  free text cannot be encoded, only instruction codes. EWSS is not operational, so the broadcast is
  simulated [F10]."
- *"Is the Teltonika node live?"* — "Node server and simulator are built and tested; Teltonika integration is
  documented, the hardware test is pending. The pipeline can use a live node on battery to set the battery time
  of the masts above it, but no live node fed this run."
- *"Why would operators share mast data?"* — "An RRT representative confirmed here today that operators are
  reluctant to share directly due to commercial secrecy, but the prognosis benefits operators, ESO, and citizens
  [mentor conversation, 28 Nov 2026]. Hosting the data inside a neutral RRT/PAGD environment — backed by
  mid-2028 resilience requirements [F06] and fewer wasted generator trips — solves the trust barrier."
- *"Isn't grid/mast location data sensitive?"* — "The demo uses only public OSM data. In the pilot, operator
  and ESO asset data stays inside the authority's environment; public outputs are village-level."
- *"Who pays?"* — "Municipalities, civil-protection authorities (PAGD/RRT), and mobile operators facing
  mid-2028 resilience obligations [F06] and ESO outage-compensation penalties [F08] — see `docs/BUSINESS.md`
  for the resilience-audit, Storm-Ops licence, and village-kit tiers."
- *"Why not just cell broadcast?"* — "Cell broadcast requires a working mobile mast; once a mast's backup
  battery dies, Galileo EWSS is the channel that can still reach phones directly."
