# Model and assumptions

## 1. Line failure risk (per ~1 km segment)
```
z = RISK_INTERCEPT (−5.5) + 3.0·forest + 0.20·(gust − 20 m/s) + 0.6·soil_wetness + 0.25·elevation_z
p_fail = sigmoid(z) × voltage_factor × length_factor
```
- `forest`: share of the 30 m corridor that is forest (CLMS Tree Cover Density; OSM forest as fallback).
- `gust`: ERA5 peak 10 m gust at the segment; the hour of the peak is the failure onset.
- `voltage_factor`: LV/MV 1.0, MV 0.9, HV 0.25, EHV 0.1 — transmission corridors are wide and cleared.
- Slopes are set by judgement; the intercept is calibrated so the peak expected share of masts off air is
  ~13 %, matching the 22 Aug 2026 national figure (~800 of ~6,000 base stations). Intercept −6 → 9 %,
  −5 → 17 %, −4.5 → 23 %. **Next: backtest per municipality on ESO outage records.**
- Post-storm correction: if Sentinel-1 shows > 3 dB change along > 30 % of a segment, p_fail ≥ 0.8.

## 2. Masts
- Sites: OpenCelliD cells per operator clustered within 250 m; coverage radius = median cell range
  (1.5–10 km). Fallbacks: OSM masts, then a synthetic 3-operator layout.
- Feeder: each mast depends on its 5 nearest segments within 3 km (proxy for its distribution feeder).
- Battery autonomy: uniform 2–12 h (published range). Restoration: lognormal, median 20 h (assumption).

## 3. Monte Carlo (300 runs, 0–48 h, 30 min steps)
For each run: segments fail with p_fail at their onset hour (+0–1 h); a mast loses grid when any feeder
segment fails; it goes off air at `loss + battery` and comes back at restoration.
A **village is without 112** when *every* mast covering it — any operator — is off air
(EU 112 calls can use any available network).

Outputs per village: P(no 112) per hour, P(within 12 h / 24 h), median start hour, expected hours without
112. Priority = population × vulnerability (×2 near care homes/hospitals) × P(24 h) ÷ start hour.

## 4. Dispatch
- Value of a mast = people who depend on it, shared between the masts covering them.
- Crews start at OSM fire stations at T+1 h; greedy assignment by value ÷ arrival time, bonus for arriving
  before the mast's median battery deadline; up to 3 jobs per crew; 30 min set-up.
- Routing on OSM drivable roads (osmnx travel times) minus blocked roads (Sentinel-1 change, or forest roads
  next to high-risk lines when no imagery).
- Galileo OSNMA: real result from `osnma/run_osnma.py` on recorded data; crew C2 shows a scripted
  "FAILED — possible spoofing" for the demo.

## 5. EWSS warning
Villages with P(24 h) ≥ 50 % get a CAMF-like warning (LT/EN) naming the nearest community hall / fire
station. Simulated — EWSS is not operational, and fields are not bit-encoded to the CAMF spec yet.
