"""Phase 3C E2 section 9: compact daily NAV/RF evidence logger.

The B-MICRO node persisted-log cap (~20-25k chars from stream start)
cuts every on_end summary, so final statistics cannot be read from
the tail of a normal run. NavLog is an observational-only scheduled
emitter: each trading day at 15:59 ET (after the close-marking daily
bars; scheduled events are not market-hours-guarded - P3B-1 fact) it
logs one compact line CAT300_NAV date equity rf for the configured
date window. Chunked runs (nav_from/nav_to) keep each window's total
output inside the cap; the windows concatenate into a complete daily
NAV + RF series for offline standardized stats (CAGR, daily maxDD,
vol, beta, Sharpe rf=0 / historical rf, avg/min cash).

The emission never touches trading, sizing, or timing. RF is the
DGS3MO daily accrual already captured by the frozen engine
(a._rf_daily); days without a fresh observation carry the last known
value forward (disclosed; forward-fill is applied identically in the
offline aggregation).
"""
from AlgorithmImports import *
from datetime import datetime, timedelta


def _d(s):
    return datetime.strptime(s, "%Y-%m-%d").date()


class NavLog:

    def __init__(self, a):
        self._a = a
        f = str(a.get_parameter("nav_from", ""))
        t = str(a.get_parameter("nav_to", ""))
        self._lo = _d(f) if f else None
        self._hi = _d(t) if t else None
        self._last_rf = 0.0
        self._n = 0
        self._skipped = 0
        q = a._securities["QQQ"].symbol
        a.schedule.on(a.date_rules.every_day(q),
                      a.time_rules.at(15, 59), self._eod)
        a.log(f"CAT300_NAVLOG_INIT lo={self._lo} hi={self._hi}")

    def _eod(self):
        a = self._a
        d = a.time.date()
        if self._lo is not None and (d < self._lo or d > self._hi):
            self._skipped += 1
            return
        r = a._rf_daily.get(d)
        if r is not None:
            self._last_rf = r
        self._n += 1
        a.log(f"CAT300_NAV {d:%y%m%d} {a.portfolio.total_portfolio_value:.0f} "
              f"{self._last_rf:.5f} "
              f"{a._securities['QQQ'].price:.2f}")

    def report(self):
        a = self._a
        a.log(f"CAT300_NAVLOG_END emitted={self._n} skipped={self._skipped} "
              f"rf_days={len(a._rf_daily)}")
