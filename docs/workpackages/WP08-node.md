# WP08 — Village resilience node (Teltonika special prize)

**Context.** Battery autonomy per mast is SIMULATED (2–12 h). A "village resilience node" — a Teltonika
router/tracker with battery at a community hall or care home — reports mains loss and battery level, giving
the model real data and giving the pitch a physical object. Teltonika (Kaunas strategic sponsor) offers a
€1,000 special prize.

**You own:** `node/**` (new: device script, receiving server, simulator), `tests/test_node.py`,
`docs/NODE.md`, `docs/handoff/WP08.md`.
**Read only:** `config.py`, `docs/CONTRACTS.md` (C08), `web/data/villages.geojson` (to place nodes).

## Contract C08
`POST /node` JSON `{node_id, lon, lat, mains, battery_pct, ts_utc, osnma?}` → server keeps latest per node in
`data/processed/nodes.json`. Simulator messages carry `"simulated": true`.

## M1 (Sat 20:00)
1. `node/server.py`: minimal HTTP server (standard library or FastAPI — add nothing to requirements; if you
   need a package, list it in the hand-off note) that validates and stores messages.
2. `node/sim.py --nodes 5`: places nodes at the 5 highest-priority villages and plays a storm (mains off at
   T+1 h, battery draining linearly).
3. Tests: schema validation, latest-per-node logic.

## M2 (Tue 12:00)
- Real device if Teltonika lends one (ask at the venue): configure its HTTP/MQTT data sender, or read its
  digital input for "mains lost" (document the exact device model and settings in `docs/NODE.md`).
  Fallback: Raspberry Pi/laptop with a USB power bank reading its own battery state.
- 30-second demo choreography for the pitch: unplug the node → map shows "on battery".

## M3 — kit bill of materials and price (router, battery, enclosure, optional satellite backup), install
guide for a municipality.

**Acceptance:** simulator + server produce valid `nodes.json`; device path documented; nothing simulated is
presented as real.
