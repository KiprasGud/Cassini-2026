# Status board (maintained by WP00 after every merge window)

The full plan is in [PLAN.md](PLAN.md); each work package's task list is in [workpackages/](workpackages/).

**Hard deadlines:** feature freeze **Sun 29 Nov 11:00** · Taikai submission **Sun 29 Nov 14:30** (closes 15:00) ·
EU Demo Day **Wed 2 Dec**.

| WP | Owner | M1 | M2 | M3 | Merged into main | Layer status in app |
|---|---|---|---|---|---|---|
Status as of Sat 28 Nov ~03:30 (branch `wp/00-integrator`, which wires every WP below that has a branch).

| WP | Owner | M1 | M2 | M3 | Merged into main | Layer status in app |
|---|---|---|---|---|---|---|
| WP00 Integrator | | ◐ CI, smoke tests, wiring done; PR pending | ☐ | ☐ | baseline | — |
| WP01 Galileo OSNMA | | ☑ sample run real; phone log pending | ☐ | ☐ | branch `wp/01-osnma` | osnma: PARTIAL (real check, not a crew device); spoof demo: SIMULATED |
| WP02 Environment | | ◐ code + tests; ERA5 needs CDS account | ☐ | ☐ | branch `wp/02-environment` | wind: PARTIAL (LHMT stations), soil: SIMULATED, onset: REAL (LHMT), forest: PARTIAL |
| WP03 Masts | | ◐ code + tests; OpenCelliD needs token | ☐ | ☐ | branch `wp/03-masts` | masts: PARTIAL (91 OSM masts, no operators) |
| WP04 Grid | | ☑ | ☐ | ☐ | ☑ PR #2 | feeders: INFERRED (41/91 topological) |
| WP05 Sentinel-1 | | ◐ in progress | ☐ | ☐ | | s1_change: REAL (70 m, unvalidated, post-event) |
| WP06 Calibration | | ☑ plan audit | ☐ | ☐ | branch `wp/06-calibration` | calibration: INFERRED; plan peak 1,006 → 71 (LHMT station wind) |
| WP07 EWSS | | ◐ in progress | ☐ | ☐ | | ewss_alerts: SIMULATED (no CAMF bits yet) |
| WP08 Node | | ☑ (no hardware test) | ☐ | ☐ | ☑ PR #1 | battery: SIMULATED (node override wired, no live node) |
| WP09 Web | | ☑ assets + report | ☐ | ☐ | on main | — |
| WP10 Business | | ◐ honesty pass in progress | ☐ | ☐ | | — |

## Things only a human can do
- Record a ≥ 30 min GnssLogger log outdoors (WP01).
- Sign in to CDS / OpenCelliD / CLMS and put keys in `.env` (WP02, WP03).
- Ask RRT and Teltonika mentors in person (WP10, WP08).
- Submit on Taikai (WP10).
