# 3-Minute Pitch + Live Demo Script

Slide-by-slide outline with number sources: `pitch/OUTLINE.md`. External facts: `docs/RESEARCH.md` (F-IDs).
Model numbers: `web/data/meta.json` and `docs/VALIDATION.md` (model output, INFERRED).
Speakers: **TODO (team)** — assign names to "Business lead", "Demo driver", "GNSS / hardware".

| Time | Who | Say / Show |
|---|---|---|
| 0:00–0:25 | Business lead | "On 22 August this year a storm left about 268,000 customers in Lithuania without power [F01]. Around 800 of the country's ~6,000 mobile base stations went out of service [F03]. Their backup batteries last 2 to 12 hours [F04]. When they die, rural residents cannot call **112**. Today nobody can tell a crisis team **which village goes silent next**." |
| 0:25–0:40 | Business lead | "Each operator sees only its own towers, ESO only its lines. A phone can call 112 through another operator's mast [F12], so a village goes silent only when **every** mast covering it is down. We built that combined view." |
| 0:40–1:30 | Demo driver | Open `web/index.html` → **▶ Story mode**. `T+0 → T+6 → T+14 h`: villages turn amber → red; peak `1,235` people expected without 112 at `T+14 h` in Varėna [meta.json] — "a model estimate". Toggle **Sentinel-1 change** and **Blocked roads**: "Copernicus Sentinel-1 images from 21 and 27 August suggest 86 forest-road segments are blocked; the crew router avoids them." |
| 1:30–2:00 | GNSS / hardware | **Dispatch plan** + **OSNMA**: "Crews leave from 8 fire stations. Near the Belarus border GNSS spoofing is a real risk, so each crew position carries a Galileo OSNMA trust flag. In this demo the crew flags are **simulated** — C2 shows a scripted spoofing alert. What is real: we ran OSNMAlib on a real Galileo recording — OSNMAlib's own Septentrio sample, not a crew device — and authenticated 11 satellites." Click a red village → LT/EN warning: "formatted for Galileo EWSS, which is still under development [F10]; delivery here is simulated." *(Optional, only if a node is running: `node.sim` shows a node flip from mains to battery — say "simulated node; Teltonika hardware test pending".)* |
| 2:00–2:40 | Business lead | "Story mode switches the generator plan on. The screen shows the ideal case — generators that never run dry. Our own audit is stricter: with refuelling, the peak falls from about 1,200 to **about 100** people, roughly 18,000 people-hours of 112 access saved; without refuelling, tanks run dry at the peak [VALIDATION.md]. Operators must be able to keep communications running by mid-2028 [F06]; ESO pays compensation automatically after 72 hours [F08]. We offer resilience audits, a Storm-Ops licence and village kits — pricing still to be validated." |
| 2:40–3:00 | Business lead | "Copernicus shows where the grid breaks; Galileo checks crew positions and prepares satellite warnings. Pilot ask: one municipality and RRT-facilitated operator mast data. Lithuania first, then Latvia and Estonia, hit by the same storm [F16]." |

## Demo Rules
- Say **simulated** out loud for: uniform 28 m/s wind, 2–12 h batteries, crew OSNMA flags (incl. C2 spoof),
  EWSS alerts and delivery, any node shown.
- Never present "1,235 → 15" alone (WP06: it assumes infinite fuel, no failures, mobilising at T+1 h).
  Headline = "~1,200 → ~100 with refuelling (range 15–600)".
- Keep `web/report.html` open in a second tab as a backup, plus `python -m http.server 8000 --directory web`
  in case venue Wi-Fi drops.

## Hard Judge Questions & Concise Answers
- *"1,235 → 15 looks too good."* — "Agreed, that is the ideal case. WP06 re-ran it with realistic assumptions:
  with a refuel round, 2 h mobilisation, slower roads and 20 % generator failures the peak is about 100
  (range 15–600 across variants). With 12 h tanks and no refuel it stays near 1,050. All model output, not
  yet checked against observed outages." (`docs/VALIDATION.md`)
- *"Is the wind real?"* — "Not yet: a uniform 28 m/s placeholder. ERA5 loaders are built and waiting for a CDS
  download; storm onset is estimated from LHMT station gusts."
- *"Is it really cross-operator?"* — "The model is; the data isn't yet. All 126 OSM masts have operator
  'unknown' until we import OpenCelliD or get operator data via RRT."
- *"Is the OSNMA real?"* — "The cryptographic check is real, on a real Galileo recording bundled with OSNMAlib
  (12 Dec 2025, 11 satellites, first authenticated fix after 90 s). It is not from a crew device; crew flags in
  the demo are simulated until we process a phone GnssLogger log. OSNMA Initial Service has been declared since
  24 July 2025 [F09]."
- *"EWSS isn't operational — vapourware?"* — "Forecast and dispatch deliver value today without EWSS. The
  warning text is in CAMF-like fields; a CAMF-structured message draft is in progress, against CAMF v1.2
  [F11]. Delivery is simulated until EUSPA launches the service [F10]."
- *"Is the Teltonika node live?"* — "Node server and simulator are built and tested; Teltonika integration is
  documented, the hardware test is pending. Node data is not yet used by the forecast."
- *"Why would operators share mast data?"* — "Mid-2028 resilience requirements [F06] and fewer wasted generator
  trips; the data can stay inside an RRT/PAGD environment." (Hypothesis — confirm with RRT mentor, RESEARCH Q2/Q3.)
- *"Isn't grid/mast location data sensitive?"* — "The demo uses only public OSM data. In the pilot, operator
  and ESO asset data stays inside the authority's environment; public outputs are village-level."
