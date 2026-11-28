"""download/get_forecast.daily_summary: local-day grouping of the 7-day weather (offline, synthetic series)."""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "download"))
import get_forecast as gf  # noqa: E402

# 1 Dec 2026 10:00 UTC .. 3 Dec 23:00 UTC; Vilnius is UTC+2 in winter, so local days start at 22:00 UTC
TIMES = np.arange(np.datetime64("2026-12-01T10"), np.datetime64("2026-12-04T00"),
                  np.timedelta64(1, "h")).astype("datetime64[ns]")


def test_days_follow_vilnius_midnight():
    n = len(TIMES)
    gust = np.full(n, 10.0)
    gust[TIMES == np.datetime64("2026-12-01T22")] = 30.0   # 00:00 local on 2 Dec
    rain = np.full(n, 0.5)
    temp = np.linspace(-5, 5, n)
    d = gf.daily_summary(TIMES, gust, np.full(n, 4.0), rain, temp)
    assert [r["date"] for r in d] == ["2026-12-01", "2026-12-02", "2026-12-03", "2026-12-04"]
    assert d[0]["gust_max"] == 10.0 and d[1]["gust_max"] == 30.0
    assert d[0]["partial"] and not d[1]["partial"] and d[-1]["partial"]   # 12:00-23:59 and 00:00-01:59 local
    assert d[1]["hours"] == 24 and d[1]["precip_mm"] == 12.0 and d[1]["wind_mean"] == 4.0
    assert d[1]["t_min"] < d[1]["t_max"]


def test_missing_variables_give_none_not_nan():
    d = gf.daily_summary(TIMES, np.full(len(TIMES), 7.0))
    assert d[1]["gust_max"] == 7.0
    assert d[1]["precip_mm"] is None and d[1]["t_min"] is None and d[1]["wind_mean"] is None


def test_all_nan_day_is_dropped():
    g = np.full(len(TIMES), np.nan)
    g[-2:] = 5.0
    d = gf.daily_summary(TIMES, g)
    assert [r["date"] for r in d] == ["2026-12-04"]
