# Research log — sourced facts (WP10)

Every external fact used in `docs/SUBMISSION.md`, `docs/PITCH.md`, `docs/BUSINESS.md` and `pitch/` must
appear here with a specific URL (article, not homepage). Model numbers are **not** here: they come from
`web/data/meta.json` (pipeline output; headline numbers are cited by meta key) or `docs/VALIDATION.md` (WP06 audit of plan
assumptions) and are model output, not observations. Checked 2026-11-28 unless noted.

## 1. Facts table (one row per fact)

| ID | Fact (as we may state it) | Source (specific URL) | Publisher, date | Notes / caveats |
|---|---|---|---|---|
| F01 | The 22 Aug 2026 storm left about **268,000** electricity customers in Lithuania without power at its peak (Saturday evening, per ESO CEO R. Radvila). | https://www.lrt.lt/naujienos/lietuvoje/2/3030011/lietuva-nusiaube-audra-elektros-neturi-183-tukst-gyventoju-atstatymas-gali-uztrukti | LRT (LT), 23 Aug 2026 | LRT writes "268 tūkst. šalies gyventojų"; Anadolu (F02) says "customers". Use "~268,000 customers". |
| F02 | Same figure in English: "down from a peak of around 268,000 during the storm". | https://aa.com.tr/en/environment/storm-leaves-thousands-without-power-in-lithuania/4035628 | Anadolu Agency, 24 Aug 2026 | Corroborates F01. |
| F03 | Lithuania has around **6,000** mobile base stations; around **800** were temporarily out of service at the height of the storm. | https://www.lrt.lt/en/news-in-english/19/3035169/lithuania-s-storm-exposed-a-weak-link-how-resilient-is-the-mobile-network | LRT English, 29 Aug 2026 | "out of service", not strictly "off the grid". Calibration target in `docs/MODEL.md` / `docs/VALIDATION.md` (~13 % of masts off air) uses this row. |
| F04 | Base-station backup batteries "can maintain services for between two and 12 hours". | same as F03 | LRT English, 29 Aug 2026 | Basis of the SIMULATED 2–12 h battery range in `meta.json.provenance.battery`. |
| F05 | Around 66,000 telecom customers were affected; by Wednesday roughly 50 base stations per major provider were still out of service. | same as F03 | LRT English, 29 Aug 2026 | Optional colour for Q&A. |
| F06 | The Communications Regulatory Authority (RRT) requires operators to invest a further **€39m** in resilience; **by mid-2028** operators should have sufficient resources to maintain and restore communications, and must run regular resilience tests / emergency-scenario simulations. | same as F03 | LRT English, 29 Aug 2026 (reporting RRT) | Secondary source. **TODO:** find the RRT primary document/decision and confirm wording. |
| F07 | The storm was named **"Priska"** in Baltic insurer reporting ("Storm Priska in the Baltics"; BTA reserved €3.6 m for Lithuanian claims). | https://online.bta.lv/en/about/news/storm-priska-in-the-baltics-bta-estimates-damages-at-8-million-euros | BTA Baltic Insurance, ~31 Aug 2026 | Lithuanian sources checked (F01, F03, F08) do **not** use the name. Say "the 22 August storm (named Priska in Baltic reporting)" or just "the 22 August storm". Do not call it "Cyclone Priska" as if official. |
| F08 | Customers whose supply was not restored within **72 hours** after the 22 Aug storm are entitled to legal compensation for the overrun, calculated automatically by ESO; simplified direct-loss compensation up to **€220** per object; total forecast raised from €5 m to **€6 m**. | https://finmin.lrv.lt/en/news/forecast-amount-of-compensations-to-customers-affected-by-the-storm-in-august-increased-from-eur-5-million-to-eur-6-million-PHbJ | Ministry of Finance of Lithuania, 3 Sep 2026 | Use for the ESO business case ("ESO pays for every >72 h outage"). |
| F09 | Galileo **OSNMA** Initial Service was declared operational on **24 July 2025** by EUSPA. | https://www.euspa.europa.eu/newsroom-events/news/testing-operations-galileo-osnma-service-now-available-users | EUSPA, 5 Sep 2025 | |
| F10 | Galileo **EWSS** is "currently under development"; it will be free of charge for national civil protection authorities in the EU. | https://www.euspa.europa.eu/galileo-ewss | EUSPA service page (undated) | So EWSS delivery in our demo is SIMULATED. |
| F11 | The EWSS reference document in force is **EWSS CAMF v1.2 (March 2026)**, the common message format for alerts in satnav signals. | https://www.gsc-europa.eu/node/7779 | European GNSS Service Centre | Spec PDF: https://www.gsc-europa.eu/sites/default/files/sites/all/files/EWSS-CAMF_in_force.pdf. The 122-bit length comes from WP07's reading of this spec (`docs/handoff/WP07.md`): 18 fields, 122 bits. Our encoding is a structured draft, not certified. |
| F12 | A phone with a SIM that cannot reach its home network can enter a Limited Service State on another available network to place an emergency call. | https://apps.cept.org/eccnews/may-2021/sim_less_calls_to_emergency_services.html | CEPT ECC News, May 2021 | Basis of the "village silent only when every covering mast of any operator is down" rule. National SIM-less policy varies; Lithuania not covered. |
| F13 | ESA BIC Lithuania (Visoriai IT Park, Vilnius; Kaunas Tech Park) gives each incubated start-up **€50,000**; aims to support 25 start-ups over five years, start-up funding until 2027. | https://eimin.lrv.lt/en/structure-and-contacts/news-1/1-billion-for-the-lithuanian-economy-the-european-space-agencys-business-incubator-launches | Ministry of Economy and Innovation, 23 Dec 2022 | Check current call terms before applying. |
| F14 | EEA Financial Mechanism 2021–2028 funds a Lithuanian **Civil Protection Programme of €54 m** (public information, self-protection, crisis preparedness, crisis management and emergency response). | https://finmin.lrv.lt/en/news/almost-eur-118-million-to-lithuania-for-civil-protection-and-development-of-the-justice-system-DAbF | Ministry of Finance, 2 Dec 2025 | Programme page (https://finmin.lrv.lt/en/financial-assistance/the-european-economic-area-and-norway-grants/2021-2028-period/civil-protection-strengthening-and-development-programme/) says "Information is under preparation" (updated 9 Sep 2026): no call dates yet. |
| F15 | Lithuania has **60 municipalities** (councils and mayors elected for 60 municipalities in 2023). | https://www.lrt.lt/en/news-in-english/19/1929492/lithuania-s-local-elections-results-summary | LRT English, Mar 2023 | Market-sizing count. |
| F16 | Across the Baltics the storm (22–23 Aug) killed 2 people; >200,000 residents in Lithuania were without electricity on Sunday morning. | https://www.news4jax.com/news/2026/08/23/powerful-storm-hits-baltic-countries-killing-2-and-leaving-hundreds-of-thousands-without-power/ | AP via WJXT, 23 Aug 2026 | Shows the regional (Latvia, Estonia) scale for the "scale to the Baltics" slide. |
| F17 | Horizon Europe Cluster 3 covers disaster-resilient societies and resilient infrastructure; the Commission publishes the 2026–27 work programme. | https://research-and-innovation.ec.europa.eu/funding/funding-opportunities/funding-programmes-and-open-calls/horizon-europe/cluster-3-civil-security-society_en | European Commission | Funding route to investigate; eligibility and call status must be checked separately. |
| F18 | EUSPA lists the 2027 Galileo and Copernicus contribution to EU preparedness topic, `HORIZON-2027-EUSPA-SPACE-51`, including crisis dashboards and cross-sectoral response. | https://www.euspa.europa.eu/opportunities/horizon-europe | EUSPA | A potential fit, not an award or confirmation of eligibility; check the Funding & Tenders portal. |
| F19 | The CASSINI Challenges 2026 competition is listed as closed. | https://www.euspa.europa.eu/opportunities/procurement-grants/prizes | EUSPA | Monitor for future editions; do not present the 2026 competition as open. |
| F20 | Latvia has 42 local governments after its 2025 municipal elections. | https://www.varam.gov.lv/lv/pasvaldibas | Latvian Ministry of Smart Administration and Regional Development, updated 3 Sep 2026 | 35 county and 7 state-city municipalities. |
| F21 | Estonia's administrative reform reduced the number of municipalities to 79. | https://fin.ee/en/administrative-territorial-reform | Estonian Ministry of Finance | Reform figure; check current boundaries before sizing a market. |
| F22 | A Varėna local development strategy reports a 2021 census population of 21,137 for the municipality, citing Lithuania's official statistics portal. | https://varenosvvg.lt/wp-content/uploads/2024/10/3-priedas_VarenosVVG_strategija-_pataisyta-5-2.pdf | Varėna local action group, table 10 | Secondary reproduction of the census; a 2021 census count is not directly equivalent to the model's GHSL 2025 allocation. |

## 2. Competitors / adjacent products (for `docs/BUSINESS.md`)

| Company | What they do (from their own material) | URL |
|---|---|---|
| LiveEO | Satellite + AI vegetation-risk analysis for power lines (product "Treeline"); 2021 assessment of the US transmission grid. | https://satnews.com/2021/01/28/liveeo-performs-satellite-based-vegetation-risk-analysis-of-entire-u-s-electric-transmission-grid/ |
| Overstory | Satellite/aerial vegetation intelligence for utilities (span/circuit risk). | https://overstory.com/utilities |
| AiDash | Satellite + AI hazard-tree / vegetation management for utilities. | https://www.spacedaily.com/reports/AiDash_overhauls_utility_industrys_hazard_tree_identification_with_satellite_technology_and_AI_999.html |
| Everbridge | Public Warning: multichannel alerting incl. cell broadcast and location-based SMS. | https://everbridge.com/products/public-warning/ |
| CollectiveCrunch | Its website describes satellite-based forest storm-damage detection and forest analytics. | https://www.collectivecrunch.com/ |

## 3. Claims removed or softened for lack of a source
- "Cyclone Priska" as the official name → softened to "named Priska in Baltic insurer reporting" (F07).
- "~800 of ~6,000 base stations **off the grid**" → "out of service" (the LRT wording, F03).
- "122-bit CAMF" → first removed; reinstated after WP07's encoder was wired (commit 2554173), only in the form
  "122-bit message following the CAMF Issue 1.2 field layout, structured draft, broadcast simulated" (F11).
- "86 segments" / "45 forest roads blocked (Sentinel-1)" → removed: WP05 validation (`docs/S1_VALIDATION.md` §4) found 40 of the 45 hits outside the district (town streets in Alytus/Druskininkai); after the area/street filter 0 roads are blocked (also at 20 m: 12 flagged, 0 inside the district) (meta `provenance.road_blockage`). Sentinel-1 is described as a post-event update with a forest damage signal only.
- "OSNMA operational since 24 Jul 2025" → kept, now sourced (F09; it is the *Initial Service* declaration).
- "Same failure chain affects Latvia, Estonia, Finland, Poland, Sweden" → only Latvia/Estonia storm impact is sourced (F16); Finland/Poland/Sweden are stated as *target markets*, not as sourced facts.
- CollectiveCrunch → vendor describes forest storm-damage detection; product claims have not been independently evaluated.

## 4. Mentoring questions (Sat 28 Nov 2026) — RRT answered, Teltonika pending
Record answer, who said it, and time. Mentor statements are not public facts: cite them as
"mentor conversation, 28 Nov 2026" and never as a URL.

| # | Question | Asked to | Answer |
|---|---|---|---|
| Q1 | Is any public mast / coverage dataset available (RRT coverage maps, site list)? | RRT | Yes — mobile coverage data is available as open data (mentor conversation, Jorūnė Mikulėnaitė-Baušienė, RRT, 28 Nov 2026 ~15:10). |
| Q2 | Would RRT require or facilitate cross-operator outage reporting (which masts are on battery)? | RRT | No cross-operator visibility exists today due to commercial secrecy; operators are reluctant to share with each other, though the idea was viewed positively as beneficial for both operators and citizens (mentor conversation, Jorūnė Mikulėnaitė-Baušienė, RRT, 28 Nov 2026 ~15:10). |
| Q3 | Would operators pay for a resilience audit toward the mid-2028 targets (F06)? | RRT | Confirmed relevant for both ESO grid engineers and mobile operators; willingness to pay not yet confirmed (mentor conversation, Jorūnė Mikulėnaitė-Baušienė, RRT, 28 Nov 2026 ~15:10). |
| Q4 | Can Teltonika lend a router (RUT956 or similar) for the demo? | Teltonika | No answer recorded |
| Q5 | Does the router's GNSS track Galileo, and does it expose raw navigation bits (OSNMA)? | Teltonika | No answer recorded |
| Q6 | What are the criteria for the Teltonika special prize? | Teltonika | No answer recorded |

**Additional RRT mentor feedback** (Jorūnė Mikulėnaitė-Baušienė, RRT, mentor conversation, 28 Nov 2026 ~15:10):
- Praised the **pre-storm prognosis** concept — recommended focusing more on **proactive forecasting** and **syncing all data layers together** (forest density, population density, terrain, weather, grid, coverage) to pinpoint high-risk locations *before* a storm so operators and ESO can implement preventive upgrades in advance and prevent incidents.
- Recommended explicitly highlighting the causal chain in the pitch: **grid/environmental failures → loss of mobile signal → loss of ability to call 112**.
- Noted that **Galileo OSNMA anti-spoofing** directly helps dispatchers trust the **real-time, true locations of all rescue/help teams** so they can accurately assign their **next destination and rerouting**.

## 5. Input spot-check status (issue #36)

- The committed `web/data/meta.json` reports 19,812 GHSL people assigned to villages and 33 farther than the allocation radius; it also says OSM population tags fill villages where GHSL gives zero. The 324 exported village populations sum to 19,824, so the GHSL-assigned number and displayed village total are not identical. For context only, the 2021 municipality census count reproduced in [F22] is 21,137; year, spatial coverage and method differ, so their difference is not a measured model error.
- The exported depot file contains eight point features, two named only `fire_station`; their real-world identity has not been independently verified. The exported mast records do not preserve original OSM object IDs, so those IDs must be recovered from the original OSM extract before a reliable imagery comparison. Do not claim the requested 10-village, 10-mast or eight-depot verification is complete.
