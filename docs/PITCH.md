# 3-Minute Pitch + Live Demo Script

Slide-by-slide outline with number sources: `pitch/OUTLINE.md`. External facts: `docs/RESEARCH.md` (F-IDs).
Model numbers: `web/data/meta.json` keys in brackets (model output, INFERRED).
Speakers: **TODO (team)** — assign names to "Business lead", "Demo driver", "GNSS / hardware".

| Time | Who | Say / Show |
|---|---|---|
| 0:00–0:25 | Business lead | "On 22 August this year a storm left about 268,000 customers in Lithuania without power [F01]. Around 800 of the country's ~6,000 mobile base stations went out of service [F03]. Their backup batteries last 2 to 12 hours [F04]. When power fails and batteries die, people **lose mobile signal** — and with it, the ability to call **112**. Today nobody can forecast **before the storm** which high-risk villages will go silent next so we can prevent it." |
| 0:25–0:40 | Business lead | "Each operator sees only its own towers, ESO only its lines — an RRT representative confirmed here today that zero cross-operator visibility exists due to commercial secrecy [mentor conversation, 28 Nov 2026]. Yet a phone can call 112 through another operator's mast [F12], so a village goes silent only when **every** mast covering it dies. That is why we built **112 Blackout Forecaster**." |
| 0:40–1:30 | Demo driver | Open `http://127.0.0.1:8765/index.html#src=storm&present=1` (`python serve.py`) and press **S** for story mode. `T+0 → T+6 → T+16 h`: "Here is **112 Blackout Forecaster** on Varėna district. Before the storm hits, it combines ESO 10 kV power lines, forest cover, Copernicus DEM terrain, GHSL population density, and real Copernicus ERA5 storm wind and soil moisture — with 2–12 h battery times **simulated** — to flag high-risk villages early." Villages turn amber → red; peak `1,582` people expected without 112 at `T+16 h` in Varėna [`peak_people_without_112.no_plan`] — "a model estimate". Close the caption (✕), then press **2** (the "Why" view): "Roads likely to be blocked by fallen trees are forecast from forest and ERA5 gusts. Sentinel-1 is our post-event check, from the 27 August image: it shows a forest damage signal, but confirms no road closure on rural roads inside the district [`provenance.road_blockage`, `provenance.road_blockage_s1`]." |
| 1:30–2:00 | GNSS / hardware | **OSNMA** + **EWSS**: "Near Belarus, GNSS spoofing is a real risk. **Galileo OSNMA** is how we will verify each rescue team's **real location**, so dispatchers can assign their next mission the moment they finish one [mentor conversation, 28 Nov 2026]. What is real: we ran OSNMAlib on a real Galileo recording — OSNMAlib's own Septentrio sample, not a crew device — and authenticated 11 satellites in 90 seconds [`osnma`]. For the demo that result is applied to every crew; C2's spoofing alert is **simulated**, and its masts are not counted in the plan." Press **1**, then click **Perloja** on the map → LT/EN warning + CAMF hex (Perloja: `4fc06f203b0122cd1b915ca5301da400`): "For people in specific high-risk areas, we generate severity-coded alerts: **Code Red** when the chance of losing 112 within 12 hours is 50 % or more, **Code Yellow** when it is lower. In this storm every alerted village can be reached, so each alert gives the **estimated arrival time** of help; for a village we could not reach, the alert would name the **closest help point** instead. Each alert is also encoded as a 122-bit message following the Galileo EWSS CAMF Issue 1.2 field layout — a structured draft targeting that area once EWSS is operational [F10]; for now the broadcast is **simulated**." |
| 2:00–2:40 | Business lead | "Story mode switches the generator plan on: 25 masts get generators to prevent blackouts before batteries die. With refuelling, 20 % generator failures and crews leaving two hours in, the peak falls from 1,582 to **263** people, and about 25,700 people-hours of 112 access are saved [`peak_people_without_112`, `people_hours_avoided_0_36`]. Refuelling is what makes the plan hold. Better yet, **112 Blackout Forecaster** lets mobile operators and ESO **upgrade high-risk zones in advance** before the next storm — directly guiding their mid-2028 resilience mandate [F06] and cutting ESO's >72 h compensations [F08], which RRT confirmed today is relevant for **both mobile operators and ESO** [mentor conversation, 28 Nov 2026]. We offer **Resilience Audits** and a live **Storm-Ops licence** — pricing still to be validated — with optional village power-loss sensors as a future efficiency upgrade." |
| 2:40–3:00 | Business lead | "Copernicus forecasts where the grid breaks before the storm; Galileo checks crew positions and prepares satellite warnings. Pilot ask: one municipality, RRT open coverage data, and RRT-facilitated operator mast data inside a neutral environment. The same model already runs for all 60 Lithuanian municipalities; next are Latvia and Estonia, hit by the same storm [F16]." |

## Demo Rules
- Keys on the demo screen: **S** story, **1** who loses signal, **2** why, **3** crews, **4** Lithuania, **C** crew replay,
  **F** leave presentation view.
- Before you start: browser zoom 100 %, press **F11** (full screen). Backup if the Perloja click misses:
  `http://127.0.0.1:8765/index.html#src=storm&present=1&h=16&v=V029` opens it directly.
- Say **simulated** out loud for: 2–12 h batteries, C2 spoofing alert, the crew
  track on the map (sample OSNMA status replayed on a demo route), EWSS alerts, CAMF encoding (draft) and broadcast, any node shown.
- CAMF wording: say "122-bit CAMF-structured draft". Never say "CAMF-compliant", "bit-exact" or "sent via
  Galileo".
- Headline = "1,582 → 263 with refuelling, 20 % generator failures, T+2 h departure". Always call the numbers model estimates.
- Run `python serve.py` on the presenting computer and keep `http://127.0.0.1:8765/report.html` open in a second tab
  as a backup. Always open the map with `#src=storm`: without it a computer with a live forecast opens the forecast,
  where story mode and the tour do not run. Map tiles need internet.

## Hard Judge Questions & Concise Answers
- *"1,582 → 263 looks too good."* — "It already includes refuelling, 20 % generator failures, a 2 h departure,
  ×1.5 travel time and drops the crew with a failed OSNMA check [`plan_assumptions`]. Across the 300 runs the plan
  peak is 0 to 838 (10th to 90th percentile), and without the plan 11 to 3,778 [`headline_intervals`]; these hold the
  model settings fixed. All model output, not yet checked against observed outages."
- *"Who is missing from your count?"* — "A lot, and we show it: 7,043 people in 207 villages, about a third of the
  district, have no mapped mast that reaches them. We don't know their coverage, so we don't count them
  [`people_without_mapped_coverage`, `baseline_no_coverage_villages`]. RRT open coverage data [mentor
  conversation, 28 Nov 2026] and operator data fix that."
- *"Is the weather real?"* — "Yes: Copernicus ERA5 hourly gusts, 23–24.5 m/s across the district, and ERA5-Land
  soil moisture [`provenance.wind`, `provenance.soil`]. Onset 09:00 UTC on 22 Aug from ERA5; the LHMT Varėna
  station agrees within an hour [`provenance.storm_onset`]. The risk model is recalibrated on that wind."
- *"Is it really cross-operator?"* — "The model is; the data isn't yet. All 91 OSM masts we model have operator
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
- *"Isn't grid/mast location data sensitive?"* — "The demo uses public OSM data and ESO grid data published with ESO's permission. In the pilot, operator
  and ESO asset data stays inside the authority's environment; public outputs are village-level."
- *"Who pays?"* — "Municipalities, civil-protection authorities (PAGD/RRT), and mobile operators facing
  mid-2028 resilience obligations [F06] and ESO outage-compensation penalties [F08] — see `docs/BUSINESS.md`
  for the resilience-audit, Storm-Ops licence, and village-kit tiers."
- *"Why not just cell broadcast?"* — "Cell broadcast requires a working mobile mast; once a mast's backup
  battery dies, Galileo EWSS is the channel that can still reach phones directly."
