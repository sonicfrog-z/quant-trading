"""Phase 3B-3 §5 validation probe (TEMPORARY main.py).

The frozen Phase 1B algorithm is preserved byte-exact (30,290 B) in
catalyst300_frozen_main.py. This probe runs Catalyst300Live (frozen
decisions + live-ready plumbing) and adds PARAM-GATED validation hooks
ONLY (the production engine holds no test order path - P2):

- force_cb_preboot=trip|recover: simulates an intraday breaker action
  detected between deployment and the first 09:45 tick (P1 deadlock).
- block_monthly=1: blocks the first CAT300_LIVE_MONTHLY submission
  once (P3 step-once/retry decoupling).
- force_bar_stale=N: shifts the tracked daily-bar dates N days back
  before the first post-boot monthly decision (P5 freshness).
- force_missing_close=1: removes the sig-month QQQ cache close once
  and restores it on the next call (P5 cache-membership block).
Bootstrap case selection via parameter live_start=YYYYMMDD (default:
frozen start 2023-03-06 = Case A).

Targeted-acceptance hooks (all default OFF, reporting/blocking only):
- me_validator=1: C1 month-end session-completeness validator - a
  decision whose last delivered daily bar for IWB/QQQ/BIL predates
  that sig month's final tradeable session (per exchange hours) is
  BLOCKED (fails closed); plus a whole-window bar census
  (CAT300_ME_CENSUS) comparing delivered bar counts per
  (ticker, month) vs tradeable-day counts.
- me_tests=1: C2 boundary counters (CAT300_C2 md_calls / submits /
  early-late submission times; CAT300_C2_DAILY uniqueness).
- brokerage_models=1: C4 one-shot effective-model enumeration
  (CAT300_BM / CAT300_BM_SEC per ticker).
- export_g5=1 with export_from/export_to=YYYYMMDD: C5 daily rows
  "date,eq,cash,qqq_close,dgs3mo_yield" (one per trading day).
- c5_metrics=1: C5 in-run common-window metrics (CAT300_C5_N/E/Q/B).
"""
from AlgorithmImports import *
from datetime import date, datetime, timedelta
from catalyst300_live import Catalyst300Live
from catalyst300_perf import compute_stats
from catalyst300_g4b import G4B
from catalyst300_minprobe import MinProbe
from catalyst300_e1 import E1Controller, e1_subscribe, e1_replay


class LiveProbe(Catalyst300Live):

    def initialize(self):
        # 3D-2R R14: handler-chain defaults precede the live guard.
        self._g7_quiet = str(self.get_parameter("quiet_log", "")) == "1"
        self._e1_mode = False
        self._e1 = None
        self._g4b = None
        self._order_stats = {"submitted": 0, "filled": 0, "invalid": 0}
        self._fills = []
        self._live_fills = 0
        self._confirmed = {}
        self._live_invalid_recoverable = 0
        # 3C-0 A: ACTUAL-LIVE ENTRY GUARD - fail closed, unconditional
        # during Phase 3C; fires before parent initialization, research
        # dispatch, and test-injection paths. No parameter (including
        # deploy_authorized) may bypass it: no subscriptions, no
        # schedules, no orders; the deployment sits halted.
        if self.live_mode:
            self._p3c_live_block()
            return
        # RAW-minute mechanism probe (3C prereq 1): returns before
        # super() so the frozen engine is untouched; never trades.
        if str(self.get_parameter("mode", "")) == "minprobe":
            self._mode = "minprobe"
            self._g7_quiet = str(self.get_parameter("quiet_log", "")) == "1"
            self._minp = MinProbe(
                self,
                minute_only=str(self.get_parameter("minute_only", "")) == "1")
            return
        # 3C-0 B: deployment as-of must exist BEFORE the parent init
        # runs _replay (which reads _live_deploy_date in live mode).
        # Date form for month arithmetic; the full timestamp is
        # recorded and logged at decision boundaries (CAT300_P3C_TS).
        self._live_deploy_date = self.time.date()
        self._live_deploy_ts = self.time
        # Quiet-log filter for log-capped nodes: param quiet_log=1 drops
        # mid-stream CAT300_LIVE_* / CAT300_ORDER lines (identity evidence
        # for those runs is already banked via runtime-stat identity).
        self._g7_quiet = str(self.get_parameter("quiet_log", "")) == "1"
        # G7: daily-equity stats probe (param diag_g7=1). Set BEFORE
        # super(): bh modes return from initialize early.
        self._g7 = str(self.get_parameter("diag_g7", "")) == "1"
        self._g7_margin = 0.0
        self._g7_cash = float("inf")
        # 3C-0 D: bh/research modes return right after super(), before
        # the post-super probe block; every attr those probes' handlers
        # (on_data/on_end) touch must exist in every mode. Defaults
        # here; strategy/base modes overwrite these below.
        self._me_validator = False
        self._me_sess = {}
        self._me_bars = {}
        self._me_checks = 0
        self._me_blocks = 0
        self._me_block_eg = []
        self._me_obs = {}
        self._me_int_checks = 0
        self._me_int_blocks = 0
        self._me_int_eg = []
        self._me5 = False
        self._me5_from = 0
        self._me5_to = 0
        self._me5_q = {}
        self._me5_rf = {}
        self._me5_acct = {}
        self._me5_buf = []
        self._c5_metrics = False
        self._bm_log = False
        self._bm_done = False
        self._c2_test = False
        self._c2_submit = []
        self._c2_md = 0
        self._p3_block = False
        self._p3_blocked = False
        self._bar_stale = 0
        self._bar_stale_done = False
        self._miss_close = False
        self._miss_done = False
        self._miss_pending = False
        self._miss_val = None
        self._miss_sig = None
        self._g4b = None
        # Phase 3C E1: minute-R execution probe (modes e1a/e1b).
        # _e1_mode MUST exist before super() - _subscribe is called
        # during the frozen initialize.
        self._e1_mode = str(self.get_parameter("mode", "")) \
            in ("e1a", "e1b")
        self._e1 = None
        # G6-R2: brokerage matrix probe. Must run BEFORE super()
        # (security init); no engine file sets a brokerage model, so
        # nothing overrides it. Test-scaffold only (disclosed).
        if str(self.get_parameter("brokerage", "")) == "alpaca":
            self.set_brokerage_model(AlpacaBrokerageModel())
        super().initialize()
        if self._e1_mode:
            # live.py skips its strategy-branch init for non-strategy
            # modes; replicate the live-critical parts (config guard,
            # deploy anchor, daily 09:45 tick: boot + CB queue drain).
            self._live_deploy_date = self.time.date()
            self._live_config_guard()
            # Series B probe: param-gated buffer override (disclosed;
            # frozen 0.05 default untouched when absent).
            bp = str(self.get_parameter("buffer_pct", ""))
            if bp:
                self.settings.free_portfolio_value_percentage = float(bp)
            self.schedule.on(self.date_rules.every_day("QQQ"),
                             self.time_rules.at(9, 45), self._live_tick)
            # 3C E2: e2 batches; 3D-1: d3=1 D3Controller; 3D-2:
            # d4=1 D4Controller (d3 branch then unreachable).
            if str(self.get_parameter("d4", "")) == "1":
                from catalyst300_d4 import D4Controller
                self._e1 = D4Controller(self)
            elif str(self.get_parameter("d3", "")) == "1":
                from catalyst300_d3 import D3Controller
                self._e1 = D3Controller(self)
            elif str(self.get_parameter("e2", "")) == "1" or \
                    str(self.get_parameter("e2_scen", "")):
                from catalyst300_e2 import E2Controller
                self._e1 = E2Controller(self)
            else:
                from catalyst300_e1 import E1Controller
                self._e1 = E1Controller(self)
            # Section 9 evidence: chunked daily NAV/RF emitter
            # (observational only; bypasses the B-MICRO log cap).
            if str(self.get_parameter("nav_log", "")) == "1":
                from catalyst300_navlog import NavLog
                self._navlog = NavLog(self)
            return
        if self._mode not in ("strategy", "base"):
            return
        a = str(self.get_parameter("force_cb_preboot", ""))
        if a == "trip":
            # Trip the FSM through its own API with a synthetic deep
            # close (0.80x stretch high) so the state survives the daily
            # _cb_active refreshes, then mirror EXACTLY what the frozen
            # daily on_data does after a trip: refresh the mirror and
            # queue the action via the live _cb_act override.
            action = self._cb.on_close(0.80 * self._cb.stretch_high, True)
            self._cb_active = self._cb.active
            self._cb_act(action)
            self.log(f"CAT300_TEST_FORCE_CB_PREBOOT trip action={action} "
                     f"active={self._cb.active} "
                     f"trip_high={self._cb.trip_high:.4f} "
                     f"queued={self._cb_queued}")
        elif a == "trip_hold":
            # Same as "trip" but the stretch high is first raised to
            # 1.5x the current high, so the trip high is 1.5x and no
            # real March-2023 close can reach the 0.90x recovery level:
            # the FSM stays ACTIVE through the boot tick, forcing the
            # boot re-derivation down the CAOS:1.0 override path.
            self._cb.on_close(1.5 * self._cb.stretch_high, True)
            action = self._cb.on_close(0.84 * self._cb.stretch_high, True)
            self._cb_active = self._cb.active
            self._cb_act(action)
            self.log(f"CAT300_TEST_FORCE_CB_PREBOOT trip_hold action={action} "
                     f"active={self._cb.active} "
                     f"trip_high={self._cb.trip_high:.4f} "
                     f"queued={self._cb_queued}")
        self._p3_block = str(self.get_parameter("block_monthly", "")) == "1"
        self._p3_blocked = False
        n = str(self.get_parameter("force_bar_stale", ""))
        self._bar_stale = int(n) if n.isdigit() else 0
        self._bar_stale_done = False
        self._miss_close = str(self.get_parameter("force_missing_close",
                                                  "")) == "1"
        self._miss_done = False
        self._miss_pending = False
        self._miss_val = None
        self._miss_sig = None
        # C1: month-end session-completeness validator + bar census
        # (param-gated, default OFF; hook blocks decisions only when
        # the last delivered bar predates the sig month's final
        # tradeable session - the case the 7-day policy admits).
        self._me_validator = str(self.get_parameter("me_validator",
                                                    "")) == "1"
        self._me_sess = {}       # (t, sig) -> final tradeable session
        self._me_bars = {}       # (t, ym) -> [bar count, first bar date]
        self._me_checks = 0
        self._me_blocks = 0
        self._me_block_eg = []
        # C5: common-window daily export + in-run QQQ metrics.
        self._me5 = str(self.get_parameter("export_g5", "")) == "1"
        self._c5_metrics = str(self.get_parameter("c5_metrics",
                                                  "")) == "1"
        v = str(self.get_parameter("export_from", "")) or "0"
        self._me5_from = int(v) if v.isdigit() else 0
        v = str(self.get_parameter("export_to", "")) or "0"
        self._me5_to = int(v) if v.isdigit() else 0
        self._me5_q = {}         # date -> QQQ adjusted close
        self._me5_rf = {}        # date -> DGS3MO annual yield (pct)
        self._me5_acct = {}      # date -> (eq, cash)
        self._me5_buf = []       # packed export rows (C5R| lines)
        # C4: effective-model enumeration (one-shot).
        self._bm_log = str(self.get_parameter("brokerage_models",
                                              "")) == "1"
        self._bm_done = False
        # C2: decision/submission boundary counters.
        self._c2_test = str(self.get_parameter("me_tests", "")) == "1"
        self._c2_submit = []     # (datetime, tag)
        self._c2_md = 0
        # G4-B parity harness (probe-only; logs first at on_end).
        if str(self.get_parameter("g4b", "")) == "1":
            self._g4b = G4B(self)
        # G7 hook observational note: the frozen end hook already fills
        # self._daily / self._rf_daily via _capture_day on the live path;
        # this probe only adds margin/cash extremes and a compact end
        # stats line (no trading path).

    def log(self, message: str):
        if self._g7_quiet and (message.startswith("CAT300_LIVE_")
                               or message.startswith("CAT300_ORDER")):
            return
        super().log(message)

    def on_data(self, data):
        if self._mode == "live_blocked":
            return  # 3C-0 A: halted live - no handler activity.
        if self._mode == "minprobe":
            self._minp.on_data(data)
            return
        if self._e1_mode:
            self._e1.on_data(data)
            return
        super().on_data(data)
        if self._mode not in ("strategy", "base"):
            return
        if self._g7:
            self._g7_margin = max(self._g7_margin,
                                  self.portfolio.total_margin_used)
            self._g7_cash = min(self._g7_cash, self.portfolio.cash)
        # 3C-0 C: record the ACTUAL observation date of each monthly
        # close. Only a genuinely delivered daily bar dated the month's
        # final tradeable session (native exchange calendar) registers;
        # missing/incomplete/fill-forward observations cannot register.
        for t, sec in self._securities.items():
            if data.contains_key(sec.symbol):
                bar = data[sec.symbol]
                if bar is None:
                    continue
                d = bar.end_time.date()
                ym = d.year * 100 + d.month
                if d == self._me_last_session(t, ym):
                    self._me_obs[(t, ym)] = d
        if self._me_validator:
            # C1 census: count genuine daily bars per (ticker, month);
            # end-of-run comparison vs each_tradeable_day proves the
            # final-session close IS the last session of the month.
            for t, sec in self._securities.items():
                if data.contains_key(sec.symbol):
                    bar = data[sec.symbol]
                    if bar is None:
                        continue
                    d = bar.end_time.date()
                    ym = d.year * 100 + d.month
                    e = self._me_bars.get((t, ym))
                    if e is None:
                        self._me_bars[(t, ym)] = [1, d]
                    else:
                        e[0] += 1
        if self._me5 or self._c5_metrics:
            # C5 capture: QQQ adjusted close, DGS3MO obs, account state
            # at the daily slice (same timing as the frozen
            # _capture_day; intraday extremes not captured).
            symq = self._securities["QQQ"].symbol
            if data.contains_key(symq):
                qb = data[symq]
                if qb is not None:
                    self._me5_q[qb.end_time.date()] = float(qb.close)
            if self._dgs3mo is not None \
                    and data.contains_key(self._dgs3mo):
                pt = data[self._dgs3mo]
                self._me5_rf[pt.end_time.date()] = float(pt.value)
            d = self.time.date()
            self._me5_acct[d] = (self.portfolio.total_portfolio_value,
                                 self.portfolio.cash)
            if self._me5:
                ymd = d.year * 10000 + d.month * 100 + d.day
                if (not self._me5_from or ymd >= self._me5_from) \
                        and (not self._me5_to or ymd <= self._me5_to):
                    # Weekday 00:00 slices are yield-only duplicates of
                    # the 16:00 row (same-day obs) - skip them; weekend
                    # yield obs are kept (Sat rows). Holiday-dated obs
                    # are never read by compute_stats (rf is looked up
                    # on trading days only) - disclosed omission.
                    q = self._me5_q.get(d)
                    if self.time.hour == 0 and d.weekday() < 5 \
                            and q is None:
                        pass
                    else:
                        yv = self._me5_rf.get(d)
                        self._me5_buf.append("%s,%.2f,%.2f,%s,%s" % (
                            d.strftime("%Y-%m-%d"),
                            self._me5_acct[d][0],
                            self._me5_acct[d][1],
                            "" if q is None else "%.4f" % q,
                            "" if yv is None else "%.3f" % yv))
                        if len(self._me5_buf) >= 24:
                            self._me5_flush()
                elif self._me5_buf:
                    self._me5_flush()
        if self._bm_log and not self._bm_done:
            self._bm_done = True
            bm = self.brokerage_model
            self.log(f"CAT300_BM cls={type(bm).__name__} "
                     f"acct={bm.account_type}")
            for t, sec in self._securities.items():
                self.log(
                    f"CAT300_BM_SEC {t} fee={type(sec.fee_model).__name__}"
                    f" fill={type(sec.fill_model).__name__}"
                    f" slip={type(sec.slippage_model).__name__}"
                    f" settle={type(sec.settlement_model).__name__}"
                    f" bp={type(sec.buying_power_model).__name__}"
                    f" mir={type(sec.margin_interest_rate_model).__name__}")

    def _me5_flush(self):
        if self._me5_buf:
            self.log("C5R|" + "|".join(self._me5_buf))
            self._me5_buf = []

    def _p3c_live_block(self):
        """3C-0 A: unconditional fail-closed actual-live entry."""
        auth = str(self.get_parameter("deploy_authorized", ""))
        self._mode = "live_blocked"
        self._securities = {}
        self._full = False
        self._t5yie = None
        self._dgs3mo = None
        self._rf_daily = {}
        self._daily = []
        self._live_bar_date = {}
        self._test_injected = True
        self._live_boot_done = False
        self._live_paused = True
        self._live_hard_halt_reason = "phase 3c: actual-live entry disabled"
        self.log(f"CAT300_LIVE_HALT {self.time:%Y-%m-%d %H:%M:%S} "
                 f"reason=phase3c-live-entry-disabled "
                 f"deploy_authorized={auth!r} ignored-no-bypass")

    def on_order_event(self, oev):
        if self._e1_mode:
            self._e1.oev(oev)
        if self._g4b is not None:
            self._g4b.on_fill(oev)
        super().on_order_event(oev)

    def on_end_of_algorithm(self):
        if self._mode == "minprobe":
            self._minp.report()
            return
        if self._mode == "live_blocked":
            self.log("CAT300_LIVE_HALT_END " + self._live_hard_halt_reason)
            return
        if self._e1_mode:
            self._e1.report()
        if self._g4b is not None:
            self._g4b.report()
        self._me5_flush()
        if self._g7 and self._mode not in ("p2a2", "sl_tests"):
            stats = compute_stats(self._daily, self._rf_daily or None)
            if stats:
                self.log(
                    "CAT300_G7_STATS n=%d total=%.4f cagr=%.4f vol=%.4f "
                    "sharpe0=%.3f sharpe_rf=%.3f sortino=%.3f calmar=%.3f "
                    "maxdd_daily=%.4f maxdd_me=%.4f avg_invested=%.3f "
                    "margin_peak=%.2f cash_min=%.2f" % (
                        stats["n_days"], stats["total_return"],
                        stats["cagr"], stats["vol"], stats["sharpe0"],
                        stats["sharpe_rf"], stats["sortino"],
                        stats["calmar"], stats["maxdd_daily"],
                        stats["maxdd_month_end"], stats["avg_invested"],
                        self._g7_margin, self._g7_cash))
                self.log("CAT300_G7_EQ head " + "; ".join(
                    "%s:%.2f:%.2f" % (d, e, h)
                    for d, e, h in self._daily[:3]))
                self.log("CAT300_G7_EQ tail " + "; ".join(
                    "%s:%.2f:%.2f" % (d, e, h)
                    for d, e, h in self._daily[-3:]))
        if self._mode in ("strategy", "base"):
            self.log(f"CAT300_ME_INT checks={self._me_int_checks} "
                     f"blocks={self._me_int_blocks} "
                     + ("; ".join(self._me_int_eg[:4])
                        if self._me_int_eg else "no-blocks"))
        if self._me_validator and self._mode in ("strategy", "base"):
            mis = []
            yms = sorted({ym for _, ym in self._me_bars})
            # The final month is partial by run boundary (bars stop at
            # the end date); it is excluded from the completeness check.
            for t in self._securities:
                for ym in yms[:-1]:
                    e = self._me_bars.get((t, ym))
                    if e is None:
                        continue
                    cnt, first = e
                    y, m = divmod(ym, 100)
                    ny, nm = (y + 1, 1) if m == 12 else (y, m + 1)
                    start = max(first, date(y, m, 1))
                    end = date(ny, nm, 1) - timedelta(days=1)
                    exp = len(list(Time.each_tradeable_day(
                        self._securities[t], start, end)))
                    if cnt != exp:
                        mis.append(f"{t}:{ym}:{cnt}!={exp}")
            self.log(f"CAT300_ME_CENSUS months={len(yms)} "
                     f"tickers={len(self._securities)} "
                     f"mismatches={len(mis)} "
                     + (" ".join(mis[:10]) if mis else "complete"))
            self.log(f"CAT300_ME_SUM checks={self._me_checks} "
                     f"blocks={self._me_blocks} "
                     + ("; ".join(self._me_block_eg[:4])
                        if self._me_block_eg else "no-blocks"))
        if self._c2_test and self._mode in ("strategy", "base"):
            ts = [t for t, _ in self._c2_submit]
            early = sum(1 for t in ts
                        if t.hour < 9 or (t.hour == 9 and t.minute < 45))
            late = sum(1 for t in ts
                       if t.hour > 16 or (t.hour == 16 and t.minute > 0))
            if ts:
                self.log(f"CAT300_C2 md_calls={self._c2_md} "
                         f"submits={len(ts)} early={early} late={late} "
                         f"tmin={min(ts):%H:%M} tmax={max(ts):%H:%M}")
            ds = [d for d, _, _ in self._daily]
            if ds:
                self.log(f"CAT300_C2_DAILY rows={len(ds)} "
                         f"uniq={len(set(ds))} d0={ds[0]} d1={ds[-1]}")
        if self._c5_metrics and self._mode in ("strategy", "base"):
            common = sorted(set(self._me5_q)
                            & {d for d, _, _ in self._daily})
            if common:
                self.log(f"CAT300_C5_N acct={len(self._daily)} "
                         f"qqq={len(self._me5_q)} common={len(common)} "
                         f"d0={common[0]} d1={common[-1]}")
                days_q = [(d, self._me5_q[d], self._me5_q[d])
                          for d in common]
                sq = compute_stats(days_q, self._rf_daily or None)
                se = compute_stats(self._daily, self._rf_daily or None)
                if sq:
                    self.log("CAT300_C5Q " + self._fmt5(sq))
                if se:
                    self.log("CAT300_C5E " + self._fmt5(se))
                e_by = {d: e for d, e, _ in self._daily}
                re_ = [e_by[common[i]] / e_by[common[i - 1]] - 1.0
                       for i in range(1, len(common))]
                rq = [self._me5_q[common[i]] / self._me5_q[common[i - 1]]
                      - 1.0 for i in range(1, len(common))]
                n = len(re_)
                me_ = sum(re_) / n
                mq = sum(rq) / n
                cov = sum((a - me_) * (b - mq)
                          for a, b in zip(re_, rq)) / (n - 1)
                vare = sum((a - me_) ** 2 for a in re_) / (n - 1)
                varq = sum((b - mq) ** 2 for b in rq) / (n - 1)
                beta = cov / varq if varq else float("nan")
                corr = (cov / (vare * varq) ** 0.5
                        if vare and varq else float("nan"))
                self.log(f"CAT300_C5B n={n} beta={beta:.4f} "
                         f"corr={corr:.4f} me_mean={me_:.6f} "
                         f"q_mean={mq:.6f}")
        super().on_end_of_algorithm()

    def _fmt5(self, s: dict) -> str:
        return ("n=%d total=%.4f cagr=%.4f vol=%.4f sharpe0=%.3f "
                "sharpe_rf=%.3f sortino=%.3f calmar=%.3f "
                "maxdd_daily=%.4f maxdd_me=%.4f avg_invested=%.3f" % (
                    s["n_days"], s["total_return"], s["cagr"], s["vol"],
                    s["sharpe0"], s["sharpe_rf"], s["sortino"],
                    s["calmar"], s["maxdd_daily"], s["maxdd_month_end"],
                    s["avg_invested"]))

    def _me_last_session(self, t: str, sig: int):
        """Final tradeable session of the sig month per exchange hours."""
        key = (t, sig)
        if key not in self._me_sess:
            y, m = divmod(sig, 100)
            end = self._month_end(sig)
            if not isinstance(end, datetime):
                end = datetime(end.year, end.month, end.day)
            days = list(Time.each_tradeable_day(self._securities[t],
                                                datetime(y, m, 1), end))
            self._me_sess[key] = days[-1].date() if days else None
        return self._me_sess[key]

    def _live_data_ready(self, sig: int, check_cache: bool = True):
        """C1 validator: blocks a decision whose last delivered daily
        bar for a required ticker predates the sig month's FINAL
        tradeable session (cache would hold an earlier-session close).
        bd > ls (decision made in a later month, cache side already
        guarded by the frozen 7-day policy) passes."""
        missing, no_px = super()._live_data_ready(sig, check_cache)
        if check_cache:
            # 3C-0 C (production-default, not param-gated): month-end
            # SIGNAL integrity. The decision-relevant sig-month close
            # must have been observed from a genuine daily bar dated the
            # month's final tradeable session. Separate concern from
            # execution-price freshness (super's 7-day policy) and FRED
            # availability (super's T5YIE freshness).
            self._me_int_checks += 1
            for t in ("IWB", "QQQ", "BIL"):
                obs = self._me_obs.get((t, sig))
                ls = self._me_last_session(t, sig)
                if obs is None or ls is None or obs != ls:
                    reason = f"{t}:me_integrity(obs={obs},last={ls})"
                    missing.append(reason)
                    self._me_int_blocks += 1
                    self._me_int_eg.append(f"{self.time.date()} {reason}")
        if check_cache and self._me_validator:
            self._me_checks += 1
            for t in ("IWB", "QQQ", "BIL"):
                bd = self._live_bar_date.get(t)
                ls = self._me_last_session(t, sig)
                if bd is None or ls is None or bd < ls:
                    reason = f"{t}:me_session(bd={bd},last={ls})"
                    missing.append(reason)
                    self._me_blocks += 1
                    self._me_block_eg.append(
                        f"{self.time.date()} {reason}")
        return missing, no_px

    def _subscribe(self, ticker: str):
        if self._e1_mode:
            e1_subscribe(self, ticker)
            return
        super()._subscribe(ticker)

    def _execute(self, targets: dict, tag: str) -> bool:
        if self._e1_mode:
            return self._e1.execute(targets, tag)
        self._c2_submit.append((self.time, tag))
        if tag in ("CAT300_LIVE_BOOT", "CAT300_LIVE_MONTHLY"):
            # 3C-0 B: full timestamps at decision boundaries. Tag is
            # sanitized so the quiet_log filter (which drops lines
            # containing CAT300_LIVE_) cannot suppress this evidence.
            self.log(f"CAT300_P3C_TS {self.time:%Y-%m-%d %H:%M:%S} "
                     f"tag={tag.replace('CAT300_LIVE_', '')} "
                     f"deploy={self._live_deploy_date} "
                     f"deploy_ts={self._live_deploy_ts:%Y-%m-%d %H:%M:%S}")
        if self._p3_block and tag == "CAT300_LIVE_MONTHLY" \
                and not self._p3_blocked:
            self._p3_blocked = True
            self.log(f"CAT300_TEST_BLOCK_MONTHLY {self.time.date()}")
            return False
        return super()._execute(targets, tag)

    def _monthly_decision(self):
        self._c2_md += 1
        if self._miss_pending:
            # One-shot restore: the block evidence is banked, the next
            # tick must be able to conclude the decision.
            self._me_closes["QQQ"][self._miss_sig] = self._miss_val
            self._miss_pending = False
        if self._live_boot_done and not self._bar_stale_done \
                and self._bar_stale \
                and self._live_completed_ym() > self._live_sig_done:
            d = self.time.date() - timedelta(days=self._bar_stale)
            for t in ("IWB", "QQQ", "BIL"):
                self._live_bar_date[t] = d
            self._bar_stale_done = True
            self.log(f"CAT300_TEST_FORCE_BAR_STALE {self.time.date()} "
                     f"-{self._bar_stale}d")
        if self._miss_close and not self._miss_done and self._live_boot_done \
                and self._live_completed_ym() > self._live_sig_done:
            sig = self._live_completed_ym()
            self._miss_val = self._me_closes["QQQ"].pop(sig, None)
            self._miss_sig = sig
            self._miss_done = True
            self._miss_pending = True
            self.log(f"CAT300_TEST_FORCE_MISSING_CLOSE {self.time.date()} "
                     f"sig={sig}")
        super()._monthly_decision()


# Phase 3C E1: route the replay through the ADJUSTED-forced override
# (class-level bind; call sites are Python-side, C#-dispatch safe).
LiveProbe._replay = e1_replay
