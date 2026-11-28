# 3-Minute Pitch + Live Demo Script

| Time | Who | Say / Show |
|---|---|---|
| 0:00–0:25 | Business lead | "On 22 August 2026, Cyclone Priska cut power to over 268,000 customers in Lithuania and took ~800 of ~6,000 mobile masts off the grid. Their backup batteries last 2 to 12 hours. When they die, rural residents cannot call **112**. Today nobody in Lithuania can tell you **which village goes silent next**." |
| 0:25–0:40 | | "Mobile operators only see their own towers. ESO only sees its power lines. Because EU 112 calls roam onto *any* network, a village only goes silent when **every** mast covering it dies. That cross-operator view does not exist. We built it." |
| 0:40–1:30 | Demo driver | Open `web/index.html` → click **▶ Story mode**. Watch `T+0 → T+6 → T+14 h` play automatically: villages turn amber → red (`1,235` people expected without 112 at peak in Varėna). Toggle **Sentinel-1 change** and **Blocked roads**: "Copernicus Sentinel-1 from 21 and 27 August flags 86 forest-road segments blocked by windthrow — our dispatch router avoids them." |
| 1:30–2:00 | GNSS / Hardware | Point to **Dispatch plan** + **OSNMA** status: "Crews route from 8 fire stations. Near the Belarus border, spoofing is a real threat — we ran real **Galileo OSNMA** via OSNMAlib (`155` subframes, `11` satellites, `90 s` TTFAF) and flag crew C2's simulated spoof alert." Click a red village → show **Galileo EWSS** LT/EN alert + **122-bit CAMF hex** (`5B80C18C...`). **(Teltonika bonus, 15 s):** Unplug power on the live **Village Resilience Node** (`node.device`) → map/feed flips from `MAINS_ON` to `ON_BATTERY` in 2 seconds! |
| 2:00–2:40 | Business lead | "Story mode flips the generator plan ON — cutting peak outage from 1,235 down toward ~850 under our audited realistic 24 h fuel model (and ~15 if refuelled continuously). Operators face RRT's 2028 resilience targets; municipalities and PAGD need crisis coordination. We sell resilience audits, Storm-Ops SaaS, and Teltonika Village Resilience Kits." |
| 2:40–3:00 | | "Copernicus predicts where the grid breaks; Galileo verifies crew trust and prepares satellite last-mile warnings. Pilot ask: one municipality and RRT-facilitated operator mast data. Lithuania first — then Baltics, Nordics, and Poland." |

## Demo Rules
- Always label **SIMULATED** layers honestly (fallback `28 m/s` wind, `2–12 h` batteries when no live node is attached, crew C2 spoof demo, and EWSS broadcast delivery).
- Keep `web/report.html` open in a second tab as a crisp printable backup, plus local `python -m http.server 8000 --directory web` in case venue Wi-Fi drops.

## Hard Judge Questions & Concise Answers
- *"Isn't 1,235 → 15 too good to be true?"* — Yes! That's why we ran WP06's operational audit (`docs/VALIDATION.md`): `15` assumes 36 h continuous fuel and 100% reliability. With a realistic 24 h tank and 85% hook-up success, peak drops `1,927 → 851` in our correlated feeder model (`1,086` kept connected).
- *"Why would operators share mast data?"* — Each operator benefits from RRT compliance and avoids redundant generator dispatches; our architecture can also run inside an RRT/PAGD neutral enclave returning village-level outputs publicly.
- *"EWSS isn't operational yet — isn't that vapourware?"* — Our forecasting, dispatch, and Teltonika node platform deliver value today without EWSS; `blackout/ewss.py` implements the 122-bit CAMF binary format so authorities are day-1 ready when Galileo EWSS launches.
- *"Security sensitivity of grid/mast coordinates?"* — Public exports and dashboards can expose village-level risk polygons only, keeping exact substation and mast coordinates inside the authority enclave.
