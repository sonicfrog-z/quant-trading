"""P0-A/P0-B/P0-C acceptance tests (3D-3A-2C-R2b/R2c). Deterministic; a
LiveProbe shell exercises the REAL _decision_tick/on_data authority
lifecycle against the REAL production RebalanceController (single
controller; R2c consolidated session authority + finite choke live in
the controller via exec_predicates helpers). Separate module:
catalyst300_tests.py is at its platform cap."""


def r2_tests(live_cls):
    """live_cls: the LiveProbe class, passed in by the runner (the
    backtest sandbox cannot import module 'main' from initialize)."""
    rows = []

    def ck(name, cond, detail=""):
        rows.append((name, bool(cond), detail))
        if not cond:
            print("R2FAIL %s %s" % (name, detail))

    from datetime import datetime as DT
    from catalyst300_exec_tests import _harness, _reg, _fill_owned
    from catalyst300_exec_tests import _seed_px, _att
    from catalyst300_exec_predicates import completion
    from catalyst300_exec_predicates import has_pending_work
    from catalyst300_execution import RebalanceController
    from catalyst300_execution import ExecutionBatch, ExecutionLeg
    from catalyst300_execution import BLOCKED, COMPLETE
    from catalyst300_execution import OrderStatus

    SB = RebalanceController

    def _harness_sb(**kw):
        algo, dl, sig, _base = _harness(**kw)
        ctl = SB(algo, dl, sig, dl._securities["QQQ"])
        ctl._count_sessions_since = lambda b, today: 0
        ctl.authorize("all")
        return algo, dl, sig, ctl

    class _Sigs2:
        def __init__(self, queue=None, sigv=None, needs=False):
            self._q = list(queue or [])
            self._sigv, self._needs = sigv, needs

        def replay_ok(self):
            return True

        def drain_breaker_queue(self):
            return self._q.pop(0) if self._q else None

        @property
        def _cb_event(self):
            return "kb1"

        def latest_signal_ym(self, cur_ym):
            return self._sigv

        def needs_processing(self, sig):
            return self._needs

    class _NoSlice:
        def contains_key(self, k):
            return False

    class _DataPaused:
        def data_ready(self, sig, required_prices):
            return (["XLE"], [])

    class _Shell:
        def _sync_px(self):
            pass  # no-op: current_slice is None (real body skipped)

        def log(self, msg):
            self.logs.append(str(msg))

    # The QC wrapper exposes .time read-only on an un-initialized
    # instance, so the shell is a plain object and the REAL methods
    # are invoked UNBOUND off the class (duck-typed self).

    # P0-A1 stale-authority: the tick registers the new breaker
    # BEFORE any drive, so the superseded batch never submits
    algo, dl, sig, ctl = _harness_sb(now=DT(2023, 3, 6, 15, 50),
                                     held={"QQQ": 500},
                                     sync_fill=False)
    old = ctl.register_breaker({"QQQ": 0.5, "XLE": 0.5},
                               event_key="kb0")
    ctl.authorize("all")  # day-1 session grant (test-level tick tail)
    ctl.advance()  # sell QQQ -5 planned+submitted (tgt 495)
    _fill_owned(ctl, algo)  # sell fills; XLE buy NOT yet planned
    algo.time = DT(2023, 3, 7, 9, 45)
    _seed_px(dl, algo.time)  # fresh obs so both paths may submit
    m = _Shell()
    m._halted = False
    m._booted = True  # shell: boot already done "yesterday"
    m._last_dec_log_sig = None
    m.current_slice = None  # _sync_px no-op
    m._data = object()
    m._signals = _Sigs2([({"XLE": 1.0}, "trip")])
    m._exec = ctl
    m.TICKERS = live_cls.TICKERS
    m.time = algo.time
    m.logs = algo.logs  # tick logs via the shell's log sink
    live_cls._decision_tick(m)
    new = ctl._breaker
    q_leg = [l for l in old.legs if l.ticker == "QQQ"][0]
    old_xle = [l for l in old.legs if l.ticker == "XLE"]
    ck("P0-A1 new breaker registered before drive",
       new is not old and new.event_key == "kb1")
    ck("P0-A1 superseded batch never submits at the tick",
       old.superseded and (not old_xle or not old_xle[0].attempts)
       and len(q_leg.attempts) == 1)
    ck("P0-A1 new batch submits under new authority",
       any(l.attempts for l in new.legs))
    # old-code discriminator: the old tick advanced FIRST, so the old
    # batch would plan+submit its XLE buy before kb1 superseded it.

    # P0-A2 cross-session (reviewer reproduction): day-1 authority
    # must not permit day-2 submissions BEFORE the day-2 decision
    # tick (a stale drive WOULD submit the residual revision).
    algo, dl, sig, ctl = _harness_sb(now=DT(2023, 4, 3, 15, 50),
                                     held={"XLE": 400},
                                     sync_fill=False)
    b = _reg(ctl, {"XLE": 0.02}, sig=202303)
    mkt = {"n": 0}
    real_mo = algo.market_order

    def _mo(sym, q, order_properties=None):
        mkt["n"] += 1
        return real_mo(sym, q, order_properties=order_properties)

    algo.market_order = _mo
    ctl.authorize("all")  # day-1 session grant
    ctl.advance()  # sell planned+submitted
    ck("P0-A2 day-1: sell submits under day-1 authority",
       mkt["n"] == 1)
    _fill_owned(ctl, algo)  # sell fills; held 39
    ctl.authorize("all")  # day-1 tick tail equivalent
    # R2d-R: reason-only is NOT evidence; the residual comes from
    # the TPV re-target below (P0-S5 idiom), not an external transfer.
    algo.portfolio.total_portfolio_value = 50000.0
    ck("P0-A2 reason-only declaration rejected",
       not ctl.register_adjustment("XLE", 100.0,
                                   reason="verified external transfer"))
    algo.time = DT(2023, 4, 4, 9, 44)
    _seed_px(dl, algo.time)
    m = _Shell()
    m._halted = False
    m._t5yie = m._dgs3mo = object()
    m._data = object()
    m.TICKERS = live_cls.TICKERS
    m._syms = {t: object() for t in m.TICKERS}
    m._exec = ctl
    m.time = algo.time
    m.logs = algo.logs  # shell log sink
    live_cls.on_data(m, _NoSlice())
    ck("P0-A2 yesterday's authority: day-2 bar event submits nothing",
       mkt["n"] == 1)
    m._booted = True
    m._last_dec_log_sig = None
    m.current_slice = None
    m._signals = _Sigs2(sigv=202303, needs=False)
    algo.time = DT(2023, 4, 4, 9, 45)
    m.time = algo.time
    live_cls._decision_tick(m)
    rev = [l for l in b.legs if getattr(l, "revision", False)]
    ck("P0-A2 day-2 tick: revision submits under fresh authority",
       mkt["n"] == 2 and len(rev) == 1 and rev[0].attempts)

    # P0-A3 final-reconciliation callback must not bypass authority
    algo, dl, sig, ctl = _harness_sb(now=DT(2023, 4, 3, 15, 50),
                                     held={"XLE": 400},
                                     sync_fill=False)
    b = _reg(ctl, {"XLE": 0.02}, sig=202303)
    ctl.authorize("all")  # day-1 session grant
    ctl.advance()
    _fill_owned(ctl, algo)
    ctl.authorize("all")
    # R2d-R: reason-only is NOT evidence; the residual comes from
    # the TPV re-target below (P0-S5 idiom), not an external transfer.
    algo.portfolio.total_portfolio_value = 50000.0
    ck("P0-A3 reason-only declaration rejected",
       not ctl.register_adjustment("XLE", 100.0,
                                   reason="verified external transfer"))
    algo.time = DT(2023, 4, 4, 9, 44)
    _seed_px(dl, algo.time)
    n0 = sum(len(l.attempts) for l in b.legs)
    ctl.on_final_reconciliation()
    ck("P0-A3 final recon: no submission on expired authority",
       sum(len(l.attempts) for l in b.legs) == n0)
    algo.time = DT(2023, 4, 4, 9, 45)  # morning window opens
    _seed_px(dl, algo.time)
    ctl.authorize("all")  # same-day fresh grant -> drives
    ctl.on_final_reconciliation()
    rev = [l for l in b.legs if getattr(l, "revision", False)]
    ck("P0-A3 final recon: same-day authority still drives",
       sum(len(l.attempts) for l in b.legs) == n0 + 1
       and len(rev) == 1 and rev[0].attempts)

    # P0-A4 missing monthly decision data: breaker-only authority
    algo, dl, sig, ctl = _harness_sb(now=DT(2023, 4, 3, 9, 45),
                                     held={"XLE": 400},
                                     sync_fill=False)
    b = _reg(ctl, {"XLE": 0.02}, sig=202303)  # obsolete monthly work
    m = _Shell()
    m._halted = False
    m._t5yie = m._dgs3mo = object()
    m._booted = True
    m._last_dec_log_sig = None
    m.current_slice = None
    m._data = _DataPaused()  # DECISION_PAUSE path
    m._signals = _Sigs2(queue=[({"QQQ": 1.0}, "trip")],
                        sigv=202303, needs=True)
    m._exec = ctl
    m.TICKERS = live_cls.TICKERS
    m._syms = {t: object() for t in m.TICKERS}
    m.time = algo.time
    m.logs = algo.logs  # shell log sink
    live_cls._decision_tick(m)
    brk = ctl._breaker
    ck("P0-A4 pause: breaker authorized and submitted",
       brk is not None and any(l.attempts for l in brk.legs))
    ck("P0-A4 pause: monthly recovery NOT authorized",
       all(not l.attempts for l in b.legs))
    ck("P0-A4 pause: breaker-only scope granted",
       ctl._auth_scope == "breaker")

    # P0-B1 continuity: legitimate px-driven revision completes
    b = ExecutionBatch(202303, {"XLE": 0.02})
    b.sells_planned = b.buys_planned = True
    l1 = ExecutionLeg(object(), "XLE", -361, "sell", 400)
    l1.attempts.append(_att(1, -361, -361, OrderStatus.Filled))
    l1.filled_total = -361
    l2 = ExecutionLeg(object(), "XLE", -20, "sell", 39)
    l2.revision = True
    l2.attempts.append(_att(2, -20, -20, OrderStatus.Filled))
    l2.filled_total = -20
    b.legs += [l1, l2]
    ok, why = completion(b, {"XLE": 19}, cash=1000.0)
    ck("P0-B1 legit revision completes (continuity)", ok, why)

    # P0-B2 unexplained external +100 absorbed by a revision leg:
    # continuity reconstructs 400-361-100 = -61 != 39 -> fail closed
    b = ExecutionBatch(202303, {"XLE": 0.02})
    b.sells_planned = b.buys_planned = True
    l1 = ExecutionLeg(object(), "XLE", -361, "sell", 400)
    l1.attempts.append(_att(1, -361, -361, OrderStatus.Filled))
    l1.filled_total = -361
    l2 = ExecutionLeg(object(), "XLE", -100, "sell", 139)
    l2.revision = True
    l2.attempts.append(_att(2, -100, -100, OrderStatus.Filled))
    l2.filled_total = -100
    b.legs += [l1, l2]
    ok, why = completion(b, {"XLE": 39}, cash=1000.0)
    ck("P0-B2 unexplained mutation fails closed",
       not ok and why.startswith("R:XLE"), why)

    # P0-B3 separately reconciled legitimate adjustment completes
    b.reconciled_adjustments = {"XLE": 100.0}
    ok, why = completion(b, {"XLE": 39}, cash=1000.0)
    ck("P0-B3 justified adjustment completes (400+100-461=39)",
       ok, why)

    # P0-B4 historical multi-attempt legs intact under continuity
    b = ExecutionBatch(202303, {"XLE": 0.02})
    b.sells_planned = b.buys_planned = True
    l1 = ExecutionLeg(object(), "XLE", -361, "sell", 400)
    l1.attempts.append(_att(1, -300, -300, OrderStatus.Filled))
    l1.attempts.append(_att(2, -61, -61, OrderStatus.Filled))
    l1.filled_total = -361
    b.legs.append(l1)
    ok, why = completion(b, {"XLE": 39}, cash=1000.0)
    ck("P0-B4 multi-attempt history intact", ok, why)

    # P0-C1 completion: non-finite cash fails closed (N-check).
    # S2 plans-ready gate must pass first: an un-planned batch can
    # never be complete, so the N-check is only reachable after it.
    b = ExecutionBatch(202303, {"XLE": 0.02})
    b.sells_planned = b.buys_planned = True
    ok, why = completion(b, {}, cash=float("nan"))
    ck("P0-C1 completion NaN cash: N-check fires",
       not ok and "nonfinite" in why)

    # P0-C2 NaN cash end-to-end (R2c): drive-head census is the
    # EARLIER guard - PENDING pause, no submissions, no NaN crash.
    algo, dl, sig, ctl = _harness(now=DT(2023, 4, 3, 15, 50),
                                  held={"XLE": 400}, sync_fill=False)
    b = _reg(ctl, {"XLE": 0.02}, sig=202303)
    algo.portfolio.cash = float("nan")
    ctl.advance()
    ck("P0-C2 NaN cash: drive-head census, no crash, no submit",
       b.phase != COMPLETE
       and not any(l.attempts for l in b.legs)
       and any("CAT300_EXEC_NONFINITE_ACCOUNT" in m
               for m in algo.logs))

    # P0-C3 inf cash: isfinite guard at the drive-head census (a
    # NaN-only check passes inf, then int(inf) overflows).
    algo, dl, sig, ctl = _harness(now=DT(2023, 4, 3, 15, 50),
                                  held={"XLE": 400}, sync_fill=False)
    b = _reg(ctl, {"XLE": 0.02}, sig=202303)
    algo.portfolio.cash = float("inf")
    ctl.advance()
    ck("P0-C3 inf cash: census fail-closed before sizing",
       b.phase != COMPLETE
       and not any(l.attempts for l in b.legs)
       and any("CAT300_EXEC_NONFINITE_ACCOUNT" in m
               for m in algo.logs))

    # P0-C4: a FULLY PLANNED, terminally filled leg so the R guard
    # is actually reached; NaN ACTUAL quantity on the completed leg
    b = ExecutionBatch(202303, {"XLE": 0.02})
    b.sells_planned = b.buys_planned = True
    l1 = ExecutionLeg(object(), "XLE", -361, "sell", 400)
    l1.attempts.append(_att(1, -361, -361, OrderStatus.Filled))
    l1.filled_total = -361
    b.legs.append(l1)
    ok, why = completion(b, {"XLE": float("nan")}, cash=1000.0)
    ck("P0-C4 NaN actual qty on filled leg: R guard fires",
       not ok and why.startswith("R:XLE"), why)

    # P0-C5 corrected premise (R2c): production is the drive-head
    # census (EARLIER guard); NaN holding + authorize + advance must
    # submit nothing, never crash, and log the census.
    algo, dl, sig, ctl = _harness_sb(now=DT(2023, 4, 3, 15, 50),
                                     held={"XLE": 400},
                                     sync_fill=False)
    b = _reg(ctl, {"XLE": 0.0}, sig=202303)
    algo.portfolio.held["XLE"] = float("nan")
    ctl.authorize("all")
    ctl.advance()
    ck("P0-C5 NaN holding: drive submits nothing, census logs",
       not any(l.attempts for l in b.legs)
       and any("CAT300_EXEC_NONFINITE_ACCOUNT" in m
               and "holding:XLE" in m for m in algo.logs))

    # P0-C6 _held_book: NaN holding must not raise ValueError
    hb = ctl._held_book()
    ck("P0-C6 held_book finite-safe, never raises",
       "XLE" not in hb and hb == {})

    # P0-C7 non-finite holding OUTSIDE plan legs prevents COMPLETE;
    # restoring the finite account completes the batch
    algo, dl, sig, ctl = _harness_sb(now=DT(2023, 4, 3, 15, 50),
                                     held={"XLE": 400},
                                     sync_fill=False)
    b = _reg(ctl, {"XLE": 0.02}, sig=202303)
    ctl.authorize("all")
    ctl.advance()
    _fill_owned(ctl, algo)
    algo.portfolio.held["QQQ"] = float("nan")  # NOT a plan leg
    ctl.advance()
    ck("P0-C7 non-leg nonfinite holding: no COMPLETE",
       b.phase != COMPLETE)
    ck("P0-C7 census logged incl non-leg ticker",
       any("CAT300_EXEC_NONFINITE_ACCOUNT" in m
           and "holding:QQQ" in m for m in algo.logs))
    algo.portfolio.held["QQQ"] = 0
    ctl.advance()
    ck("P0-C7 finite account: batch completes",
       b.phase == COMPLETE)

    # ------------------------------------------------ R2c section 5
    # (i) HOLD invalidation: the newest decision needs no trade; the
    # HOLD strips eligibility but retains order ownership/cancel duty.
    class _DataReady:
        def data_ready(self, sig, required_prices):
            return ([], [])

    class _SigsHold(_Sigs2):
        def __init__(self, info):
            _Sigs2.__init__(self, sigv=202304, needs=True)
            self._info = info
            self.confirmed = []

        def resolve_decision(self, sig):
            return self._info, False

        def evaluate_action(self, effective):
            return False, 0.0, "hold drift=0.000"

        def confirm(self, sig, info):
            self.confirmed.append((sig, info))

    algo, dl, sig, ctl = _harness_sb(now=DT(2023, 4, 3, 15, 50),
                                     held={"QQQ": 500},
                                     sync_fill=False)
    old = _reg(ctl, {"QQQ": 0.5}, sig=202303)
    ctl.advance()  # sell QQQ -5 (tgt 495) submitted, unresolved
    q_att = old.legs[0].attempts[0]
    info_hold = {"effective": {"XLE": 1.0},
                 "cell": "up-above-rising", "sl_state": "idle"}
    algo.time = DT(2023, 4, 4, 9, 45)
    _seed_px(dl, algo.time)
    m = _Shell()
    m._halted = False
    m._booted = True
    m._last_dec_log_sig = None
    m.current_slice = None
    m._data = _DataReady()
    m._signals = _SigsHold(info_hold)
    m._exec = ctl
    m.TICKERS = live_cls.TICKERS
    m.time = algo.time
    m.logs = algo.logs
    live_cls._decision_tick(m)
    ck("P0-S1 HOLD: obsolete intent invalidated", old.superseded)
    ck("P0-S1 HOLD: open owned ticket cancel-requested",
       q_att["cancel_requested"])
    ck("P0-S1 HOLD: order ownership retained", len(ctl._owned) == 1)
    ck("P0-S1 HOLD: invalidation logged by=HOLD",
       any("CAT300_EXEC_INTENT_INVALIDATED" in s and "by=HOLD" in s
           for s in algo.logs))
    ck("P0-S1 HOLD: ledger confirm recorded",
       m._signals.confirmed == [(202304, info_hold)])
    ctl.authorize("all")
    ctl.advance()
    ck("P0-S1 HOLD: superseded batch never submits again",
       len(old.legs[0].attempts) == 1)
    ck("P0-S1 HOLD: no pending work survives",
       not has_pending_work(ctl))

    # (i') compatible HOLD: identical allocation keeps eligibility
    algo, dl, sig, ctl = _harness_sb(now=DT(2023, 4, 3, 15, 50),
                                     held={"QQQ": 500},
                                     sync_fill=False)
    old = _reg(ctl, {"QQQ": 0.5}, sig=202303)
    ctl.advance()
    info_ok = {"effective": {"QQQ": 0.5},
               "cell": "up-above-rising", "sl_state": "idle"}
    algo.time = DT(2023, 4, 4, 9, 45)
    _seed_px(dl, algo.time)
    m = _Shell()
    m._halted = False
    m._booted = True
    m._last_dec_log_sig = None
    m.current_slice = None
    m._data = _DataReady()
    m._signals = _SigsHold(info_ok)
    m._exec = ctl
    m.TICKERS = live_cls.TICKERS
    m.time = algo.time
    m.logs = algo.logs
    live_cls._decision_tick(m)
    ck("P0-S1b compatible HOLD: intent stays eligible",
       not old.superseded)

    # (ii)+(vi) unexplained external fill blocks the residual
    # submission; R2d-R: reason-only CANNOT legitimize it.
    algo, dl, sig, ctl = _harness_sb(now=DT(2023, 4, 3, 15, 50),
                                     held={"XLE": 400},
                                     sync_fill=False)
    b = _reg(ctl, {"XLE": 0.02}, sig=202303)
    ctl.advance()  # sell -361 submitted
    _fill_owned(ctl, algo)  # held 39
    algo.portfolio.apply_fill("XLE", 100, algo.px["XLE"])
    ctl.authorize("all")
    ctl.advance()
    ck("P0-S2 unexplained mutation: no residual submission",
       sum(len(l.attempts) for l in b.legs) == 1)
    ck("P0-S2 mutation census logged",
       any("CAT300_EXEC_MUTATION" in s and "XLE" in s
           for s in algo.logs))
    ck("P0-S2 matching discrepancy with reason still rejected",
       not ctl.register_adjustment("XLE", 100.0,
                                   reason="verified external transfer"))
    ck("P0-S6 declaration does not unblock: census still blocks",
       b.phase != COMPLETE
       and sum(len(l.attempts) for l in b.legs) == 1)

    # (iii) unexplained non-leg holdings prevent COMPLETE (R2d:
    # blocked before planning; R2d-R: no legitimation).
    algo, dl, sig, ctl = _harness_sb(now=DT(2023, 4, 3, 15, 50),
                                     held={"XLE": 400},
                                     sync_fill=False)
    b = _reg(ctl, {"XLE": 0.02}, sig=202303)
    ctl.advance()
    algo.portfolio.apply_fill("QQQ", 50, algo.px["QQQ"])
    _fill_owned(ctl, algo)
    ctl.authorize("all")
    ctl.advance()
    ck("P0-S3 non-leg holding blocks COMPLETE",
       b.phase != COMPLETE
       and not any(l.ticker == "QQQ" for l in b.legs))
    ck("P0-S3 declared holding rejected",
       not ctl.register_adjustment("QQQ", 50.0,
                                   reason="verified transfer"))
    ctl.advance()
    ck("P0-S3 reason-only cannot legitimize the residual",
       b.phase != COMPLETE
       and not any(l.ticker == "QQQ" for l in b.legs))

    # (iv) unsupported adjustments are rejected with causes.
    algo, dl, sig, ctl = _harness_sb(now=DT(2023, 4, 3, 15, 50),
                                     held={"XLE": 400},
                                     sync_fill=False)
    ck("P0-S4 orphan adjustment rejected",
       not ctl.register_adjustment("XLE", 100.0, reason="orphan"))
    b = _reg(ctl, {"XLE": 0.02}, sig=202303)
    ck("P0-S4 empty reason rejected",
       not ctl.register_adjustment("XLE", 100.0, reason="  "))
    ck("P0-S4 nonfinite delta rejected",
       not ctl.register_adjustment("XLE", float("nan"),
                                   reason="bad delta"))
    ck("P0-S4 unknown ticker rejected",
       not ctl.register_adjustment("GLD", 1.0, reason="not tracked"))
    # R2d-R: a MATCHING observed discrepancy plus a nonempty reason
    # is still NOT evidence - rejection is unconditional.
    algo.portfolio.apply_fill("XLE", 100, algo.px["XLE"])
    ck("P0-S4 matching discrepancy with reason still rejected",
       not ctl.register_adjustment("XLE", 100.0,
                                   reason="verified external transfer"))
    ck("P0-S4 duplicate adjustment rejected",
       not ctl.register_adjustment("XLE", 100.0, reason="dup"))

    # R2d-E: rejected adjustments never plan/submit.
    ctl.authorize("all")
    ctl.advance()
    ck("P0-S4 rejected adjustments never plan/substitute",
       not any(l.attempts for l in b.legs) and b.phase != COMPLETE
       and b.initial_holdings["XLE"] == 400)

    # (v) legit px-driven revision: mark change only, revision fills, completes.
    algo, dl, sig, ctl = _harness_sb(now=DT(2023, 4, 3, 15, 50),
                                     held={"XLE": 400},
                                     sync_fill=False)
    b = _reg(ctl, {"XLE": 0.02}, sig=202303)
    ctl.advance()
    _fill_owned(ctl, algo)
    algo.portfolio.total_portfolio_value = 50000.0
    ctl.authorize("all")
    ctl.advance()
    rev = [l for l in b.legs if getattr(l, "revision", False)]
    ck("P0-S5 px-driven revision submits",
       sum(len(l.attempts) for l in b.legs) == 2 and len(rev) == 1)
    _fill_owned(ctl, algo)
    ctl.authorize("all")
    ctl.advance()
    ck("P0-S5 px-driven revision completes", b.phase == COMPLETE)

    # R2d items 1-5: actual-controller lifecycle tests.
    # U1-U3 (bullets a-c): an UNDECLARED pre-first-leg mutation on
    # a desired-but-leg-less ticker is caught by the drive-head
    # reconcile; never planned as a baseline-adopting buy.
    algo, dl, sig, ctl = _harness_sb(now=DT(2023, 4, 3, 15, 50),
                                     held={"XLE": 400},
                                     sync_fill=False)
    b = _reg(ctl, {"XLE": 0.02, "QQQ": 0.5}, sig=202303)
    ctl.advance()
    _fill_owned(ctl, algo)
    algo.portfolio.apply_fill("QQQ", 50, algo.px["QQQ"])
    ctl.authorize("all")
    ctl.advance()
    ck("U1 undeclared pre-leg mutation blocks drive",
       b.phase != COMPLETE
       and not any(l.ticker == "QQQ" for l in b.legs))
    ck("U2 no additional unsafe submission",
       sum(len(l.attempts) for l in b.legs) == 1)
    ck("U3 no false completion", b.phase != COMPLETE)
    ck("U1 declared transfer rejected (R2d-R)",
       not ctl.register_adjustment("QQQ", 50.0,
                                   reason="verified transfer"))
    ctl.authorize("all")
    ctl.advance()
    ck("U1 rejection does not unblock: census still blocks",
       b.phase != COMPLETE
       and not any(l.ticker == "QQQ" for l in b.legs))

    # U4 (bullet d): declared delta not matching the discrepancy
    # is rejected (reason is not evidence).
    algo, dl, sig, ctl = _harness_sb(now=DT(2023, 4, 3, 15, 50),
                                     held={"XLE": 400},
                                     sync_fill=False)
    b = _reg(ctl, {"XLE": 0.02}, sig=202303)
    ctl.advance()
    _fill_owned(ctl, algo)
    algo.portfolio.apply_fill("XLE", 100, algo.px["XLE"])
    ck("U4 unsupported declared delta rejected",
       not ctl.register_adjustment("XLE", 50.0,
                                   reason="partial claim"))
    ck("U4 matching delta also rejected (R2d-R)",
       not ctl.register_adjustment("XLE", 100.0,
                                   reason="verified transfer"))

    # U5 (bullet e): a declaration with no observed discrepancy is rejected.
    algo, dl, sig, ctl = _harness_sb(now=DT(2023, 4, 3, 15, 50),
                                     held={"XLE": 400},
                                     sync_fill=False)
    b = _reg(ctl, {"XLE": 0.02}, sig=202303)
    ctl.advance()
    _fill_owned(ctl, algo)
    ck("U5 adjustment without observed discrepancy rejected",
       not ctl.register_adjustment("XLE", 100.0,
                                   reason="no event"))

    # U6 (bullet f): a declared non-target adjustment is NOT part
    # of the book; the unexplained residual blocks - no zero-target leg.
    algo, dl, sig, ctl = _harness_sb(now=DT(2023, 4, 3, 15, 50),
                                     held={"XLE": 400},
                                     sync_fill=False)
    b = _reg(ctl, {"XLE": 0.02}, sig=202303)
    ctl.advance()
    _fill_owned(ctl, algo)
    algo.portfolio.apply_fill("QQQ", 50, algo.px["QQQ"])
    ck("U6 declared non-target adjustment rejected",
       not ctl.register_adjustment("QQQ", 50.0,
                                   reason="verified transfer"))
    ctl.authorize("all")
    ctl.advance()
    # The deposit stays UNDECLARED: the drive-head census blocks
    # before any planning; no zero-target leg is ever planned.
    ck("U6 unexplained zero-target residual blocks COMPLETE",
       b.phase != COMPLETE)
    ck("U6 no residual liquidation leg planned",
       not any(l.ticker == "QQQ" for l in b.legs))

    # U7 (bullet g): a legitimate price-driven revision completes.
    algo, dl, sig, ctl = _harness_sb(now=DT(2023, 4, 3, 15, 50),
                                     held={"XLE": 400},
                                     sync_fill=False)
    b = _reg(ctl, {"XLE": 0.02}, sig=202303)
    ctl.advance()
    _fill_owned(ctl, algo)
    algo.portfolio.total_portfolio_value = 50000.0
    ctl.authorize("all")
    ctl.advance()
    rev = [l for l in b.legs if getattr(l, "revision", False)]
    ck("U7 px-driven revision submits",
       sum(len(l.attempts) for l in b.legs) == 2 and len(rev) == 1)
    _fill_owned(ctl, algo)
    ctl.authorize("all")
    ctl.advance()
    ck("U7 px-driven revision completes", b.phase == COMPLETE)

    # U8 (bullet h): non-finite holding rejected by the sell gate
    # (NaN + qty + pend < -tol was silently False).
    algo, dl, sig, ctl = _harness_sb(now=DT(2023, 4, 3, 15, 50),
                                     held={"XLE": 400},
                                     sync_fill=False)
    b = _reg(ctl, {"XLE": 0.02}, sig=202303)
    ctl.advance()
    _fill_owned(ctl, algo)
    leg = [l for l in b.legs if l.kind == "sell"][0]
    q0 = algo.portfolio.held["XLE"]
    algo.portfolio.held["XLE"] = float("nan")
    ok, why = ctl._gate(b, leg, leg.residual())
    ck("U8 nonfinite holding rejected by sell gate",
       not ok and why == "holdings_nonfinite:XLE")
    algo.portfolio.held["XLE"] = q0
    ok, why = ctl._gate(b, leg, leg.residual())
    ck("U8 finite holding clears the sell-gate check",
       ok or why != "holdings_nonfinite:XLE")

    # R2d-E: guard lifecycle tests.
    na = lambda x: sum(len(l.attempts) for l in x.legs)
    au = lambda: ctl.authorize("all")
    af = lambda t, q: algo.portfolio.apply_fill(t, q, algo.px[t])
    # A1: pre-plan sell block.
    algo, dl, sig, ctl = _harness_sb(now=DT(2023, 4, 3, 15, 50),
                                     held={"XLE": 400}, sync_fill=False)
    b = _reg(ctl, {"XLE": 0.02}, sig=202303)
    af("XLE", 100)
    au()
    ctl.advance()
    ck("A1 pre-plan sell-side mutation: zero orders",
       not na(b) and not b.sells_planned and b.phase != COMPLETE)
    ctl.advance()
    ck("A1 repeated failure: no commit, no rebase",
       not na(b) and b.initial_holdings["XLE"] == 400)
    # A2: pre-plan buy block.
    algo, dl, sig, ctl = _harness_sb(now=DT(2023, 4, 3, 15, 50),
                                     held={}, sync_fill=False)
    b = _reg(ctl, {"QQQ": 0.5}, sig=202303)
    af("QQQ", 50)
    au()
    ctl.advance()
    ck("A2 pre-plan buy-side mutation: zero orders",
       not na(b) and not b.sells_planned and not b.buys_planned
       and b.phase != COMPLETE)
    # B1: old fills.
    algo, dl, sig, ctl = _harness_sb(now=DT(2023, 4, 3, 15, 50),
                                     held={}, sync_fill=False)
    b1 = _reg(ctl, {"QQQ": 0.5}, sig=202303)
    au()
    ctl.advance()
    ck("R2B0 no-change validation plans normally", na(b1) == 1)
    _fill_owned(ctl, algo)
    au()
    ctl.advance()
    ck("R2B0 b1 completes", b1.phase == COMPLETE)
    b2 = _reg(ctl, {"QQQ": 0.0}, sig=202304)
    af("QQQ", 495)
    au()
    ctl.advance()
    ck("B1 historical fills never explain new change",
       not na(b2) and not b2.sells_planned and b2.phase != COMPLETE
       and b2.initial_holdings["QQQ"] == 495)
    # B2:
    algo, dl, sig, ctl = _harness_sb(now=DT(2023, 4, 3, 15, 50),
                                     held={}, sync_fill=False)
    b1 = _reg(ctl, {"QQQ": 0.5}, sig=202303)
    au()
    ctl.advance()
    for oid in list(ctl._owned):
        algo.transactions.tickets[oid].quantity_filled = 200
        algo.portfolio.apply_fill("QQQ", 200, algo.px["QQQ"])
    ctl._reconcile()
    b2 = _reg(ctl, {"QQQ": 0.0}, sig=202304)
    au()
    ctl.advance()
    ck("B2 supersession cross-conflict blocks", b2.phase != COMPLETE)
    _fill_owned(ctl, algo)
    au()
    ctl.advance()
    ck("B2 incremental fill accepted+planned",
       b2.sells_planned and na(b2) == 1
       and b2.initial_holdings["QQQ"] == 495,
       "ph=%s na=%d br=%s ih=%s cur=%d held=%s" % (
           b2.phase, na(b2), b2.block_reason,
           b2.initial_holdings.get("QQQ"),
           b1.legs[0].filled_total, ctl._held_book()))
    _fill_owned(ctl, algo)
    au()
    ctl.advance()
    ck("B2 completes", b2.phase == COMPLETE,
       "ph=%s" % b2.phase)
    return rows
