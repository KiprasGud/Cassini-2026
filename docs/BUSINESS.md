# Business model (WP10)

Status: draft for Demo Day. External facts cite `docs/RESEARCH.md` (F-IDs, each with a URL). Everything marked
**HYPOTHESIS** is our assumption and has not been validated with a customer. No market-size figure is given
unless it has a source.

## 1. Users and buyers

| Segment | Who | Pain (sourced where possible) | What they get | Role |
|---|---|---|---|---|
| Civil protection | PAGD (Fire and Rescue Department), municipal crisis teams; 60 municipalities [F15] | After the 22 Aug storm ~268,000 customers lost power [F01] and ~800 base stations went out of service [F03]; no view of which villages lose 112 next | Storm-Ops map: time-to-silence per village, generator dispatch, warning text | User + buyer |
| Regulator | RRT | Operators must have resources to maintain/restore communications by mid-2028 and run emergency-scenario tests [F06] | Cross-operator resilience audit per district; neutral data environment | Convener, possible buyer, data broker |
| Mobile operators | Telia, Bitė, Tele2 (MNC mapping in `docs/handoff/WP03.md`, citing the ITU E.212 list) | Same mid-2028 requirement [F06]; batteries last 2–12 h [F04] | Audit: which masts matter most for 112 across all networks; where to add battery/generator | Buyer |
| Grid operator | ESO | Automatic compensation for outages not restored within 72 h; €6 m forecast for the August storm [F08] | Feeder-level risk ranking where line failure also silences 112 | Buyer / data partner |
| Residents | Rural villages, care homes, halls | Lose 112 when the last covering mast fails | Warnings with nearest help point; Village Resilience Node at a community site | Beneficiary |

## 2. Offer and pricing — all HYPOTHESES

| Product | Description | Pricing **HYPOTHESIS** | How we will test it |
|---|---|---|---|
| Resilience audit | One-off district or operator report: masts whose failure silences most people, generator pre-positioning, battery upgrade list | Fixed fee per district or per operator network — **amount TBD**; to be set after the RRT/operator conversations (RESEARCH Q3) | Ask RRT + one operator whether they would pay and from which budget |
| Storm-Ops licence | Hosted or on-premise forecast + dispatch + warning drafts for PAGD/municipalities | Annual licence per municipality or one national licence — **amount TBD** | Pilot with one municipality, free or grant-funded in year 1 |
| Village Resilience Kit | Teltonika router + DC-UPS + battery + monitoring at a community site (BOM in `docs/NODE.md`) | Hardware at cost + monitoring fee — **amount TBD** (hardware test pending) | Bench test with a loaned Teltonika (RESEARCH Q4) |

We do not state prices, margins or revenue until a buyer conversation gives us a basis.

## 3. Funding routes (year 1)
- **EEA Financial Mechanism 2021–2028, Lithuanian Civil Protection Programme, €54 m** [F14]. Programme page
  says "information under preparation": no call dates yet. Fit: crisis preparedness, public information.
- **ESA BIC Lithuania** (Vilnius, Kaunas): €50,000 per incubated start-up [F13]. Fit: downstream use of
  Copernicus + Galileo.
- **Horizon Europe Cluster 3** covers disaster-resilient societies and resilient infrastructure [F17].
- **EUSPA / Horizon Europe:** `HORIZON-2027-EUSPA-SPACE-51` includes preparedness, crisis dashboards and response [F18]. Check official call dates, eligibility and consortium requirements before applying.
- **CASSINI:** the 2026 Challenges competition is closed [F19]; monitor for a future edition rather than treating it as an open call.

## 4. Market sizing — only what we can source
- Lithuania: 60 municipalities [F15]; ~6,000 mobile base stations [F03]; 3 mobile network operators (`docs/handoff/WP03.md`).
- The August storm also hit Latvia and Estonia [F16]. Finland, Poland and the other Nordic countries are
  **target markets, not yet researched** (no sourced figures).
- Latvia: 42 local governments after the 2025 elections [F20]. Estonia: 79 municipalities following the administrative reform [F21]; verify the current count before use.
- **No euro market size is claimed.** Comparable, dated LV/EE base-station counts remain unverified.

## 5. Competitors and adjacent products

| Company | What they do | Overlap | How we differ | Source |
|---|---|---|---|---|
| LiveEO | Satellite vegetation-risk analysis for power lines | Line risk from EO | We go further: line failure → mast battery → village loses 112 → dispatch | https://satnews.com/2021/01/28/liveeo-performs-satellite-based-vegetation-risk-analysis-of-entire-u-s-electric-transmission-grid/ |
| Overstory | Vegetation intelligence for utilities | Line risk | Same as above; we target civil protection, not vegetation budgets | https://overstory.com/utilities |
| AiDash | Satellite + AI hazard-tree management for utilities | Line risk | Same as above | https://www.spacedaily.com/reports/AiDash_overhauls_utility_industrys_hazard_tree_identification_with_satellite_technology_and_AI_999.html |
| Everbridge | Public warning (cell broadcast, location SMS) | Warning delivery | Cell broadcast needs a working mast; we predict where masts fail and plan for the satellite channel (EWSS, under development [F10]) | https://everbridge.com/products/public-warning/ |
| CollectiveCrunch | Vendor describes satellite-based forest storm-damage detection | Post-event forest damage | We also model mobile coverage and dispatch | https://www.collectivecrunch.com/ |

## 6. Risks
- **Data access:** operator mast/battery data and ESO feeders are not public; the model needs them (pilot ask).
- **Validation:** headline numbers are model output, not checked against observed outages (`docs/VALIDATION.md`).
- **EWSS timing:** service still under development [F10]; the product must stand without it.
- **Security:** in the pilot, operator and ESO asset data stays inside the authority's environment; public
  outputs are village-level. The demo uses public OSM data and ESO grid data published with ESO's permission.

## 7. Next steps
1. Record mentor answers (RESEARCH Q1–Q6).
2. M3: one-page pilot proposal for one municipality + RRT; outline of an EEA or ESA BIC application.
3. Replace pricing hypotheses with numbers only after at least one buyer conversation.
