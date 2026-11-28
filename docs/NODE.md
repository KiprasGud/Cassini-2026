# WP08 — Village Resilience Node (Teltonika Integration)

## 1. Purpose
In the baseline 112 Blackout Forecaster model, mast battery autonomy is **SIMULATED** (`2–12 h`, uniform random). A **village resilience node** placed at a community hall, eldership office, fire station, or care home reports real AC mains status and backup battery percentage over cellular/GNSS telemetry. That gives emergency coordinators live ground-truth blackout detection and replaces guessed battery durations with measured drain curves.

Every telemetry message follows Contract C08 in [docs/CONTRACTS.md](CONTRACTS.md). Simulated messages are always explicitly tagged `"simulated": true` and never presented as real measurements.

## 2. Contract C08 Schema & Endpoints

### Message JSON (`POST /node` & `data/processed/nodes.json`)
```json
{
  "node_id": "N001",
  "lon": 24.18306,
  "lat": 54.16133,
  "mains": false,
  "battery_pct": 64.5,
  "ts_utc": "2026-08-22T15:00:00Z",
  "osnma": "UNKNOWN",
  "simulated": true,
  "village_id": "V001",
  "village_name": "Merkinė",
  "source": "simulator"
}
```
- Required fields: `node_id` (`str`), `lon` (`float`), `lat` (`float`), `mains` (`bool`), `battery_pct` (`0..100`), `ts_utc` (ISO-8601 UTC).
- Optional fields: `osnma` (`AUTHENTICATED|UNAUTHENTICATED|FAILED|UNKNOWN`), `simulated` (`bool`), `village_id`, `village_name`, `source`, `voltage_v`. The server does not accept `simulated: false` as proof of a real reading.
- `data/processed/nodes.json` stores a JSON array with the **latest timestamp per `node_id`** (out-of-order older packets are ignored).

### HTTP Endpoints (`node/server.py`, stdlib only)
- Set `NODE_KEYS_JSON` on the server to a JSON object mapping each node ID to its own private secret, for example `{"N001":"<unique-secret>"}`. Each POST must carry that node's `Authorization: Bearer <secret>`. Provision the matching `NODE_TOKEN` only to that node, or use `NODE_KEYS_JSON` for the local multi-node simulator. Rotate a compromised node's key independently. Never commit secrets. An explicitly enabled legacy local-demo mode (`NODE_ALLOW_SHARED_TOKEN=1` and `NODE_TOKEN`) cannot isolate devices.
- Messages dated after server UTC time are rejected. Correct clock synchronization is needed.
- Authentication does not prove a physical measurement. An explicit `simulated: false` is rejected; messages without that claim are stored as unverified (`simulated: true`, `source: "unverified telemetry"`). `load_nodes()` marks unverified data `PARTIAL`. Real-device verification and an explicit `UNVERIFIED` UI state remain future work.
- Requests are limited to 64 KiB and 120 per node per rolling minute; invalid telemetry gets a generic error. Accepted readings, including out-of-order arrivals, are retained in a SQLite file beside `nodes.json`, limited to the latest 1,000 arrivals per node. `GET /history?node_id=N001` returns the history. History is not yet charted or used for battery calibration; avoid presenting it as a validated autonomy estimate.
- `POST /node` — validate and store a C08 JSON message.
- `POST /node/teltonika` — map a Teltonika RutOS `Data to Server` / `Event Juggler` JSON payload (`serial`/`device_name`, `gps_lon`/`lon`, `gps_lat`/`lat`, `din1` digital input, `ain1`/`voltage_v`) into C08 format; the server marks it unverified until device identity is established.
- `GET /nodes` — return the latest-per-node JSON array (CORS-enabled for `web/index.html`).
- `GET /health` — return `{"ok": true, "nodes": <count>}`.

## 3. Quickstart Commands

Start the receiving server:
```powershell
$env:NODE_TOKEN = '<set-a-private-shared-token>'
$env:NODE_KEYS_JSON = '{"N001":"<unique-secret>"}'
python -m node.server --host 127.0.0.1 --port 8080 --out data/processed/nodes.json
```
Set the same `NODE_TOKEN` in each sender's terminal. The built-in server uses HTTP; use a trusted network or a TLS-terminating proxy when traffic leaves localhost.

Run the storm simulator for the 5 highest-priority Varėna villages (`web/data/villages.geojson`):
```powershell
python -m node.sim --nodes 5
# Or stream live steps into the running server:
python -m node.sim --nodes 5 --url http://127.0.0.1:8080/node --delay 0.5
```

Run the real-device fallback client (reads OS AC mains & battery status on Windows/Linux/macOS):
```powershell
python -m node.device --node-id NODE-LIVE-01 --lon 24.18306 --lat 54.16133 --url http://127.0.0.1:8080/node --interval 2
```

## 4. Teltonika Hardware Integration (M2)

### Recommended Hardware
1. **Primary unit: Teltonika RUT956** (industrial dual-SIM LTE Cat 4 router):
   - **Cross-operator resilience:** Dual-SIM failover switches automatically between two mobile operators (e.g. Telia + Tele2/Bitė) if one mast loses backhaul or power first.
   - **Built-in GNSS:** Supports GPS, GLONASS, BeiDou, **Galileo**, and QZSS for node location.
   - **Power & I/O:** 9–30 VDC input (< 2 W idle, < 7 W max); 4-pin power connector has a non-isolated Digital Input (`0–5/6 V` low, `8–30 V` high), plus 10-pin I/O with dry/isolated Digital Inputs and a `0–24 V` Analog Input for direct battery voltage monitoring.
2. **Budget alternative: Teltonika RUT241** (single-SIM LTE Cat 4, `< 6.5 W` max, 1× Digital Input on the 4-pin power socket, no built-in GNSS — static `lon`/`lat` configured in the JSON template).

### Wiring Overview
```text
AC 230V Mains ──┬──► 12V Wall PSU ──► DI1 (Digital Input: 12V = HIGH/mains ON, 0V = LOW/mains OFF)
                │
                └──► Mini DC-UPS / Charger ──► 12V LiFePO4 Battery ──┬──► RUT956 4-pin Power (9-30 VDC)
                                                                     └──► AIN1 (0-24V Analog Input: battery V)
```
When municipal AC mains drops, the 12 V wall PSU output falls to `0 V` (`din1 = 0`), while the DC-UPS / LiFePO4 battery keeps the RUT956 powered for > 24 h so it can immediately transmit the outage event over whichever mobile operator still has signal.

### RutOS WebUI Configuration
- **Periodic telemetry (`Services → Data to Server`):**
  - Reference: https://wiki.teltonika-networks.com/view/RUT956_Data_to_Server
  - Add collection → Data source `Input/Output` + `GPS` (or `Custom` JSON format):
    ```json
    {"node_id":"%serial%","lon":%gps_lon%,"lat":%gps_lat%,"din1":%din1%,"ain1":%ain1%,"ts_utc":"%utc_time%"}
    ```
  - Protocol: `HTTP(S)`, Method: `POST`, URL: `http://<server-host>:8080/node/teltonika`, Interval: `60` s.
- **Instant outage alert (`Services → Event Juggler`):**
  - References: https://wiki.teltonika-networks.com/view/RUT956_Event_Juggler and https://wiki.teltonika-networks.com/view/RUT956_Input/Output
  - Event type: `Input state falling` on `DI1` (`din1` drops from `1` to `0` when AC mains fails).
  - Action: `HTTP request` (`POST`) to `http://<server-host>:8080/node/teltonika` with custom JSON payload.

### Laptop / Raspberry Pi Fallback (No Teltonika Device Needed)
`python -m node.device` reads local AC line status and battery percentage directly via Windows `GetSystemPowerStatus`, Linux `/sys/class/power_supply/*`, or macOS `pmset -g batt`, emitting `"simulated": false`.

## 5. 30-Second Live Pitch Demo Choreography (M2)
1. Terminal 1 runs `python -m node.server --host 127.0.0.1 --port 8080`.
2. Terminal 2 runs `python -m node.device --node-id NODE-KAUNAS-DEMO --lon 24.18306 --lat 54.16133 --village-id V001 --village-name "Merkinė" --url http://127.0.0.1:8080/node --interval 2`.
3. Show `GET /nodes` (or the map layer): node shows `mains: true` (`MAINS_ON`) and its battery percentage. The server labels the message unverified as described above.
4. **Unplug the laptop/UPS AC power cable live on stage.**
5. Within 2 seconds, `node.device` prints `ON_BATTERY`, POSTs `mains: false` to `/node`, and `data/processed/nodes.json` updates live.

## 6. Pilot Kit Bill of Materials & Municipal Install Guide (M3)

*Note: Indicative EU retail component price ranges below are planning estimates and must be confirmed with Teltonika / hardware distributors for municipal procurement.*

| Component | Recommended Spec | Purpose | Indicative Unit Cost (EUR) |
|---|---|---|---|
| Industrial LTE Router | Teltonika RUT956 (dual-SIM + GNSS) | Dual-operator telemetry & GPS/Galileo fix | ~230–280 |
| Budget Alt. Router | Teltonika RUT241 (single-SIM, fixed coords) | Lower-cost deployments where GNSS not needed | ~120–150 |
| 12 V DC UPS + Battery | 12 V LiFePO4 pack (10–20 Ah) + charger | Keeps node alive 24–48 h after AC outage | ~70–120 |
| Mains Sense PSU | Din-rail / plug-in 12 V DC PSU on raw AC | Drives Digital Input `DI1` (`12 V` = mains OK) | ~10–15 |
| Enclosure & Mount | IP65 polycarbonate box + DIN rail + SMA stub | Wall mount in utility room / hall | ~25–40 |
| M2M Dual SIMs | 2× low-bandwidth IoT SIMs (distinct MNOs) | Cross-operator 112/backhaul redundancy | ~2–4 / month |
| **Total Kit (RUT956)** | — | **Complete field-ready node** | **~335–455 EUR** |
| **Total Kit (RUT241)** | — | **Budget field node** | **~225–325 EUR** |

### 5-Step Municipal Installation Checklist
1. **Site selection:** Mount in a municipality building (eldership office, community hall, volunteer fire station, or care home) inside a high-priority village identified by the forecaster.
2. **SIM & APN setup:** Insert two SIM cards from different Lithuanian operators (e.g. Telia + Bitė or Tele2) in the RUT956 so telemetry survives single-operator mast loss.
3. **Power & sense wiring:** Plug the 12 V DC UPS into the wall outlet to power the router, and wire the separate unbacked 12 V sense PSU to `DI1` (`8–30 V` = mains present).
4. **Configure `Data to Server` + `Event Juggler`:** Point both to `https://<municipality-collector>/node/teltonika` with heartbeat every `60 s` and instant trigger on `DI1` falling edge.
5. **Acceptance test:** Flip the room breaker off for 10 s; verify `GET /nodes` transitions to `"mains": false`, then restore power. Device identity remains unverified by the shared-token server.

## 7. Honesty & Known Limits
- `node.sim` generates **synthetic** storm telemetry (`"simulated": true`); `load_nodes()` tags it `SIMULATED` in `blackout.sources.note()`.
- Physical Teltonika RUT956 / RUT241 hardware has **not** yet been bench-tested in-repo; the `/node/teltonika` adapter and RutOS instructions are built against published Teltonika Wiki documentation and should be verified on a loaned unit before pilot deployment.
- `node.device` has been verified on a live local Windows host; Linux `/sys/class/power_supply` and macOS `pmset` paths are standard-library implementations verified by inspection.
