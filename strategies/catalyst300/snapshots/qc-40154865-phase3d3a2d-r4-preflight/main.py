"""Catalyst 300 composition entry point - Phase 3D-3A-2C.

Composition of the corrected production core: this file owns the
DataLayer (catalyst300_data), the SignalEngine (catalyst300_signals,
frozen p1c semantics) and the RebalanceController (catalyst300_execution,
S1-S7 corrected). The frozen engine module (catalyst300_frozen_main)
supplies ONLY the fee/slippage models and is not in the trading path.

Architecture decisions (documented for review):
- Minute-only RAW subscriptions for the 9 tickers (E1 architecture;
  MINPROBE proved a same-symbol daily+minute dual subscription collapses
  to one transport stream). Minute bars feed the controller's
  120-second px freshness/consistency gates via record_minute_bar; the
  ADJUSTED daily signal history is fed by explicit batched history
  (DataLayer.feed_daily, ADJUSTED forced per request) at 09:35 ET,
  D+1 convention (current session excluded by feed_daily).
- Monthly decisions fire from the 09:45 ET tick on the first session
  where a new month-end signal exists (latest_signal_ym /
  needs_processing; P3 step-once with a fail-closed data_ready pause).
- Bootstrap: replay establishes the effective target WITHOUT executing
  obsolete replay actions; the first data-ready tick registers it as a
  monthly intent (sig=REPLAY_LAST, info=None; confirm() therefore
  appends a None ledger row - disclosed).
- Breaker events are fed from the 09:35 daily history (frozen daily
  close semantics), drained at the 09:45 tick and registered with the
  S6 event_key so repeated notification mints no new budget/horizon.
- Fail-closed live guard: this composition HALTS on live entry
  (paper/live deployment is a separate, later phase).
"""

from AlgorithmImports import *

from catalyst300_data import DataLayer
from catalyst300_signals import SignalEngine
from catalyst300_execution import RebalanceController
from catalyst300_models import BpsFeeModel, BpsSlippageModel
from catalyst300_exec_predicates import (close_review, has_pending_work,
                                         invalidate_authority)


def run_boundary_tests(log=print):
    """Directive Section 5: 8 S-boundary checks. validate.py fold-in:
    the 25-file project cap blocks a separate module (disclosed)."""
    from datetime import datetime, date
    from catalyst300_exec_tests import Res, FakeSymbol, _harness, _att
    from catalyst300_exec_predicates import (completion,
                                             hist_conflict,
                                             cross_conflict)
    from catalyst300_execution import ExecutionBatch, ExecutionLeg
    from catalyst300_data import DataLayer
    r = Res(log)

    def b1():
        b = ExecutionBatch(202303, {"QQQ": 0.5})
        b.sells_planned = b.buys_planned = True
        ob = ExecutionBatch(202302, {"QQQ": 0.0})
        ob.legs.append(ExecutionLeg(FakeSymbol("QQQ"), "QQQ", 95,
                                    "buy", 0))
        ob.legs[0].attempts.append(_att(5, 95, 0, None))
        f = completion(b, {"QQQ": 0}, 1000.0,
                       hist=hist_conflict([ob, b], b))
        fo = completion(b, {"QQQ": 0}, 1000.0, foreign=[42])
        return [("B1_S1_hist_and_foreign_gate_completion",
                 f == (False, "historical_unresolved:QQQ")
                 and fo == (False, "foreign_open_order")
                 and hist_conflict([b], b) is None)]

    def b2():
        b = ExecutionBatch(202303, {"QQQ": 0.5})
        return [("B2_S2_plan_readiness_in_completion",
                 completion(b, {"QQQ": 0}, 1000.0)
                 == (False, "plans_not_ready"))]

    def b3():
        b = ExecutionBatch(202303, {"QQQ": 0.5})
        ob = ExecutionBatch(202302, {"QQQ": 0.0})
        ob.legs.append(ExecutionLeg(FakeSymbol("QQQ"), "QQQ", -150,
                                    "sell", 200))
        ob.legs[0].attempts.append(_att(5, -150, 0, None))
        sell_block = cross_conflict([ob, b], b) == "QQQ"
        ob2 = ExecutionBatch(202302, {"QQQ": 0.0})
        ob2.legs.append(ExecutionLeg(FakeSymbol("QQQ"), "QQQ", 95,
                                     "buy", 0))
        ob2.legs[0].attempts.append(_att(6, 95, 0, None))
        same_dir = cross_conflict([ob2, b], b) is None
        return [("B3_S3_direction_mismatch_only",
                 sell_block and same_dir)]

    def b4():
        import math
        algo, dl, sig, ctl = _harness()
        b = ctl.register_intent(202303, None, {"QQQ": 0.5},
                                execution_month=202304)
        leg = ExecutionLeg(FakeSymbol("QQQ"), "QQQ", 95, "buy", 0)
        leg.attempts.append(_att(1, 95, 95, OrderStatus.Filled))
        b.legs.append(leg)
        zero = ctl._buy_commitments()
        leg2 = ExecutionLeg(FakeSymbol("QQQ"), "QQQ", 95, "buy", 0)
        leg2.attempts.append(_att(2, 95, 0, None))
        b.legs.append(leg2)
        with_px = ctl._buy_commitments()
        algo2, dl2, sig2, ctl2 = _harness()
        dl2._px_ts.clear()
        dl2._px_px.clear()
        b3 = ctl2.register_intent(202303, None, {"QQQ": 0.5},
                                  execution_month=202304)
        leg3 = ExecutionLeg(FakeSymbol("QQQ"), "QQQ", 95, "buy", 0)
        leg3.attempts.append(_att(3, 95, 0, None))
        b3.legs.append(leg3)
        no_px = ctl2._buy_commitments()
        return [("B4_S4_no_nan_from_zero_residual",
                 zero == 0.0 and with_px > 0.0
                 and math.isinf(no_px) and not math.isnan(no_px))]

    def b5():
        algo, dl, sig, ctl = _harness()
        b = ctl.register_intent(202303, None, {"QQQ": 0.5},
                                execution_month=202304)
        algo.time = datetime(2023, 3, 2, 15, 50)
        pa = not ctl._in_window(b)
        algo.time = datetime(2023, 3, 2, 9, 50)
        pm = ctl._in_window(b)
        return [("B5_S5_post_session_morning_only", pa and pm)]

    def b6():
        algo, dl, sig, ctl = _harness()
        t = {"QQQ": 0.5}
        b1 = ctl.register_breaker(t, event_key="k1")
        b2 = ctl.register_breaker(t, event_key="k1")
        # R-fix contract: completed-event re-notification is an
        # idempotent no-op (returns None + BREAKER_DUP log), never
        # a re-minted batch; a NEW key mints + supersedes
        dup = b2 is None and len(ctl._batches) == 1
        b3 = ctl.register_breaker(t, event_key="k2")
        return [("B6_S6_event_key_no_new_budget",
                 dup and b1.budget == 2 and b3 is not None
                 and b3 is not b1 and b1.superseded)]

    def b7():
        dl = DataLayer(None)
        dl._me_sess[("XLE", 202304)] = date(2023, 4, 28)
        dl._me_obs[("XLE", 202304)] = date(2023, 4, 14)
        mid = not dl.me_lookback_ok("XLE", 202304, 1)
        dl2 = DataLayer(None)
        for ym in (202303, 202304):
            dl2._me_sess[("XLE", ym)] = date(2023, 3, 31)
            dl2._me_obs[("XLE", ym)] = date(2023, 3, 31)
        ok2 = dl2.me_lookback_ok("XLE", 202304, 2)
        hole = not dl2.me_lookback_ok("XLE", 202304, 3)
        return [("B7_S7_lookback_provenance_fail_closed",
                 mid and ok2 and hole)]

    def b8():
        a = _att(1, 10)
        b = ExecutionBatch(202303, {"QQQ": 0.5})
        b.legs.append(ExecutionLeg(FakeSymbol("QQQ"), "QQQ", 95,
                                   "buy", 0))
        return [("B8_S8_day_anchored_attempts",
                 a["day"] is None and hist_conflict([b], b) is None)]

    for i, fn in enumerate((b1, b2, b3, b4, b5, b6, b7, b8), 1):
        r.group(f"B{i}_S{i}", fn)
    passed = sum(1 for _, okk in r.rows if okk)
    log(f"2C0_BOUNDARY total={len(r.rows)} pass={passed} "
        f"fail={len(r.rows) - passed}")
    for name in r.fails:
        log(f"2C0_FAILED_BOUNDARY {name}")
    return r.rows


class Catalyst300Composition(QCAlgorithm):
    """Owns DataLayer + SignalEngine + RebalanceController."""

    TICKERS = ("IWB", "QQQ", "BIL", "XLE", "TQQQ",
               "SGOL", "PDBC", "DBMF", "CAOS")

    def initialize(self):
        # Fail-closed guard FIRST: no subscriptions, no schedules, no
        # orders in live mode (deployment is out of scope this phase).
        if self.live_mode:
            self._halted = True
            self._data = None
            self._signals = None
            self._exec = None
            self.log("CAT300_MAIN_HALT reason=live_entry_disabled")
            return
        self._halted = False
        self.set_start_date(2023, 3, 6)
        self.set_cash(100000)
        self.set_benchmark("QQQ")
        # Section 4 configuration closure (R2c directive): canonical
        # brokerage = DEFAULT/MARGIN. Immediate settlement preserves
        # the accepted S10 execution assumptions (same-session sell
        # proceeds fund same-session buys). Margin modeling does NOT
        # authorize borrowing: long-only 1x positions; confirmed-sell
        # -before-buy funding; no unconfirmed-proceeds spending; no
        # extra margin buying power in the funding gate; native 1%
        # buffer; zero negative cash/financing; effective fees and
        # slippage via BpsFeeModel/BpsSlippageModel below. Intended
        # future Alpaca config (documented, NOT connected): Alpaca
        # MARGIN with strict no-borrowing. The legacy_margin_probe
        # scaffold is RETIRED after explicit-config verification
        # against S10 (directive section 4).
        self.set_brokerage_model(BrokerageName.DEFAULT,
                                 AccountType.MARGIN)
        probe_end = str(self.get_parameter("probe_end", ""))
        if probe_end:
            # Section 10 probe only (disclosed): narrows the window to
            # observe boot-day + early manual-recovery behavior.
            y, m, d = (int(x) for x in probe_end.split("-"))
            self.set_end_date(y, m, d)
        else:
            self.set_end_date(2026, 9, 1)
        self._fee_bps = float(self.get_parameter("fee_bps", 0.0))
        self._slip_bps = float(self.get_parameter("slippage_bps", 2.0))
        if float(self.get_parameter("main_hash", 0.0)) == 1.0:
            # 3D-3A-2D Section 10: 2E baseline source hashes
            # (reporting-only probe; halt before any trading).
            import hashlib
            import inspect
            mods = ["catalyst300_core", "catalyst300_data",
                    "catalyst300_signals", "catalyst300_models",
                    "catalyst300_navlog", "catalyst300_perf",
                    "catalyst300_execution",
                    "catalyst300_exec_predicates",
                    "catalyst300_exec_tests",
                    "catalyst300_integration_tests",
                    "catalyst300_tests"]
            for name in mods:
                mod = __import__(name)
                src = inspect.getsource(mod)
                self.log("CAT300_HASH %s %d %s"
                         % (name, len(src),
                            hashlib.sha256(
                                src.encode("utf-8")).hexdigest()))
            cls_src = inspect.getsource(type(self))
            self.log("CAT300_HASH main_class %d %s"
                     % (len(cls_src),
                        hashlib.sha256(
                            cls_src.encode("utf-8")).hexdigest()))
            self._halted = True
            self._data = None
            self.log("CAT300_HASH_DONE")
            return
        if float(self.get_parameter("exec_tests", 0.0)) == 1.0:
            # 3D-3A-2C Section 5: deterministic acceptance run (72
            # migrated checks + 8 S-boundary checks + 43 core + 9
            # R-fix production-path groups), then halt.
            from catalyst300_exec_tests import run_all
            from catalyst300_tests import run_all_tests, r_fix_tests
            from catalyst300_integration_tests import r2_tests
            # B-MICRO 10kb/day log cap drops self.log output (run
            # b38c26b1 showed only launcher lines); surface verdicts
            # via run status: Completed = all green, Runtime error =
            # first failing suite with names.
            suites = (("2C0", run_all(self.log), 1),
                      ("boundary", run_boundary_tests(self.log), 1),
                      ("core", run_all_tests(), 3),
                      ("R9", r_fix_tests(), 1),
                      ("R2", r2_tests(type(self)), 1))
            for nm, rows, oki in suites:
                bad = [row for row in rows if not row[oki]]
                self.log("CAT300_SUITE %s n=%d fails=%d"
                         % (nm, len(rows), len(bad)))
                if bad:
                    raise RuntimeError(
                        "CAT300_EXEC_SUITE %s failed: %d %s"
                        % (nm, len(bad),
                           "; ".join(str(r[0]) for r in bad[:5])))
            self._halted = True
            self._data = None
            self.log("CAT300_EXEC_TESTS_HALTED")
            return
        if float(self.get_parameter("obs_tests", 0.0)) == 1.0:
            # Batch 7 testing amendment: zero-trade diagnostic run of
            # the observer suites (existing C1-C8 + C5-B + new C4),
            # then halt before any subscription. Module-level print is
            # shadowed with the LEAN logger (print() is invisible in
            # cloud logs); SystemExit(1) from a suite main() means that
            # suite had failures - its FAILED lines are already logged.
            # Re-import the observer against the tests' stubbed
            # AlgorithmImports: production execution.py already imported
            # it bound to the REAL LEAN Chart/Series, and the cached
            # module would make the suites exercise real chart objects
            # (seen: KeyValuePair has no .name - 241bb081).
            import sys as _sys
            _sys.modules.pop("catalyst300_observer", None)
            import catalyst300_observer_tests as oh
            import catalyst300_observer_c5b_tests as c5
            import catalyst300_observer_c4_tests as c4
            for mod in (oh, c5, c4):
                mod.print = self.log
            for name, mod in (("observer", oh), ("c5b", c5),
                              ("c4", c4)):
                n0 = len(oh.FAILS)
                ret = None
                try:
                    ret = mod.main()
                except SystemExit as sx:
                    # B8R: ANY SystemExit is premature termination
                    # (suites report failures via FAILS + return code).
                    # Detail included: the B-MICRO log cap can cut the
                    # per-check FAILED lines, so surface them here.
                    raise RuntimeError(
                        "CAT300_OBS_SUITE %s unexpected exit %r "
                        "fails=%d: %s"
                        % (name, sx.code, len(oh.FAILS),
                           "; ".join(oh.FAILS[-6:]))) from sx
                nf = len(oh.FAILS) - n0
                self.log("CAT300_OBS_SUITE %s fails=%d ret=%r"
                         % (name, nf, ret))
                det = ("; ".join(oh.FAILS[-nf:]) if nf
                       else "nonzero return %r" % ret)
                if nf or ret not in (None, 0):
                    # B-MICRO cap cut suite output (a0e5ceae); the
                    # verdict surfaces via run status: Completed =
                    # green, Runtime error = this suite failed.
                    raise RuntimeError(
                        "CAT300_OBS_SUITE %s failed: %d %s"
                        % (name, nf, det))
            self._halted = True
            self._data = None
            self.log("CAT300_OBS_TESTS_HALTED total_fails=%d"
                     % len(oh.FAILS))
            return
        self._booted = False
        # P0-A (R2b): session-bound authority lives INSIDE the
        # controller (date-stamped grants, invalidated at each tick
        # start); no main-side flag to leak overnight.
        self._last_dec_log_sig = None

        self._data = DataLayer(self)
        self._syms = {}
        for t in self.TICKERS:
            sec = self.add_equity(t, Resolution.MINUTE)
            # Minute RAW execution pricing (E1 architecture); ADJUSTED
            # signal history is forced per-request in the DataLayer.
            sec.set_data_normalization_mode(DataNormalizationMode.RAW)
            sec.set_fee_model(BpsFeeModel(self._fee_bps))
            sec.set_slippage_model(BpsSlippageModel(self._slip_bps))
            self._data.register(t, sec)
            self._syms[t] = sec.symbol
            if t == "QQQ":
                self._sec_qqq = sec
        self._t5yie = self.add_data(Fred, "T5YIE", Resolution.DAILY).symbol
        self._dgs3mo = self.add_data(Fred, "DGS3MO", Resolution.DAILY).symbol
        self._data.register_fred("T5YIE", self._t5yie)
        self._data.register_fred("DGS3MO", self._dgs3mo)
        # Minute mode: delivered bars are minute observations only; the
        # daily-close store is fed exclusively by feed_daily.
        self._data.set_full_mode(False)

        self._signals = SignalEngine(self, self._data, "p1c", "strategy")
        self._signals.replay(SignalEngine.REPLAY_LAST, hz=self.start_date)
        self._exec = RebalanceController(
            self, self._data, self._signals, self._sec_qqq)
        from catalyst300_observer import Cat300Observer
        self._obs = Cat300Observer(self, self._exec)
        self._obs.enable(self._sec_qqq.symbol)
        self._exec._obs = self._obs

        q = self._sec_qqq.symbol
        self.schedule.on(self.date_rules.every_day(q),
                         self.time_rules.at(9, 35), self._feed)
        self.schedule.on(self.date_rules.every_day(q),
                         self.time_rules.at(9, 45), self._decision_tick)
        self.schedule.on(self.date_rules.every_day(q),
                         self.time_rules.at(9, 52),
                         self._exec.on_stop_submissions)
        self.schedule.on(self.date_rules.every_day(q),
                         self.time_rules.at(9, 53),
                         self._exec.on_outstanding_review)
        self.schedule.on(self.date_rules.every_day(q),
                         self.time_rules.at(9, 55),
                         self._exec.on_final_reconciliation)
        self.schedule.on(self.date_rules.every_day(q),
                         self.time_rules.after_market_close(q),
                         lambda: close_review(self._exec))
        self.schedule.on(self.date_rules.every_day(q),
                         self.time_rules.before_market_close(q, 10),
                         self._adv_tick)
        self.schedule.on(self.date_rules.every_day(q),
                         self.time_rules.before_market_close(q, 2),
                         self._exec.on_t2_review)
        self.schedule.on(self.date_rules.every_day(q),
                         self.time_rules.before_market_close(q, 1),
                         self._exec.on_final_reconciliation)
        # 3D-3A-2D observation-only integration: daily NAV/cash +
        # matched QQQ/rf evidence via the retained navlog/perf modules
        # (exchange-close sampling; no trading-path changes).
        from catalyst300_navlog import NavLog
        self._navlog = NavLog(self)
        self.log(f"CAT300_MAIN_INIT tickers={len(self.TICKERS)} "
                 f"fee_bps={self._fee_bps} slip_bps={self._slip_bps} "
                 "buffer=0.01 controller-native")

    # ------------------------------------------------------- data feed
    def _sync_px(self):
        # Scheduled handlers fire BEFORE on_data(T) records the T bar
        # (3B-1 fact 5): the obs store lags one bar behind sec.price at
        # any minute-boundary event, making the 1e-6 consistency gate
        # unsatisfiable on any price move. Re-record from the CURRENT
        # slice first; record_minute_bar still rejects fill-forward
        # bars, so the d3 timestamp convention is preserved.
        sl = self.current_slice
        if sl is None:
            return
        for t in self.TICKERS:
            s = self._syms[t]
            if sl.contains_key(s):
                bar = sl[s]
                if bar is not None:
                    self._data.record_minute_bar(t, bar)

    def _adv_tick(self):
        self._sync_px()
        # P0-A (R2b): the controller gates every drive on session-
        # bound authority (no main-side flag to leak overnight).
        self._exec.advance()

    def _feed(self):
        """09:35 ET: explicit ADJUSTED daily-history refresh (D+1
        convention; feed_daily excludes the current session) and
        breaker feeding for each newly observed XLE close."""
        for t in self.TICKERS:
            for d, c in self._data.feed_daily(t):
                if t == "QQQ":
                    self._navlog.note_bench(d, c)
                if t == "XLE":
                    # private read: no public accessor exists (the
                    # e1/d3 probe convention, disclosed)
                    self._signals.feed_breaker(
                        c, self._signals._regime_is_xle_full)

    # -------------------------------------------------- decision tick
    def _decision_tick(self):
        # P0-A (R2): authority precedes advancement. The old tick
        # advanced FIRST, so a still-active OLD breaker batch could
        # submit under stale authority minutes before this tick's new
        # breaker superseded it. Sequence: sync px -> reconcile (read
        # only) -> register authority -> advance ONCE at the end.
        self._sync_px()
        invalidate_authority(self._exec)  # fail-closed if tick dies
        self._exec._reconcile()  # private read: disclosed convention
        if not self._signals.replay_ok():
            self.log("CAT300_DECISION_PAUSE reason=replay_gaps")
            return
        if not self._booted:
            self._boot()
        ev = self._signals.drain_breaker_queue()
        if ev is not None:
            target, action = ev
            # private read: _cb_event has no public accessor (disclosed)
            nb = self._exec.register_breaker(
                target, event_key=self._signals._cb_event)
            obs = getattr(self, "_obs", None)
            if obs is not None and obs.enabled and nb is not None:
                obs.decision("breaker", None, target, batch=nb)
        cur_ym = self.time.year * 100 + self.time.month
        sig = self._signals.latest_signal_ym(cur_ym)
        if sig is None:
            # P0-A (R2b): missing current monthly decision data must
            # NOT implicitly authorize obsolete monthly recovery;
            # independently authorized breaker actions stay eligible.
            self._exec.authorize("breaker")
            self._exec.advance()
            return
        if not self._signals.needs_processing(sig):
            # Current cycle already decided: recovery under the
            # governing intent proceeds (session-scoped grant).
            self._exec.authorize("all")
            self._exec.advance()
            return
        missing, no_px = self._data.data_ready(
            sig, required_prices=self.TICKERS)
        if missing or no_px:
            # monthly path pauses; breaker authority registered above
            # still gets its drive
            self.log(f"CAT300_DECISION_PAUSE sig={sig} missing={missing} "
                     f"no_px={no_px}")
            # P0-A (R2b): breaker authority only - no monthly recovery
            # under missing decision data
            self._exec.authorize("breaker")
            self._exec.advance()
            return
        info, is_retry = self._signals.resolve_decision(sig)
        if info is None:
            # step failed = missing decision inputs: breaker only
            self._exec.authorize("breaker")
            self._exec.advance()
            return
        changed, drift, action = self._signals.evaluate_action(
            info["effective"])
        # section 4: HOLD decisions are CONFIRMED in the signal ledger
        # and never registered as execution intents; only rebalance
        # actions register (CAT300_DECISION logs the action).
        nb = None
        if action != "rebalance":
            self._signals.confirm(sig, info)
            # R2c section 1: a HOLD must invalidate an obsolete
            # execution intent (incompatible old desired vs current
            # allocation) even though no new intent is registered;
            # superseded batches are inert at the drive head and
            # skipped by has_pending_work; historical order ownership
            # and cancellation obligations are retained.
            self._exec.invalidate_stale_intent(sig, info["effective"])
        else:
            nb = self._exec.register_intent(sig, info, info["effective"])
        if self._last_dec_log_sig != sig:
            self._last_dec_log_sig = sig
            self.log(f"CAT300_DECISION sig={sig} cell={info['cell']} "
                     f"sl={info['sl_state']} eff={info['effective']} "
                     f"action={action}")
            obs = getattr(self, "_obs", None)
            if obs is not None and obs.enabled:
                obs.decision(action, sig, info["effective"], batch=nb)
        # P0-A (R2b): grant CURRENT-session authority only after the
        # decision path completed (hold-confirm or intent register).
        self._exec.authorize("all")
        self._exec.advance()

    # -------------------------------------------------------- bootstrap
    def _boot(self):
        """Register the replay-established effective target as the
        initial monthly intent (no obsolete replay action executed)."""
        if not self._signals.replay_ok():
            self.log("CAT300_BOOT_BLOCKED reason=replay_gaps")
            return
        missing, no_px = self._data.data_ready(
            SignalEngine.REPLAY_LAST, required_prices=self.TICKERS)
        if missing or no_px:
            self.log(f"CAT300_BOOT_PAUSE missing={missing} no_px={no_px}")
            return
        target = self._signals.effective_now()
        self._booted = True
        self.log(f"CAT300_BOOT sig={SignalEngine.REPLAY_LAST} "
                 f"target={target}")
        # info=None: _complete -> confirm(REPLAY_LAST, None) appends a
        # None ledger row (disclosed). No internal advance (P0-A): the
        # caller (_decision_tick) registers authority first, then
        # advances exactly once at its tail.
        nb = self._exec.register_intent(
            SignalEngine.REPLAY_LAST, None, target)
        obs = getattr(self, "_obs", None)
        if obs is not None and obs.enabled:
            obs.decision("boot", SignalEngine.REPLAY_LAST, target,
                         batch=nb)

    # ------------------------------------------------------- event glue
    def on_data(self, data):
        if self._halted:
            return
        if data.contains_key(self._t5yie):
            self._data.capture_t5_point(data[self._t5yie])
        if data.contains_key(self._dgs3mo):
            self._data.capture_rf_point(data[self._dgs3mo])
        for t in self.TICKERS:
            s = self._syms[t]
            if data.contains_key(s):
                bar = data[s]
                if bar is None:
                    continue  # custom-data slice delivers None bars
                self._data.record_minute_bar(t, bar)
        obs = getattr(self, "_obs", None)
        if obs is not None and obs.enabled \
                and data.contains_key(self._sec_qqq.symbol):
            obs.cash_obs("od")
        # section 3: bar-event advancement WITHOUT ownership of the
        # decision path - never drains the breaker queue, never
        # registers intents; window/regular-open gates inside the
        # controller reject out-of-window submissions harmlessly.
        # P0-A (R2b): the controller's session-bound authority gates
        # every drive (no main-side flag to leak overnight).
        if has_pending_work(self._exec):
            self._exec.advance()

    def on_order_event(self, order_event):
        if self._halted:
            return
        self._exec.on_order_event(order_event)
        obs = getattr(self, "_obs", None)
        if obs is not None and obs.enabled:
            obs.cash_obs("ord")
            # private read: ownership mirrors the controller's own
            # id-then-attempt-id reconciliation (disclosed)
            oid = order_event.order_id
            owned = oid in self._exec._owned
            if not owned:
                for b in (self._exec._breaker, self._exec._intent):
                    if b is None:
                        continue
                    if any(a["id"] == oid for leg in b.legs
                           for a in leg.attempts):
                        owned = True
                        break
            obs.order_event(order_event, owned)

    def on_end_of_algorithm(self):
        obs = getattr(self, "_obs", None)
        if obs is not None and obs.enabled:
            obs.census(self._exec._batches)
            obs.emit()
        if self._halted:
            return
        # 3D-3A-2D section 8: compact native order/lifecycle counters.
        n_f = n_c = n_i = n_p = 0
        tk = self.transactions.get_order_tickets()
        for t in tk:
            s = t.status
            if s == OrderStatus.Filled:
                n_f += 1
            elif s == OrderStatus.Canceled:
                n_c += 1
                if t.quantity_filled > 0:
                    n_p += 1
            elif s == OrderStatus.Invalid:
                n_i += 1
        self.log(f"CAT300_ORD_EVIDENCE tickets={len(tk)} "
                 f"filled={n_f} canceled={n_c} invalid={n_i} partial_cx={n_p}")
        # private reads: summary-only line, no public accessors exist
        rows = self._signals._ledger_rows
        ph = {}
        for b in self._exec._batches:
            ph[b.phase] = ph.get(b.phase, 0) + 1
        self.log(f"CAT300_INTENT_EVIDENCE batches={len(self._exec._batches)} "
                 f"phases={ph}")
        self.log(f"CAT300_MAIN_END ledger_rows={len(rows)} "
                 f"batches={len(self._exec._batches)} "
                 f"sig_done={self._signals._sig_done}")
