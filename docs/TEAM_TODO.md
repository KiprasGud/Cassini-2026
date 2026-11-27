# Team to-do (submission Sun 29 Nov 15:00 — freeze features Sun 11:00)

## Saturday
- [ ] Everyone: clone repo, `pip install -r requirements.txt`, `python download/get_osm.py`,
      `python download/get_dem.py`, `python run_pipeline.py`, open the map.
- [ ] Confirm the study area: did the 22 Aug 2026 storm hit Varėna district hard (LRT/ESO news)?
      If not, change `BBOX`/`AREA_NAME` in `config.py`. Check `get_osm.py` prints a real power-line length.
- [ ] Set the real storm onset (`STORM_START_UTC`) from LHMT/news.
- [ ] Sentinel-1: find pass dates, set `config.py`, run `download/get_s1.py`.
- [ ] ERA5: `.cdsapirc` + `download/get_era5.py` (queue can be slow — start early).
- [ ] OpenCelliD: `download/get_cells.py`.
- [ ] CLMS Tree Cover Density + GHSL population: manual downloads (docs/DATA.md).
- [ ] Galileo: record GnssLogger 30 min outdoors; `python osnma/run_osnma.py --sample` then `--gnsslogger`.
- [ ] Mentoring — ask **RRT**: is there a public mast/coverage map? would they mandate cross-operator
      reporting? would operators pay for a resilience audit?
- [ ] Mentoring — ask **Teltonika**: loan router for the "village resilience node"? does its GNSS use Galileo?
- [ ] Ask organisers: Peace & Resilience data notebook? extra CDSE quota? Kinéis/ATT credits?

## Sunday
- [ ] Re-run pipeline with all real data; screenshot the map at T+0, T+6, T+12.
- [ ] Record a 3-min backup demo video.
- [ ] 2-page summary: problem (Aug 2026 numbers), solution, EU space data table (README), business model,
      team roles. Submit on Taikai with the Kaunas location tag and Challenge 2 category **by 14:30**.

## Stretch (only if everything above is done)
- [ ] Teltonika node: script that posts "mains lost / on battery %" to replace a simulated battery.
- [ ] Encode one EWSS message to real CAMF bits from the GSC spec.
- [ ] Backtest: compare predicted silent villages with news reports of villages without signal.
