# 3-minute pitch + live demo

| Time | Who | Say / show |
|---|---|---|
| 0:00–0:25 | Business lead | "22 August 2026. 268,000 customers without power. 800 mobile masts on batteries that last 2 to 12 hours. When they die, you cannot call 112. Today nobody in Lithuania can tell you **which village goes silent next**." |
| 0:25–0:40 | | "Each operator sees its own masts, ESO sees its lines. A 112 call works on *any* network — so what matters is when **all** masts over a village die. That cross-operator view does not exist. We built it." |
| 0:40–1:35 | Demo driver | Open the map at T+0 → press ▶. Villages turn amber → red as batteries run out. Stop at ~T+8 h: "X people expected without 112." Click the top village in the ranked list → popup: population, masts covering it, P(no 112), median time. Toggle **Sentinel-1 change** and **Blocked roads**: "Sentinel-1 radar from 21 and 27 August shows where forest came down — these roads are out." |
| 1:35–2:05 | GNSS person | Dispatch table: crews from fire stations, arrival vs battery deadline. Point to crew C2 in amber: "Its position failed **Galileo OSNMA** authentication — near the Belarus border spoofing is daily. We don't send a generator to a fake location." (C2 is a scripted demo case; C1's check is real OSNMA on our own recording.) Click a red village → **EWSS** warning in Lithuanian: "Galileo broadcasts this from space — it works when the masts are dead. EWSS isn't live yet; the message is simulated in its format." |
| 2:05–2:40 | Business lead | "Operators must meet RRT's 2028 resilience target and are spending €39 M. ESO pays automatic compensation after 72 h. We sell resilience audits now, a storm-ops platform for PAGD and municipalities next, and village resilience kits with Teltonika. Pilot ask: one municipality and RRT-facilitated mast data." |
| 2:40–3:00 | | "Copernicus tells us where the grid breaks, Galileo makes sure help reaches the right place and the warning reaches people without signal. Lithuania first — the same storm chain hits Latvia, Estonia, Finland and Poland." Team slide. |

## Rules for the demo
- Always say "simulated" for battery values, crew C2's spoofing and the EWSS delivery. The provenance table in
  the app backs you up.
- Have the backup video ready; if the Wi-Fi fails the map still runs from `python -m http.server` locally, but
  basemap tiles need internet — take screenshots too.

## Hard questions (short answers)
- *Operators already know their batteries?* — Each knows only its own network. The state needs the combined
  picture mapped to people and crews. Operator data makes us more accurate; it is the pilot ask.
- *Where are the masts from?* — OpenCelliD crowdsourced cells clustered into sites (or labelled synthetic).
- *Sentinel-1 is every few days — too slow?* — The forecast runs before the storm from exposure and wind;
  radar confirms damage afterwards and reroutes crews.
- *EWSS isn't operational — vapourware?* — It's a module; the product works without it today and plugs in when
  EWSS starts service.
- *Security sensitivity?* — Public outputs are village-level; exact asset layers stay inside the authority's deployment.
