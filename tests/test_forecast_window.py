"""download/get_forecast.py: storm window, ensemble share and status rules (offline, synthetic series)."""
import datetime as dt
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "download"))
import get_forecast as gf  # noqa: E402

ISSUED = dt.datetime(2026, 12, 1, 0)
TIMES = np.arange(np.datetime64("2026-12-01T00"), np.datetime64("2026-12-08T00"), np.timedelta64(1, "h")).astype("datetime64[ns]")


def gusts(peak_at=None, peak=25.0):
    g = np.full(len(TIMES), 8.0)
    if peak_at is not None:
        g[peak_at:peak_at + 6] = peak
    return g


def test_window_centres_on_first_storm_hour():
    keep, onset = gf.storm_window(TIMES, gusts(30), ISSUED)
    assert onset == 30
    kept = np.flatnonzero(keep)
    assert kept[0] == 30 - gf.PRE_H and len(kept) == gf.HOURS


def test_calm_forecast_keeps_next_48_h():
    keep, onset = gf.storm_window(TIMES, gusts(None), ISSUED)
    assert onset is None
    assert np.flatnonzero(keep)[0] == 0 and keep.sum() == gf.HOURS


def test_window_never_starts_before_issue():
    keep, onset = gf.storm_window(TIMES, gusts(2), ISSUED)
    assert onset == 2 and np.flatnonzero(keep)[0] == 0


def test_ensemble_fallback_centres_window():
    keep, onset = gf.storm_window(TIMES, gusts(None), ISSUED, fallback=100)
    assert onset is None and np.flatnonzero(keep)[0] == 100 - gf.PRE_H


def test_member_share_and_ensemble_onset():
    members = np.full((10, len(TIMES)), 10.0)
    members[:3, 50:55] = 22.0     # 3 of 10 members reach storm strength at hour 50
    members[3, 150] = 21.0        # 1 more, outside a window around hour 50
    keep = np.zeros(len(TIMES), bool)
    keep[44:92] = True
    p_win, p_any = gf.member_share(members, keep)
    assert p_win == 0.3 and p_any == 0.4
    assert gf.ensemble_onset(members) == 50
    assert gf.member_share(None, keep) == (None, None)


def test_status_rules():
    assert gf.storm_status(12, 0.8, 0.9) == "warning"
    assert gf.storm_status(12, None, None) == "warning"       # no ensemble: trust the deterministic onset
    assert gf.storm_status(12, 0.3, 0.4) == "watch"           # onset soon but uncertain
    assert gf.storm_status(90, 0.9, 0.9) == "watch"           # beyond 48 h
    assert gf.storm_status(None, 0.0, 0.2) == "watch"         # ensemble only
    assert gf.storm_status(None, 0.0, 0.04) == "calm"
    assert gf.storm_status(None, None, None) == "calm"


def test_axis_and_crop_align():
    lats = gf.axis(53.8, 56.5)
    assert np.allclose(np.diff(lats), gf.STEP)
    li, _ = gf._crop(lats, lats, (54.0, 54.0, 54.6, 54.6))
    assert lats[li][0] <= 54.0 and lats[li][-1] >= 54.6
