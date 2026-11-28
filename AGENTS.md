# Rules for every agent and teammate working in this repo

You are one of ~10 agents working **in parallel without talking to each other**. These rules are what make
that safe. Read this file, then `docs/CONTRACTS.md`, then **only your own brief** in `docs/workpackages/`.

## 1. Find your work package
Your task names a work package `WPxx` (see the table in `docs/PLAN.md`). Your brief is
`docs/workpackages/WPxx-*.md`. It lists: goal, files you own, files you may read, the contract you must
meet, milestones and acceptance tests. Nothing else is your job.

## 2. File ownership is absolute
- **Edit only files listed under "You own" in your brief.** Create new files only inside your own paths.
- Every other file is read-only for you — including `run_pipeline.py`, `config.py`, `web/data/*`,
  `README.md`, `requirements.txt`. Only **WP00 (integrator)** wires modules into the pipeline.
- Need a change in a file you don't own? Write it in your hand-off note (`docs/handoff/WPxx.md`, see §6).
  Do not make the change yourself, not even "a one-line fix".

## 3. Work on your own branch
```
git switch -c wp/<xx>-<slug>          # e.g. wp/03-masts
# ... work, commit often ...
git fetch origin && git rebase origin/main
git push -u origin wp/<xx>-<slug>     # then open a PR titled "WPxx: <what>"
```
Never push to `main`. Never force-push someone else's branch. If a rebase conflicts in a file you don't own,
you broke rule 2 — drop that change.

## 4. Build against the contract, not against other people's code
- Your module must work **standalone**: when its inputs are missing it returns `None` (or documented
  fallback) and the pipeline keeps running with the old behaviour.
- Read shared settings from `config.py` (paths, `BBOX`, `METRIC_CRS`, `SEED`, storm dates). Put **your own**
  constants at the top of **your own** module; WP00 may move them into `config.py` later.
- Internal geometry CRS is `EPSG:3346` (metres). Anything written to `web/` is `EPSG:4326`.
- Register every data layer you produce with `blackout.sources.note(layer, STATUS, source, detail)` where
  STATUS ∈ `REAL | PARTIAL | INFERRED | SIMULATED`. **Never label simulated data as real.**

## 5. Prove it works
- Add tests under `tests/test_<your_module>.py` using tiny fixtures you create under
  `tests/fixtures/wpxx/` (no network, < 1 MB, run in < 30 s): `python -m pytest tests/test_<module>.py -q`
- Provide a CLI: `python -m blackout.<module>` (or your package's entry point) that runs on the real data in
  `data/raw/` and prints what it produced.
- Paste the acceptance-test output into your PR description.

## 6. Hand-off note (required with every PR)
Create/update `docs/handoff/WPxx.md` using the template in `docs/handoff/README.md`: what you built, how to
call it, what WP00 must change to wire it in (exact code), known limits, and anything you need from another
WP. This is the **only** channel between work packages.

## 7. Honesty and safety
- No secrets in the repo (keys go in `.env`, which is gitignored). The repo is **public**.
- No fabricated numbers or citations. Every external fact in docs gets a URL.
- Don't download multi-GB data into the repo; commit only small, area-cropped files (< 25 MB) and say so.
- Data licences: OSM (ODbL, attribute), Copernicus (attribute), OpenCelliD (CC BY-SA, must be credited
  visibly if used).

## 8. Environment
Python 3.12. `pip install -r requirements.txt`. On Windows with a deep folder path, create the venv at a
short path (`uv venv C:\venvs\cassini`) — long paths break numpy wheels.
