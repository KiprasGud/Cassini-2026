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
| F17 | In Varėna district municipality, Sunday morning (23 Aug) saw **71** power faults, **~1,400 customers** without electricity, **3 ESO crews** working, and **21** fire-service tree-clearing dispatches. | https://www.lrytas.lt/gamta/zeme/2026/08/23/news/audra-skaudziai-smoge-varenai-ragina-neiti-i-miskus-mirtinas-pavojus-43662948 | lrytas.lt / ELTA, 23 Aug 2026 | District-level observation; no village list published for 22–23 Aug. |
| F18 | Earlier August 2026 storms (6–7 Aug) in Varėna district hit **Marcinkonys** and **Merkinė** elderships hardest (roads/power around **Puvočiai**, **Kašėtos**, **Noruliai**, **Kasčiūnai**). | https://dzukijosveidas.lt/2026/08/07/audra-varenos-rajone-marcinkonys-merkine/ | Dzūkijos veidas, 7 Aug 2026 | Earlier storm in the same month (lrytas F17 notes 22 Aug was the fifth storm in a month), not the 22 Aug event itself. |

## 2. Competitors / adjacent products (for `docs/BUSINESS.md`)

| Company | What they do (from their own material) | URL |
|---|---|---|
| LiveEO | Satellite + AI vegetation-risk analysis for power lines (product "Treeline"); 2021 assessment of the US transmission grid. | https://satnews.com/2021/01/28/liveeo-performs-satellite-based-vegetation-risk-analysis-of-entire-u-s-electric-transmission-grid/ |
| Overstory | Satellite/aerial vegetation intelligence for utilities (span/circuit risk). | https://overstory.com/utilities |
| AiDash | Satellite + AI hazard-tree / vegetation management for utilities. | https://www.spacedaily.com/reports/AiDash_overhauls_utility_industrys_hazard_tree_identification_with_satellite_technology_and_AI_999.html |
| Everbridge | Public Warning: multichannel alerting incl. cell broadcast and location-based SMS. | https://everbridge.com/products/public-warning/ |
| CollectiveCrunch | Named in the WP10 brief; **no source found** in our search — not used until a URL is found (TODO). | — |

## 3. Claims removed or softened for lack of a source
- "Cyclone Priska" as the official name → softened to "named Priska in Baltic insurer reporting" (F07).
- "~800 of ~6,000 base stations **off the grid**" → "out of service" (the LRT wording, F03).
- "122-bit CAMF" → first removed; reinstated after WP07's encoder was wired (commit 2554173), only in the form
  "122-bit message following the CAMF Issue 1.2 field layout, structured draft, broadcast simulated" (F11).
- "86 segments" / "45 forest roads blocked (Sentinel-1)" → removed: WP05 validation (`docs/S1_VALIDATION.md` §4) found 40 of the 45 hits outside the district (town streets in Alytus/Druskininkai); after the area/street filter 0 roads are blocked (also at 20 m: 12 flagged, 0 inside the district) (meta `provenance.road_blockage`). Sentinel-1 is described as a post-event update with a forest damage signal only.
- "OSNMA operational since 24 Jul 2025" → kept, now sourced (F09; it is the *Initial Service* declaration).
- "Same failure chain affects Latvia, Estonia, Finland, Poland, Sweden" → only Latvia/Estonia storm impact is sourced (F16); Finland/Poland/Sweden are stated as *target markets*, not as sourced facts.
- CollectiveCrunch → listed without claims (no URL).

## 4. Mentoring questions (Sat 11:30–13:30) — answers TODO for the team
Record answer, who said it, and time. Mentor statements are not public facts: cite them as
"mentor conversation, 28 Nov 2026" and never as a URL.

| # | Question | Asked to | Answer (TODO) |
|---|---|---|---|
| Q1 | Is any public mast / coverage dataset available (RRT coverage maps, site list)? | RRT | TODO |
| Q2 | Would RRT require or facilitate cross-operator outage reporting (which masts are on battery)? | RRT | TODO |
| Q3 | Would operators pay for a resilience audit toward the mid-2028 targets (F06)? | RRT | TODO |
| Q4 | Can Teltonika lend a router (RUT956 or similar) for the demo? | Teltonika | TODO |
| Q5 | Does the router's GNSS track Galileo, and does it expose raw navigation bits (OSNMA)? | Teltonika | TODO |
| Q6 | What are the criteria for the Teltonika special prize? | Teltonika | TODO |

## 5. Backtest check: Varėna district on 22–23 Aug 2026 (issue #40)

- **What public sources report for 22–23 Aug 2026:** Varėna district municipality recorded **71** electricity faults and **~1,400 customers** without power on Sunday morning (23 Aug), with **3 ESO crews** and **21** fire-service dispatches clearing trees (F17). Neither ESO (`eso.lt/zemelapis` is live-only with no public archive) nor mobile operators published a village-by-village outage list for 22–23 Aug. Earlier in August (6–7 Aug), local media named **Marcinkonys** and **Merkinė** elderships (including Puvočiai, Kašėtos, Noruliai, Kasčiūnai) as the hardest-hit forested areas (F17, F18).
- **Comparison with `web/data/villages.geojson` & `web/data/meta.json`:**
  - District scale: the model's unmitigated peak is **1,089** people without 112 (at T+15–16 h, `meta.peak_people_without_112.no_plan`) — comparable in order of magnitude to the **~1,400** electricity customers reported without power in the district on Sunday morning, noting that power loss precedes 112 loss by mast battery life (2–12 h) and cross-operator fallback.
  - Top modelled silent settlements (`p_silent_24h`, peak hour): **Žiūrai** (`V019`, `0.927`, peak `0.89` at T+15 h), **Bižai** (`V106`, `0.927`, peak `0.89` at T+15 h), **Zervynos** (`V018`, `0.707`, peak `0.65` at T+15 h), **Mančiagirė** (`V137`, `0.707`, peak `0.65` at T+15 h), **Gudakiemis** (`V070`, `0.517`, peak `0.47` at T+16 h), **Masališkės** (`V147`, `0.517`, peak `0.47` at T+16 h), and **Merkinė** (`V001`, `0.507`, peak `0.47` at T+16 h). All sit in the forested Marcinkonys / Merkinė belt, consistent with the district's storm-exposure pattern, though **village-level validation remains blocked on obtaining ESO's historical fault log**.
