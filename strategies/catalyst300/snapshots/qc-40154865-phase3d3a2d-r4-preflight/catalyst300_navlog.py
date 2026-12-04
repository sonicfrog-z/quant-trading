"""Phase 3C E2 section 9 + 3D-2R: compact daily NAV/RF evidence logger.

3D-2R revision (reporting-only, disclosed; trading untouched - log()
and the schedule are observational):

- Packed emission: one CAT300_NAVR line per 24 rows in the form
  "yymmdd,eq,cash|..." (session-end 15:59 ET equity and cash). The
  original one-line-per-day CAT300_NAV payload (date equity rf qqq)
  is replaced by the packed form; the QQQ and DGS3MO columns are
  deliberately dropped from the rows because both are path-independent
  market data already banked in the Phase 3C C5 dataset (W1b-W8,
  877 rows: date,eq,cash,qqq,dgs3mo). RF still enters the stats.
- The window (nav_from/nav_to) gates EMISSION only; every session is
  still collected into self._rows, so the last window run of a config
  can emit the full-run standardized statistics.
- At the window end (first session date >= nav_to) the scheduled-event
  path emits CAT300_NAVSTAT - catalyst300_perf.compute_stats over the
  collected session-end series with the frozen DGS3MO daily-accrual
  rf - and CAT300_NAVLOG_END. (3D-2R finding: wrapping the instance's
  on_end_of_algorithm BREAKS LEAN's end-of-run dispatch entirely -
  N3b 9a507f77 emitted no end-of-run line at all, not even the
  unconditional flush - so the wrapper was removed and the class-level
  on_end is left untouched.) Insurance: nav_stats=1 re-emits
  cumulative NAVSTAT on the first session of each quarter.
- When nav_quiet=1, a.log is additionally wrapped to suppress every
  non-allowlisted line. Rationale (measured): the d4 path's mid-run
  controller evidence - CAT300_D3_DAILY_INTEGRITY fires on every
  month-end (9 lines x ~112 B) plus the CAPSAFE/E2/D4 decision-day
  families (~1.2 kB per decision day) - exhausts the B-MICRO
  persisted cap (~11-12 kB; R-D4R-NORMAL 376ebaea's stream ends
  2023-07-03) before ANY end-of-run line can persist. That evidence
  is already banked from the regression runs; the export runs keep
  only the allowlisted end-of-run families (CAT300_NAV*, CAT300_G7*,
  T2END, CAT300_D4_END, CAT300_D3_END, CAT300_E1_END, CAT300_E2_END)
  plus any line emitted before this module is constructed
  (CAT300_D4_INIT/CAT300_D3_INIT).

Original semantics retained: each trading day at 15:59 ET (after the
close-marking daily bars; scheduled events are not market-hours
guarded - P3B-1 fact) one compact row for the configured date window.
Chunked runs (nav_from/nav_to) keep each window's total output inside
the cap; the windows concatenate into a complete daily series.
RF is the DGS3MO daily accrual already captured by the frozen engine
(a._rf_daily); days without a fresh observation carry the last known
value forward (disclosed; applied identically in the on-end stats
which use a._rf_daily with compute_stats' own forward-fill).
"""
from AlgorithmImports import *
from datetime import datetime
from catalyst300_perf import compute_stats

def _d(s):
    return datetime.strptime(s, "%Y-%m-%d").date()


class NavLog:

    def __init__(self, a):
        self._a = a
        f = str(a.get_parameter("nav_from", ""))
        t = str(a.get_parameter("nav_to", ""))
        self._lo = _d(f) if f else None
        self._hi = _d(t) if t else None
        self._stats = str(a.get_parameter("nav_stats", "")) == "1"
        self._last_rf = 0.0
        self._n = 0
        self._skipped = 0
        self._buf = []
        self._rows = []          # (date, eq, eq-cash) full-run collection
        self._pm = None          # prev (y, m) for month-start flush
        a._navlog = self
        # NOTE (3D-2R finding): the previous revision wrapped the
        # instance's on_end_of_algorithm. N3b (9a507f77) proved LEAN does
        # NOT dispatch OnEndOfAlgorithm through a Python instance
        # attribute assigned after construction - the wrapper silenced
        # the ENTIRE end-of-run path (no flush, no NAVSTAT, no
        # NAVLOG_END, and the class on_end's G7/D4_END lines never ran
        # either). The wrapper is removed; end-of-run output now comes
        # from the proven scheduled-event path when the session date
        # reaches nav_to.
        self._ended = False
        self._bench = {}         # date -> QQQ ADJUSTED close (D+1 feed)
        # 3D-3A-2D (directive section 4): the nav_quiet a.log wrapper is
        # REMOVED - normal safety logs are never suppressed. Sampling
        # moves from the fixed 15:59 clock time to after_market_close:
        # exchange-relative, so early closes sample at the actual close.
        q = a._sec_qqq.symbol
        a.schedule.on(a.date_rules.every_day(q),
                      a.time_rules.after_market_close(q), self._eod)
        a.log(f"CAT300_NAVLOG_INIT lo={self._lo} hi={self._hi} "
              f"stats={self._stats} quiet=removed "
              f"sample=after_market_close")

    def _eod(self):
        a = self._a
        d = a.time.date()
        r = a._data.rf_accrual(d)
        if r is not None:
            self._last_rf = r
        eq = a.portfolio.total_portfolio_value
        ca = a.portfolio.cash
        self._rows.append((d, eq, eq - ca))
        ym = (d.year, d.month)
        first_of_month = ym != self._pm
        self._pm = ym
        if self._lo is not None and (d < self._lo or d > self._hi):
            self._skipped += 1
        else:
            self._n += 1
            self._buf.append(
                f"{d:%y%m%d},{eq:.2f},{ca:.2f}")
            if len(self._buf) >= 24:
                self._flush()
        if first_of_month:
            # Persist the partial buffer at every month boundary so a
            # window's tail rows survive a stream cut mid-run.
            self._flush()
        if self._stats and first_of_month and d.month in (1, 4, 7, 10):
            # Quarterly fallback NAVSTAT (wrapper-failure insurance).
            self._stat()
        if self._hi is not None and d >= self._hi and not self._ended:
            # Window end reached: final full-run stats + END line via
            # the proven scheduled-event path (class on_end untouched).
            self._ended = True
            self._stat()
            self._a.log(f"CAT300_NAVLOG_END emitted={self._n} "
                        f"skipped={self._skipped} rows={len(self._rows)} "
                        f"bench={len(self._bench)} "
                        f"rf_days={len(self._a._data._rf_daily)}")

    def _flush(self):
        if self._buf:
            self._a.log("CAT300_NAVR " + "|".join(self._buf))
            self._buf = []

    def _stat(self):
        a = self._a
        rf = a._data._rf_daily or None   # private read: disclosed
        st = compute_stats(self._rows, rf)
        if st:
            self._a.log(
                "CAT300_NAVSTAT n=%d total=%.4f cagr=%.4f vol=%.4f "
                "sharpe0=%.3f sharpe_rf=%.3f sortino=%.3f calmar=%.3f "
                "maxdd_daily=%.4f maxdd_me=%.4f avg_invested=%.3f "
                "rf_missing=%d"
                % (st["n_days"], st["total_return"], st["cagr"],
                   st["vol"], st["sharpe0"], st["sharpe_rf"],
                   st["sortino"], st["calmar"], st["maxdd_daily"],
                   st["maxdd_month_end"], st["avg_invested"],
                   st["rf_missing"]))
        if self._bench:
            bdays = sorted(self._bench)
            bst = compute_stats(
                [(d, self._bench[d], 0.0) for d in bdays], rf)
            if bst:
                self._a.log(
                    "CAT300_NAVQ n=%d d0=%s d1=%s cagr=%.4f vol=%.4f "
                    "sharpe0=%.3f sharpe_rf=%.3f maxdd_daily=%.4f"
                    % (bst["n_days"], bst["start_date"],
                       bst["end_date"], bst["cagr"], bst["vol"],
                       bst["sharpe0"], bst["sharpe_rf"],
                       bst["maxdd_daily"]))

    def note_bench(self, d, close):
        """Capture one matched QQQ ADJUSTED close (fed at D+1 09:35)."""
        self._bench[d] = close

    def report(self):
        self._flush()
        if self._stats:
            self._stat()
        self._a.log(f"CAT300_NAVLOG_END emitted={self._n} "
                    f"skipped={self._skipped} rows={len(self._rows)} "
                    f"bench={len(self._bench)} "
                    f"rf_days={len(self._a._data._rf_daily)}")
