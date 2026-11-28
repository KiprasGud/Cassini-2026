# UI plan: a clearer map and a demo people understand

Owner: WP09 (`web/index.html`, `web/assets/**`, `web/report.html`).
Status: built, see Progress. Written 28 Nov 2026 against branch `wp/09-response-sim` (commit `99c7d0e`).

## Progress (28 Nov 2026)

Status: **everything in §9 is built except §7.1–7.2 (left out on purpose, see below).** Not committed yet; branch
`wp/09-response-sim`.

### How it was checked
- `node web/assets/ui-check.cjs` passes (Chrome via `EDGE_PATH`). It now also checks the map views and
  presentation mode: `#view=why&present=1` opens both, key `3` opens the crew view with the plan on and the crew
  panel shown, key `1` hides the crew panel, the legend lists visible masts, `F` leaves presentation mode.
- Optional files removed one by one and all together (`routes`, `alerts`, `nodes`, `osnma_track`, `depots`,
  `blocked_roads`, `national.json` + `municipalities.geojson`, `lines`, `s1_change`): no page errors after
  switching through all views and pressing play; views without data are disabled (`crews` without routes, `why`
  without lines, roads and Sentinel-1, `lt` without the national files).
- Headless Chrome screenshots at 1366×768 and 1920×1080, normal and presentation mode, light and dark theme, and
  with Chrome's deuteranopia, protanopia and achromatopsia emulation.
- **Not checked:** a real projector, a real phone, a Lithuanian speaker for the new strings, and the 5-second test
  with people (§10.1, §10.9). These need the team.

### What was built

| Plan item | What changed | Files |
|---|---|---|
| §4.1 Four views | Segmented control above the map: **1 · Who loses 112**, **2 · Why**, **3 · Crews respond**, **4 · Lithuania** (keys `1`–`4`, hash `view=`). Each view sets its layers, legend, map subtitle and crew panel. Why fades the villages to 45 %. Crews switches the plan on. Lithuania zooms to the country and shows only the municipality choropleth. Story mode follows the views (steps without the plan → view 1, crew replay and plan steps → view 3), and the crew replay (`C`, "Crews drive out") opens view 3. The layer control still works for experts; a view change resets it. | `views.js` (new), `app.js`, `story.js`, `urlstate.js`, `response.js`, `index.html`, `style.css`, `i18n.js` |
| §4.2 Colour budget | Village risk: cream → orange → deep red. Masts: greys (white on air, grey on battery, black with slash without power), teal with a generator, light teal with a crew on the way. Fire stations slate. Power lines greys by failure chance. The report map uses the same station colour. | `style.css`, `map.js`, `report.js` |
| §4.3 Symbol size | Below zoom 11: masts 68 %, fire stations 72 %, crews 78 % of full size. | `style.css` |
| §4.4 Village names | Up to 5 villages with at least a 25 % chance at the shown hour are named on the map; overlapping names are skipped; 16 px in presentation mode. | `map.js`, `style.css` |
| §4.5 District edge | Everything outside the shown municipality is dimmed with a 38 % white mask (not in view 4). Lithuania-wide points, fire stations and the Sentinel-1 image never show in views 1–3 and only on request in view 4. | `views.js`, `national.js` |
| §4.6 Basemap | Without a CARTO key the map now uses the OpenStreetMap standard tiles, greyed and faded by CSS so they stay quiet under the risk colours. `window.CASSINI_BASEMAP = 'none'` keeps the old no-basemap mode for an offline demo. The notice sits next to the attribution. **Team: confirm this choice (§8.1).** The OSM tile policy allows light use such as a demo, not a pilot service. | `map.js`, `style.css` |
| §4.7 Legend | Only visible symbols, risk as one bar, real map icons, collapsible (collapsed below 900 px). | `map.js`, `style.css`, `i18n.js` |
| §4.8 Map overlays | Crew panel only in view 3 (or while the replay runs); with the plan off it is just the replay button; no planner-estimate figure. Sentinel-1 damage points are lighter (radius 1.4, 32 % opacity) because there are thousands. | `response.js`, `map.js`, `style.css` |
| §5.1 Above the fold | Intro collapsed by default (button in the header); Live nodes and theme behind "⋯". At 1366×768 the map starts at about y = 250 px (was 505 px). | `index.html`, `app.js`, `style.css` |
| §5.2 Presentation mode | `Present` / `F` / `#present=1`: map at full height with the view switcher, two headline numbers, plan box, chart, and the EWSS warning in the side column (scrolled into view when a village is clicked). `Esc` steps out. | `app.js`, `panels.js`, `urlstate.js`, `state.js`, `index.html`, `style.css`, `i18n.js` |
| §5.3 Side panel | People without 112 and villages cut off stay large; masts without power and crews in time are compact cards. The national box is unchanged in normal mode and hidden in presentation mode. | `style.css` |
| §6 One figure per claim | Percentiles rounded and behind "How sure are we?" (still open in the printed report). The crew panel no longer shows the planner estimate. | `intervals.js`, `panels.js`, `response.js` |
| §7.3 Village popup | Leads with one sentence: "N masts cover this village. It loses 112 only when all of them are without power." (or the 1-mast version). | `popup.js`, `i18n.js`, `style.css` |
| §7.4 Crews tab | 25 cards replaced by one table (crew, mast, arrives, battery empty, spare time, Galileo ✓/✗), tightest spare time first, spare time under 1 h in red; the Gantt chart stays on top. | `dispatch.js`, `style.css`, `i18n.js` |
| §7.5 Data tab | A count line ("29 data layers: 10 REAL · 5 PARTIAL · 8 INFERRED · 6 SIMULATED") and one collapsed row per layer (name and badge; source and detail on click). | `panels.js`, `style.css`, `i18n.js` |
| §7.8 Report | Shares the new colours through `style.css` and `ramp()`; station markers are slate. | `report.js` |
| §10.8 Tests | `ui-check.cjs`: the story check waits for `5/5` (it had failed on unchanged code since the crew replay added a step), plus the view and presentation checks above. | `ui-check.cjs` |

### Left out on purpose
- **§7.1 key moments as slider ticks** and **§7.2 plan toggle next to the timeline.** The key-moment buttons are
  the presenter's one-click jumps in the pitch ("Crews drive out", "Peak"), and in presentation mode the plan toggle
  already sits right beside the map. Moving them would cost more than it gains before Demo Day.

### For other work packages and the team
- **WP10 (through WP00):** `docs/PITCH.md` says "Toggle Sentinel-1 change and Blocked roads"; this is now one
  click on **2 · Why** (or key `2`). Its numbers (1,089 → 88) are older than the current data (1,582 → 263).
- **Team:** confirm the basemap (§4.6), review the Lithuanian strings, run the 5-second test and one projector run.

### Known side effects
- Risk colours also changed in the village list bars, the municipality choropleth and the report.
- Power lines are grey; risky lines stand out by darkness and width, not by red.
- Dark theme: the OSM basemap is inverted by the existing dark-theme tile filter; village names use light text
  with a dark halo.

## Progress, round 2 (28 Nov 2026, evening)
Requested by the user after round 1; details in `docs/handoff/WP09.md` and `docs/handoff/WP00.md`.
- **Roadblocks visible:** crew view and replay show likely blocked roads on crew routes (purple, labelled with
  their chance), the fastest road a crew did not take (dotted), and turn green when crews get through or the road is
  cleared. Real pipeline output, not invented: 1 detour (+1.4 min) and 5 likely blocks crossed in the Varėna run.
- **Wording:** "112" → "mobile signal" everywhere in the UI; product name "Mobile Signal Blackout Forecaster".
- **Auto tour** (`tour.js`): hands-free, looping, 16 steps with EN/LT subtitles built from meta.json.
- **Today's forecast:** scenario switch to a model run on today's Open-Meteo weather forecast, labelled
  "forecast, not observed"; on 28 Nov the forecast is calm (peak gust 10.1 m/s, 0 people expected without signal).
- Checked: `python -m pytest -q` (225 passed), `ui-check.cjs` (now also name, roadblocks, tour), a full tour loop
  in headless Chrome without page errors. Not done: national re-run with detour fields.

## Progress, round 3 (28 Nov 2026, night): operations first
The user asked for software to use before upcoming storms, not a presentation of one past storm. The presentation
features stay, in the "⋯" menu.
- **Live forecast is the landing page:**
  - The page opens the latest `run_forecast.py` run for all 60 municipalities: a 7-day forecast plus the ECMWF
    ensemble.
  - It shows the municipality hit first, a Calm / Watch / Warning pill (local start time and share of ensemble
    members) and a "forecast, not observed" banner.
  - The 22 Aug storm is a "past event (validation case)" in the source picker.
- **Who is hit first:**
  - a "Municipalities hit first" table: status, storm start, chance, gust, peak, first village likely without signal
  - villages "Soonest first" or "Most likely"
  - every time is a local clock time in forecast data
- **What to do:**
  - an **Action plan** tab: one card per crew, with jobs in order: leave by, arrive, battery empty, latest
    departure, people, roads to watch
  - print and copy
- **Your resources** (with `serve.py`): edit crews and generators per station, mobilisation and fuel, then
  **Re-plan**. The same Python model runs in about 20 s. The page shows the saved plan with a before/after
  comparison. **Refresh forecast now** is also here.
- Checks:
  - `python -m pytest -q`: 248 passed
  - `ui-check.cjs`: also the action plan, the static hint and the live landing
  - a Playwright run of landing, re-plan and comparison with no page errors
- 28 Nov forecast:
  - no warning, 15 watch (coast and north-west, possible storm Mon 30 Nov), 45 calm
  - Skuodas: 63 % of ensemble members show storm-strength gusts this week; peak 48 people without signal

## 1. Why this plan exists

The demo has to answer one question in a few seconds, on a projector, for people who have never seen it:

> **Which villages lose 112 after the storm, and how many of them do our crews save?**

Today the page answers it, but the answer is buried. The map shows every layer we have at the same time,
the legend covers a quarter of the map, and the side panel shows several different numbers for the same
claim. A judge looking at the screen for 5 seconds sees icons, not a story.

The goal of this plan is not to add features. It is to **take things away from the first view** and show
them only when the presenter (or user) asks for them, while keeping every honesty label we have.

### Who it is for

| Audience | Situation | What they need from the screen |
|---|---|---|
| Judges / Demo Day audience | 3-minute pitch on a projector, 1366×768 or 1920×1080, seen from 5–10 m | One map, one big number, one caption that says what is happening now |
| Demo driver | Clicks through the pitch script in `docs/PITCH.md` under time pressure | Each pitch segment reachable with one click or key, no hunting in a layer menu |
| Pilot user (dispatcher, municipality, RRT) | Sits at a laptop after the pitch | Village list, crew plan, exports, data sources: the detail stays, one click away |

## 2. What we see today (audit)

Screenshots taken in headless Chrome at 1920×1080 and 1366×768, current `web/data`, hour T+12, before and after
pressing "With repair-crew plan". No JavaScript errors.

### 2.1 Map

1. **Too many symbol types at once.** At the default view the map draws, together: villages (5 risk colours),
   district masts (tower badge in 3 states, plus an operator corner dot), fire-station pins, crew bolts and
   routes, power lines coloured by failure chance, blocked roads (2 line styles), Sentinel-1 damage dots, and,
   from the national layers, the masts, villages, fire stations, routes and municipality outlines of the rest of
   Lithuania. That is more than 15 distinct symbols on one screen.
2. **The wrong things are the biggest.** Villages are the message, but they are small discs (10–24 px).
   Masts (28 px badges) and fire-station pins (30×36 px) are larger and darker, so the eye goes to infrastructure,
   not to people.
3. **Colour meanings collide.** Red is used for fire-station pins, masts that are off air, high-risk power lines,
   failed OSNMA and Sentinel-1 damage. The village risk ramp goes from pale yellow to **dark navy**, so the
   most dangerous villages look calm (blue reads as "water" or "fine"), and the lowest-risk ones are almost the
   same colour as the beige map background.
4. **No basemap.** Without `window.CASSINI_CARTO_KEY` the map has no roads, rivers or place names, only a beige
   background, and the text "Basemap unavailable: CARTO key not configured" sits on top of the map. The audience
   cannot tell where they are.
5. **The rest of Lithuania competes with Varėna.** National layers are drawn around the district at district
   zoom, so the area we talk about has no visual edge; dots and rings continue in every direction.
6. **Overlays cover the map.** The legend (bottom left) is about 240×440 px and mixes district and national
   entries. The crew-response panel (top right) is open even when the plan is off and grows to about 260×450 px
   once the plan is on. Together with the basemap notice they cover roughly 40 % of the map at 1920×1080.
7. **The layer control is a flat list** of 10+ checkboxes with no grouping, so the demo driver has to find
   "Sentinel-1 change" and "Blocked roads" in a menu during the pitch.

### 2.2 Page

1. **At 1366×768 the map starts at about y = 505 px**, under the header and the "What is this?" card, so on a
   typical projector only the top strip of the map is visible without scrolling.
2. **Too many numbers, and they disagree.** At T+12 with the plan on, the screen shows at the same time:
   - "People who may lose 112: 994" (at the chosen hour),
   - "Peak without 112: 1,582 → 263" (plan box, mean),
   - "Simulation P10 / P50 / P90 … Peak without plan: 11 / 1,307 / 3,778.2" (median and a decimal on people),
   - "2,033 people kept on 112 by delivered generators (planner estimate)" (crew panel),
   - "about 1,467 people kept connected" (crew panel and plan box, re-simulation),
   - "All of Lithuania · 34,266 people · 91,527 → 15,963" (national box).

   Each is correct for what it measures, but a listener cannot tell which one is "the" result.
3. **The header has 7 controls** (scenario chip, unstyled municipality `<select>`, Story mode, Live nodes, LT,
   theme, Printable report). Only Story mode and LT matter in the pitch.
4. **Lower panels are very long.** The Crews tab lists 25 full cards plus a Gantt chart; the Data tab lists
   about 35 provenance rows with full source text. Useful for a pilot user, not for a pitch.
5. **Pitch script and UI numbers drift.** `docs/PITCH.md` quotes a peak of 1,089 → 88; the current data shows
   1,582 → 263. The UI must stay the single source; the script (WP10) should read the numbers off the screen.

## 3. Design principles

Every change below follows from these six rules. Use them to decide cases this plan does not cover.

1. **Villages first.** The map exists to show which people lose 112. Villages are the largest, most colourful
   symbols; everything else is smaller, greyer, or hidden until needed.
2. **One question per view.** The map has a few named views (§4.1). Each view shows only the layers that answer
   its question. No view shows more than **6 symbol types**.
3. **One colour, one meaning.** A hue is owned by one idea across the whole page, map and panels (§4.2).
4. **One number per claim.** Each claim ("people without 112", "people kept connected") has one headline figure,
   computed one way, shown the same everywhere. Ranges and alternatives go one click deeper.
5. **Show detail on demand.** Popups, tabs, the Data panel and the printable report hold the detail. The first
   view holds the story.
6. **Honesty stays visible, but compact.** Every number that is simulated or inferred keeps its badge. Badges get
   smaller, they do not disappear. Never drop a SIMULATED label to make a screen cleaner.

## 4. Map clarity plan

### 4.1 Replace the layer list with four views

Add a segmented control in the map header (keys `1`–`4`). Each view sets the layers, legend and overlays at
once; the Leaflet layer control stays available under a small "Layers" button for experts.

| View (EN / LT draft) | Question it answers | Shown | Hidden | Pitch segment |
|---|---|---|---|---|
| **1 · Who loses 112** / Kas netenka 112 | Which villages go silent, and when? | Villages (risk colour), masts as small state dots, district outline, top-5 village labels | Lines, roads, stations, crews, satellite, national layers | 0:40–1:00 storm story |
| **2 · Why** / Kodėl | What breaks, and what do satellites show? | Villages (faded to 40 %), power lines by failure chance, Sentinel-1 damage, blocked roads, before/after toggle | Crews, stations, national layers | 1:00–1:30 Sentinel-1 |
| **3 · Crews respond** / Ekipažai | Where do generators go, and do they arrive in time? | Villages, masts (served ones teal), fire stations used by the plan, crew routes and bolts, OSNMA track, crew HUD | Lines, satellite, unused stations, national layers | 1:30–2:40 OSNMA, EWSS, plan |
| **4 · Lithuania** / Lietuva | Does this scale to the whole country? | Municipality choropleth only, Varėna highlighted | Every point layer | 2:40–3:00 scale |

Rules:
- The view is stored in the URL hash (`urlstate.js`, key `view=forecast|why|crews|lt`), so a shared link opens
  the same view.
- Story mode switches views itself (step 1–3 → view 1, Sentinel-1 → view 2, crews → view 3, final → view 4 if
  national data exists).
- "With repair-crew plan" does not change the view by itself, but view 3 turns the plan on (the crews only make
  sense with it), and turning the plan off in view 3 shows the crews waiting at their stations, as today.
- A layer the user switches on in the expert layer control stays on until the view changes.
- If a view's data is missing (no `routes.geojson`, no `national.json`), its button is disabled with a tooltip,
  same pattern as the export buttons.

Files: `map.js` (`buildLayers`, `rebuildLayerControl`, new `setView`), `national.js` (stop auto-adding layers by
zoom in district views), `response.js` (HUD only in view 3), `story.js`, `urlstate.js`, `i18n.js`, `index.html`.

### 4.2 Colour budget

One hue family per idea. Everything not listed is grey.

| Idea | Hue | Used for | Change from today |
|---|---|---|---|
| Risk of losing 112 | Warm sequential: cream → orange → deep red | Villages, municipality fill, chart "without help" line | Replace the yellow → navy ramp in `--risk-1…5` |
| Help / plan | Teal (`#2B746E`, already used) | Crews, routes, masts with a generator, "with plan" chart line, plan button | Keep |
| Satellite evidence | Purple (`#6B3FA0`, already used) | Sentinel-1 damage, blocked and candidate roads | Make `s1_confirmed`, `reported`, `manual` purple too (today they are red) |
| Galileo trust | Blue (`#2F5DA8`) | OSNMA track, "verified by Galileo" badges | Show FAILED as a hollow blue marker with ✖, not red |
| Infrastructure | Greys | Masts on air, power lines in views 1 and 3, fire stations not used by the plan | Fire-station pin from red to dark grey; mast off-air = black with slash, not red |
| Provenance badges | Existing badge colours | REAL / PARTIAL / INFERRED / SIMULATED | Keep, but smaller in map overlays |

Proposed risk ramp (to check, see below): `#F3EBDD` (<5 %), `#F6C88A` (5–25 %), `#EE9A4D` (25–50 %),
`#D2582F` (50–75 %), `#8E1F14` (>75 %).

Before merging the ramp: check it against the basemap in light and dark theme, and with a colour-vision
simulation (deuteranopia and protanopia in Chrome DevTools → Rendering → Emulate vision deficiencies).
Neighbouring steps must stay distinguishable; if two merge, change lightness, not hue. Keep `ramp()` in
`state.js` as the single source so the map, chart, list bars and report change together.

### 4.3 Symbol hierarchy and size by zoom

| Symbol | District zoom (< 11) | Village zoom (≥ 12) |
|---|---|---|
| Village | Disc 10–28 px by population; villages below 5 % and under 300 people at 35 % opacity (extend the existing `.lowrisk` rule from `.z-far` to all district views) | Same, plus name label for villages ≥ 25 % |
| Mast | 8 px dot: grey (on air), amber ring (on battery), black with slash (off air) | Today's 28 px tower badge with operator dot |
| Fire station | Hidden, except stations used by the plan in view 3 (16 px grey pin) | 24 px pin |
| Crew | 18 px teal bolt | 24 px teal bolt |
| Power line | View 2 only; segments with `p_fail` < 0.02 hidden at district zoom | All segments |

Draw order, top to bottom: selected village → labels → villages → crews → masts → stations → roads → lines.
Today `setZIndexOffset(p × 1000)` already puts risky villages on top; keep it.

### 4.4 Name the villages that matter

Label the 5 villages with the highest chance at the current hour directly on the map (white halo text, 14 px,
18 px in presentation mode). Labels update with the hour and avoid each other (skip a label that would overlap a
higher-ranked one). The audience can then follow the presenter ("Merkinė goes silent at T+13") without a popup.

Files: `map.js` (`paintMap`), `style.css`.

### 4.5 Give the district an edge

- Draw the Varėna municipality outline (from `municipalities.geojson`, already loaded for the national view)
  as a 2.5 px dark line, and dim everything outside it with a 35 % white mask (a polygon with a hole).
- In views 1–3 do not draw national layers at all. They belong to view 4.
- Fit the view to the district outline with a small padding; set `maxBounds` loosely so the map cannot be lost
  while panning during the demo.

Files: `map.js`, `national.js`.

### 4.6 Fix the basemap

A map without roads and names is the single biggest clarity problem, and it is outside our data.
Options, in order of preference (team decision, see §8):

1. Configure the CARTO key for the demo machine (`window.CASSINI_CARTO_KEY`) and use a light, low-label style.
2. Fall back to the OpenStreetMap standard tiles with a CSS filter (`grayscale(1) contrast(0.9) brightness(1.08)`)
   so the basemap stays quiet under our colours. Respect the OSM tile usage policy (attribution, low traffic;
   fine for a demo, not for a pilot) and check the policy before relying on it.
3. Ship a static, pre-rendered basemap image of the district (like the Sentinel-1 overlays) so the demo works
   offline.

Whatever we choose, move the "basemap unavailable" notice out of the map into the status banner, and only show it
when tiles actually fail.

### 4.7 Legend: small, contextual, one row per visible symbol

- Show only symbols that are visible in the current view; rebuild on view change (`renderLegend`).
- The risk ramp becomes one horizontal bar with three labels ("unlikely · 50 % · very likely"), not 5 rows.
- Maximum size about 200×160 px at 1920×1080; collapsible to a "Legend" pill; collapsed by default below 900 px.
- National entries only in view 4.

### 4.8 Overlays inside the map

- Crew-response HUD: only in view 3. Collapsed to a one-line pill ("25 / 25 generators on · ▶ Replay") until the
  replay runs; expanded during the replay, then collapses after 5 s.
- Story caption: bottom centre, above the timeline, never covering the district centre.
- Nothing except zoom buttons, legend, HUD and caption sits on the map. The view switcher sits in the map header,
  not on the map.

## 5. Page layout

### 5.1 Map above the fold

- At 1366×768 the map must start within the top 160 px and fill at least 60 % of the viewport height.
- "What is this?" becomes a one-line strip under the header ("See which villages could lose 112 after a storm,
  and how repair crews help. · How it works ▸"). The three steps move into a dismissible popover. The dismissed
  state is remembered in `localStorage`.
- Header: brand, scenario chip, Story mode, LT, Printable report. Move Live nodes, theme and the municipality
  picker into a "⋯" menu; style the picker like the other buttons.

### 5.2 Presentation mode

A mode for the projector, entered with `#present=1` in the URL or the `F` key, left with `Esc`.

```
┌──────────────────────────────────────────────────────────────────────────┐
│ 112 Blackout Forecaster · Varėna, storm of 22 Aug 2026          LT  ⋯    │
├──────────────────────────────────────────────────────┬───────────────────┤
│ [1 Who loses 112] [2 Why] [3 Crews] [4 Lithuania]    │  PEOPLE WITHOUT   │
│                                                      │  112 NOW          │
│                                                      │     994           │
│                 MAP  (≈ 75 % width)                  │  [INFERRED]       │
│                                                      │ ───────────────── │
│      Merkinė ●            ● Marcinkonys              │  PEAK WITH PLAN   │
│                                                      │  1,582 → 263      │
│                                                      │ ───────────────── │
│ ┌──────────────── caption ─────────────────┐         │  mini chart       │
│ │ T+12 h · <story caption for this hour>   │ legend  │  0 ──────── 36 h  │
│ └──────────────────────────────────────────┘         │                   │
├──────────────────────────────────────────────────────┴───────────────────┤
│ ▶ ━━━━━━●━━━━━━━━━━━━━━━  T+12 h · 23 Aug 00:00   [Without | With plan]  │
└──────────────────────────────────────────────────────────────────────────┘
```

(Numbers in the sketch are today's `web/data` values at T+12, for illustration only; the page reads them from
`meta.json`.)

- Hides the intro strip, lower panels, export buttons, keyboard hint and the bottom navigation.
- Minimum font sizes: body 18 px, captions 24 px, headline number 64 px.
- Right rail shows at most 2 numbers and the chart. The provenance badge of each number sits next to it.
- Keys: `Space` play, `←/→` hour, `1–4` views, `P` plan, `S` story, `C` crew replay, `Esc` leave.
- Clicking a village still opens its popup and the EWSS card (as a right-rail card, not the lower panel), because
  the pitch shows the warning.

Files: `index.html`, `style.css` (a `.present` class on `<body>`), `app.js`, `urlstate.js`, `story.js`, `i18n.js`.

### 5.3 Side panel (normal mode)

- Two KPI cards, not four: "People without 112 now" and "Villages likely cut off". Masts without power and crews
  in time move into view-specific places (mast count in the view-1 legend line, crews in the view-3 HUD).
- The plan box shows two lines: peak without plan → with plan, and people kept connected. P10/P50/P90, refuel and
  failure assumptions move behind "How sure are we? ▸", which opens the existing detail.
- The national box shows only in view 4.

## 6. Numbers: one figure per claim

| Claim | Headline figure (everywhere) | Where the alternatives live |
|---|---|---|
| People without 112 at the shown hour | Expected value from `p_series` (today's `sPeople`) | — |
| Peak people without 112, no plan / with plan | `meta.peak_people_without_112` (mean) | Percentiles in "How sure are we?" and the Data tab |
| People kept connected by the plan | `meta.people_kept_connected` (re-simulation) | The planner estimate (`people_value` sum) only in the Crews tab, labelled "planner estimate" |
| People-hours avoided | `meta.people_hours_avoided_0_36` | — |

Rules:
- Round people to whole numbers everywhere (today P90 shows `3,778.2`).
- Story captions, HUD, plan box, report and exports read the same `meta.json` keys, never a recomputed value.
- Every headline figure carries its badge (INFERRED / SIMULATED) in a compact form.
- Tell WP10 (through WP00, `docs/handoff/WP09.md`) that the pitch script should quote what the UI shows, since
  the current data differs from the numbers in `docs/PITCH.md`.

## 7. Other UI suggestions

1. **Timeline.** Put key moments (onset, first village silent, peak, crews arrive) as labelled ticks on the slider
   itself and remove the separate key-moment row; it saves a line and ties moments to time.
2. **Plan toggle next to the timeline.** "Without help | With plan" sits next to the play button, so the two
   controls the presenter uses most are together.
3. **Village popup.** Lead with one sentence built from the data: "<village>: <p> % chance of no 112 at T+<h> h.
   <n> masts nearby; it goes silent only if all of them lose power." Keep the rows below.
4. **Crews tab.** Replace 25 cards with a compact table (crew, mast, arrives, battery ends, margin, Galileo check),
   sorted by margin; keep the Gantt chart on top. Cards only when a row is opened.
5. **Data tab.** Start with a summary line ("12 layers measured, 9 inferred, 8 simulated") and the space-data
   chips; each provenance row collapsed to name + badge, details on click.
6. **Empty and loading states.** Keep the current ones; in presentation mode, show a full-screen "Loading
   forecast…" so a half-drawn map is never on the projector.
7. **Language.** Have a Lithuanian speaker review all new strings (all strings go through `tr()` in `i18n.js`).
8. **Printable report.** Use the same colour budget and the same headline figures (§6) so the PDF matches the
   demo.
9. **Optional, only if time remains:** a split view "Without help | With plan" at the same hour (two synced
   Leaflet maps). Strong visually, but it doubles the symbols on screen; build it only after P0 and P1.

## 8. Decisions the team must make

1. **Basemap source** for the demo machine (§4.6): CARTO key, filtered OSM tiles, or a static image.
2. **View names** in English and Lithuanian (§4.1); the drafts above need a native-speaker check.
3. **Whether view 4 (Lithuania) is in the 3-minute pitch** or only in Q&A.
4. **Risk ramp** after the colour-vision check (§4.2).

## 9. Implementation order

P0 must be done before the Demo Day freeze (`demoday-v1` in `docs/PLAN.md`). P1 and P2 only if P0 is merged and
checked on a projector.

| Priority | Task | Main files | Size |
|---|---|---|---|
| P0 | Map above the fold at 1366×768 (§5.1) | `index.html`, `style.css` | S |
| P0 | Basemap decision and fallback, notice moved out of the map (§4.6) | `map.js` | S |
| P0 | National layers off in district views; district outline and mask (§4.5) | `national.js`, `map.js` | M |
| P0 | One figure per claim, integer rounding, alternatives moved (§6, §5.3) | `panels.js`, `response.js`, `story.js` | M |
| P0 | Compact contextual legend; HUD collapsed outside the crew view (§4.7, §4.8) | `map.js`, `response.js`, `style.css` | M |
| P0 | Presentation mode (§5.2) | `index.html`, `style.css`, `app.js`, `urlstate.js` | M |
| P1 | Four views and story-mode wiring (§4.1) | `map.js`, `story.js`, `urlstate.js`, `i18n.js` | L |
| P1 | Colour budget and new risk ramp (§4.2) | `style.css`, `state.js`, `map.js`, `report.js` | M |
| P1 | Symbol size by zoom, mast dots, village labels (§4.3, §4.4) | `map.js`, `style.css` | M |
| P2 | Header "⋯" menu, timeline ticks, plan toggle placement (§5.1, §7) | `index.html`, `app.js`, `style.css` | S |
| P2 | Crews table, Data tab summary, popup sentence (§7) | `dispatch.js`, `panels.js`, `popup.js` | M |
| P2 | Report alignment (§7.8) | `report.js`, `report.html` | S |

Nothing here needs a change in `web/data/` or the pipeline. If a task turns out to need data (for example a
village → mast join for popups), request it from WP00 in `docs/handoff/WP09.md`; do not edit `web/data/`.

## 10. Acceptance checks

Run for every P0/P1 change, in light and dark theme, EN and LT:

1. **5-second test.** Show view 1 at T+peak to someone who has not seen the project for 5 seconds. They can say
   where it is, which area is worst, and what the colour means. Try it with two people before the pitch.
2. **Above the fold.** At 1366×768 and 1920×1080 the whole map and the timeline are visible without scrolling, in
   both normal and presentation mode.
3. **Symbol count.** No view shows more than 6 symbol types (count the legend rows).
4. **Coverage.** Legend, HUD and caption together cover less than 20 % of the map area, and none covers the
   district centre.
5. **Numbers.** On any one screen, no claim appears with two different values. Story captions match the side
   panel at the same hour.
6. **Honesty.** Every headline figure still has its provenance badge; SIMULATED items (batteries, EWSS broadcast,
   OSNMA spoof demo) are still labelled.
7. **Robustness.** With each optional file removed (`routes`, `alerts`, `nodes`, `osnma_track`, `depots`,
   `blocked_roads`, `national.json`), the page loads with no JavaScript errors and the affected view button is
   disabled.
8. **Regression.** `node web/assets/ui-check.cjs` passes (set `EDGE_PATH` to Chrome or Edge), extended with
   checks for the view switcher, presentation mode and the hash key `view`.
9. **Projector.** One run of the full pitch script on a real projector or a 1366×768 screen from 5 m; note every
   label that cannot be read.
