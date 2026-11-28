# Running the forecaster operationally

This page is for the people who run the Mobile Signal Blackout Forecaster before real storms: duty officers at fire
and rescue services, municipal emergency staff, and their IT support. The 22 Aug 2026 storm stays in the product as a
past event, to show and check the model. Day-to-day use is the **live forecast**.

## What it does every run
1. It fetches the weather forecast for the next 7 days for all of Lithuania (`download/get_forecast.py`). This is
   one Open-Meteo forecast grid plus the 51-member ECMWF ensemble.
2. It decides the storm status of each of the 60 municipalities. A storm here means wind gusts of 20 m/s or more.

   | Status | Meaning |
   |---|---|
   | **Warning** | Storm-strength gusts start within 48 h, and at least half of the ensemble members agree |
   | **Watch** | A storm is forecast later than 48 h, or is less certain (at least 5 of 51 members show one) |
   | **Calm** | No storm is expected |

3. For every municipality on warning or watch (and every one with `--all`) it runs the full model on that forecast.
   The result says:
   - which villages are likely to lose mobile signal, and when
   - which fire-station crew should take a generator to which mast, and by what time
4. It publishes the run to `web/data/forecast/<run>/`. The map opens the newest run by default. `index.json` keeps the
   last 20 runs.

## One-time setup
```powershell
uv venv C:\venvs\cassini; C:\venvs\cassini\Scripts\activate; pip install -r requirements.txt
$env:CASSINI_AREAS_ROOT = "C:\cassini\areas"      # short path on Windows (260-character limit)
python download/prepare_areas.py                  # crop national inputs into one folder per municipality
```

## Run the forecast
```powershell
python run_forecast.py            # fetch + run the warning/watch municipalities + publish (1-5 min)
python run_forecast.py --all      # also run calm municipalities, so every one can be opened (about 5 min, 4 workers)
python serve.py                   # open http://127.0.0.1:8765
```

## Run it automatically every 6 hours
New model forecasts appear about 4 times a day, so a run every 6 h is enough. Change the paths to match your install.

**Windows (Task Scheduler):**
```powershell
schtasks /Create /TN "MobileSignalForecast" /SC HOURLY /MO 6 /ST 01:30 /F /TR "cmd /c set CASSINI_AREAS_ROOT=C:\cassini\areas&& C:\venvs\cassini\Scripts\python.exe C:\path\to\Cassini-2026\run_forecast.py --all >> C:\cassini\forecast.log 2>&1"
```

**Linux (cron):**
```
30 1,7,13,19 * * *  cd /opt/cassini && CASSINI_AREAS_ROOT=/opt/cassini/areas .venv/bin/python run_forecast.py --all >> /var/log/cassini-forecast.log 2>&1
```

Runs never overlap: a second run, or a re-plan from `serve.py`, stops at once while
`data/processed/forecast_runs/run.lock` is held. A lock whose process has ended, or that is older than 3 h, counts as
stale and is taken over. A run never deletes a published run: a second run in the same hour goes to `<run>-2`, and
`latest.json` switches only when the new run is complete. If the weather fetch fails, the last run stays live and
`index.json → last_attempt` records the error; the map shows it with the age of the live run. Each municipality's log
is in `data/processed/forecast_runs/<run>/<slug>.log`.

## Using the map every day
- **⟳ Forecast now** (header, works without `serve.py` too): fetches the newest Open-Meteo forecast and ensemble for
  all of Lithuania in the browser (about 2 s) and updates the status and the 7-day weather of every municipality. It
  does not re-run the blackout model in the browser: villages and crews stay from the last run and are labelled so.
  With `serve.py` it then runs `run_forecast.py --all` (about 5 min) and reloads on the new run.
- **All Lithuania** (first entry of the municipality list, `#m=lt`): the national map coloured by forecast status,
  the national box, and a table of every municipality with its windiest day, peak gust, rain and temperature. A calm
  day opens here.
- **7-day weather** (Villages tab, always shown): per day strongest gust (orange from 15 m/s, red from 20 m/s), mean
  wind, rain and temperature range, in local time.

## Using the map in a storm
- **Header pill**: Calm / Watch / Warning for the municipality shown, with the storm start in local time and the share
  of ensemble forecasts that show a storm.
- **Villages tab**:
  - *Municipalities hit first*: Lithuania sorted by status, first expected loss of signal and peak; click a row to
    open that municipality.
  - *Villages cut off first*: sorted by when each village is likely to lose signal; switch to *Most likely* to sort
    by chance instead.
- **Action plan tab**:
  - One card per crew, with its jobs in order: leave time, arrival, when the mast battery runs out, the latest
    departure that still makes it, people served, and roads that may be blocked by trees.
  - *Print orders* and *Copy as text* give you the plan to hand out.
- **Your resources** (needs `serve.py`):
  - Enter the crews and generators each station really has, plus when crews can leave and how long generator fuel
    lasts.
  - Press *Re-plan*. The real model runs again with your numbers (about 20 s), saves the plan under
    `web/data/plans/<id>/` and compares it with the standard plan.
- **⟳ Forecast now** with `serve.py` runs `run_forecast.py --all` from the page.

## How much to trust it
- The forecast wind and soil are labelled **INFERRED**, not REAL. A forecast is not an observation.
- Sentinel-1 is not used for a forecast, because there is no satellite image of the future.
- Battery life, crews per station and mast-to-feeder links keep the assumptions in `docs/MODEL.md` unless you enter
  your own. Entered values are labelled "operator-entered".
- Every number on the map is the model's expected value. Confirm with the duty officer before sending crews.

## Security
`serve.py` has no login and listens only on `127.0.0.1` by default. `--host 0.0.0.0` opens it to the local network;
use that only on a trusted network, or put an authenticating reverse proxy in front of it. The server does the
following:
- It checks every input. Depot names must exist in that municipality, and the allowed ranges are 0–20 crews and
  generators, 0–12 h before crews leave, and 1–72 h of fuel.
- It runs only `run_pipeline.py` and `run_forecast.py`, without a shell, and only one model run at a time (shared
  lock with scheduled runs).
- POSTs must be `application/json` from the map page itself (matching Host/Origin; a loopback Host when bound to
  127.0.0.1), so another web site open in the operator's browser cannot start runs.

`web/data/forecast/` and `web/data/plans/` are local outputs and are not committed (`.gitignore`).

Weather data by Open-Meteo.com (CC BY 4.0).
