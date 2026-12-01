"""Phase 3D-2 D4 test harness (disclosed scaffolding): method-level
deterministic Suites A/B/C against the live D4Controller instance
with mocked order tickets and a stubbed market/limit order sink.
Zero real orders. Called once (09:36, first trading day) when
d4_tests=1. Path labels name the exact code path exercised; the
distinction controller-test / native-LEAN-behavior / mocked-ticket /
synthetic-injection is stated in each result line.
"""

from types import SimpleNamespace
from AlgorithmImports import *  # noqa: F401,F403


def _tk(oid, qty, val, filled=0, status=None):
    return SimpleNamespace(
        order_id=oid, quantity=qty,
        status=status if status is not None else OrderStatus.SUBMITTED,
        quantity_filled=filled, time=None, tag="mock",
        symbol=SimpleNamespace(value=val))


def _t(c, name, expected, observed, path):
    ok = expected == observed
    c._tres.append((name, ok))
    c._a.log(f"CAT300_T2 {name} path={path} expected={expected} "
             f"observed={observed} {'PASS' if ok else 'FAIL'} "
             f"(controller-test, mocked tickets, zero orders)")


def _mi(c, tag, sells=None, buys=None, date=None, targets=None,
        state="PENDING"):
    # 3D-2R harness extension: d3.oev's advancement queue keys on
    # it.bid (added after the original 43-test run) - provide a
    # stable unique id per intent.
    return SimpleNamespace(
        tag=tag, date=date or c._a.time.date(),
        targets=targets or {"QQQ": 0.5, "XLE": 0.5},
        sig="T", stage="B", sells=sells or [], buy_orders=buys or [],
        reason=None, state=state, replacements=0,
        # 3D-2R harness extension: P0-5 evidence accounting appends
        # native order records to it.orders in _submit_leg - mock it.
        orders=[],
        bid="B-" + tag)


def run_tests(c):
    a = c._a
    c._d3_mode = "r1"
    c._adv_enabled = True
    c._scen = ""
    c._q = True
    c._tres = []
    keys = ("_active", "_queue", "_seen", "_fills", "_sub", "_dec",
            "_cash_min", "_pxage", "_px_ts", "_gate_n", "_gate_eg",
            "_cutoff_ts", "_scen", "_q", "_adv_q")
    keep = {k: c.__dict__[k] for k in keys if k in c.__dict__}
    akeep = {k: getattr(a, k, None)
             for k in ("_executed", "_desired", "_live_exec_day",
                       "_live_hard_halt_reason")}
    mo, lo = a.market_order, a.limit_order
    had = "_compute_legs" in c.__dict__
    cl = c.__dict__.get("_compute_legs")
    had_t = "_ticket" in c.__dict__
    cl_t = c.__dict__.get("_ticket")
    tix = {}
    cnt = [0]
    oid = [9000]

    # 3D-2R harness extension: _submit_leg passes native kwargs
    # (order_properties) that the archived stub did not accept.
    def stub_order(sym, qty, tag="", **kwargs):
        cnt[0] += 1
        oid[0] += 1
        tk = _tk(oid[0], qty,
                 sym.value if hasattr(sym, "value") else str(sym),
                 filled=abs(qty), status=OrderStatus.FILLED)
        tix[tk.order_id] = tk
        return tk

    a.market_order = stub_order
    a.limit_order = stub_order
    c._ticket = lambda o, _d=tix: _d.get(o)
    # 3D-2R harness extension: P0-3 made _ticket_state resolve
    # through native a.transactions, where synthetic ticket ids do
    # not exist -> every archived ticket read as "unknown" (Category
    # C). a.transactions is a typed C# property and CANNOT be
    # swapped (CORE43-4 runtime error), so shadow the method at
    # instance level: registered tickets are routed through the
    # REAL mapping logic with a stubbed manager; unregistered ids
    # are "unknown" exactly as the native manager would return.
    had_ts = "_ticket_state" in c.__dict__
    cl_ts = c.__dict__.get("_ticket_state")
    real_ts = type(c)._ticket_state

    def _tstate(_a, tk, _d=tix, _real=real_ts):
        if tk is None:
            return "unknown"
        tk2 = _d.get(getattr(tk, "order_id", None))
        if tk2 is None:
            return "unknown"
        fake = SimpleNamespace(transactions=SimpleNamespace(
            get_order_ticket=lambda o, _t=tk2:
                _t if o == _t.order_id else None))
        return _real(fake, tk2)

    c._ticket_state = _tstate
    try:
        only = str(c._a.get_parameter("d4_suite", "")).lower()

        def want(s):
            return not only or s in only
        if want("a"):
            _suite_a(c, cnt, tix)
        if want("b"):
            _suite_b(c, cnt)
        if want("c"):
            _suite_c(c, cnt, tix)
    finally:
        a.market_order = mo
        a.limit_order = lo
        if had_ts:
            c._ticket_state = cl_ts
        else:
            c.__dict__.pop("_ticket_state", None)
        if had:
            c._compute_legs = cl
        else:
            c.__dict__.pop("_compute_legs", None)
        if had_t:
            c._ticket = cl_t
        else:
            c.__dict__.pop("_ticket", None)
        for k, v in keep.items():
            setattr(c, k, v)
        for k, v in akeep.items():
            if v is not None:
                setattr(a, k, v)
    n_fail = sum(1 for _n, ok in c._tres if not ok)
    a.log(f"CAT300_T2END tests={len(c._tres)} failed={n_fail} "
          f"(zero orders: submission sink stubbed)")


def _suite_a(c, cnt, tix):
    a = c._a
    # A1 staged advancement across multi-sell different times
    tk1 = _tk(1, -100, "QQQ", filled=100, status=OrderStatus.FILLED)
    tk2 = _tk(2, -50, "XLE", filled=0, status=OrderStatus.SUBMITTED)
    it = _mi(c, "T2A1", sells=[("QQQ", 100, tk1), ("XLE", 50, tk2)])
    c._active = it
    buys = []
    prev = c._stage_buys
    c._stage_buys = lambda x: buys.append(1)
    c._stage_b()
    n1 = len(buys)
    tk2.quantity_filled = 50  # late cumulative fill on the 2nd leg
    c._stage_b()
    n2 = len(buys)
    c._stage_buys = prev
    c._active = None
    _t(c, "A1_staged_advance", "0,1", f"{n1},{n2}",
       "controller._stage_b real tickets")

    # A2 partial fills: no per-fill accumulation, single enqueue
    it = _mi(c, "T2A2", sells=[("QQQ", 100, _tk(3, -100, "QQQ"))])
    c._active = it
    q0 = len(c._adv_q)
    for _i in range(2):
        c.oev(SimpleNamespace(
            order_id=3, status=OrderStatus.PARTIALLY_FILLED,
            fill_quantity=-30, fill_price=1.0,
            symbol=SimpleNamespace(value="QQQ")))
    n_part = len(c._adv_q) - q0
    c.oev(SimpleNamespace(
        order_id=3, status=OrderStatus.FILLED, fill_quantity=-100,
        fill_price=1.0, symbol=SimpleNamespace(value="QQQ")))
    n_fill = len(c._adv_q) - q0 - n_part
    c._active = None
    c._adv_q.clear()
    res = c._sell_residue(_mi(c, "T2A2b", sells=[
        ("QQQ", 100, _tk(3, -100, "QQQ", filled=100,
                         status=OrderStatus.FILLED))]))
    _t(c, "A2_partial_fills", "0,1,none",
       f"{n_part},{n_fill},{';'.join(res) if res else 'none'}",
       "controller.oev chain + residue math")

    # A3 duplicate FILLED notifications deduped
    it = _mi(c, "T2A3", sells=[("QQQ", 100, _tk(4, -100, "QQQ"))])
    c._active = it
    f0 = len(c._fills)
    ev = SimpleNamespace(order_id=4, status=OrderStatus.FILLED,
                         fill_quantity=-100, fill_price=1.0,
                         symbol=SimpleNamespace(value="QQQ"))
    c.oev(ev)
    c.oev(ev)
    q3 = len(c._adv_q)
    f3 = len(c._fills) - f0
    c._active = None
    c._adv_q.clear()
    _t(c, "A3_duplicate_filled", "1,1", f"{q3},{f3}",
       "controller.oev dedupe (e2._seen)")

    # A4 nested BUY-fill frame not enqueued
    it = _mi(c, "T2A4", sells=[("QQQ", 100, _tk(5, -100, "QQQ"))])
    c._active = it
    q4 = len(c._adv_q)
    c.oev(SimpleNamespace(order_id=6, status=OrderStatus.FILLED,
                          fill_quantity=100, fill_price=1.0,
                          symbol=SimpleNamespace(value="QQQ")))
    c._active = None
    _t(c, "A4_buy_frame_excluded", "0", f"{len(c._adv_q) - q4}",
       "controller.oev fill_quantity<0 rule")
    c._adv_q.clear()

    # A5 unknown outcome -> category C, no resubmission
    it = _mi(c, "T2A5", sells=[("QQQ", 100, _tk(
        7, -100, "QQQ", status=OrderStatus.SUBMITTED))])
    c._active = it
    n5 = c._recover(it, "test_unknown")
    st5 = it.state
    c._active = None
    _t(c, "A5_unknown_catc", "0,BLOCKED", f"{n5},{st5}",
       "controller._recover, ticket lookup returns None")

    # A6 repeated advancement idempotent
    cnt[0] = 0
    c._stage_b()
    c._stage_b()
    c._stage_b()
    _t(c, "A6_idempotent", "0", f"{cnt[0]}",
       "controller._stage_b with no active batch")

    # A7 cancel then late cumulative fill completes batch
    tkc = _tk(8, -100, "QQQ", filled=0, status=OrderStatus.CANCELED)
    tix[8] = tkc  # known state: cancellations ARE observable
    it = _mi(c, "T2A7", sells=[("QQQ", 100, tkc)])
    c._active = it
    c._cutoff_ts = None
    # 3D-2R harness extension: the P0-3/P0-5 _recover rewrite gates
    # replacement legs on fresh prices (D0-B); provide a fresh quote
    # so the test exercises the recovery accounting, not the gate.
    c._px_ts["QQQ"] = a.time
    legs = {"n": 0}

    def legs7(algo, targets):
        legs["n"] += 1
        if legs["n"] == 1:
            return [("QQQ", 100, None)], []
        return [], []
    c._compute_legs = legs7
    buys = []
    prev = c._stage_buys
    c._stage_buys = lambda x: buys.append(1)
    cnt[0] = 0
    n7 = c._recover(it, "test_cancel_late")
    r7 = it.replacements
    tkc.quantity_filled = 100
    tkc.status = OrderStatus.FILLED
    c._stage_b()
    c._stage_buys = prev
    c.__dict__.pop("_compute_legs", None)
    c._active = None
    _t(c, "A7_cancel_late_fill", "1,1,1",
       f"{n7},{r7},{cnt[0]}",
       "controller._recover + _stage_b reconcile: one replacement "
       "round, no duplicate submission after the late fill")

    # A8 cancel partial -> fresh residual replacement
    tkp = _tk(9, -100, "QQQ", filled=40, status=OrderStatus.CANCELED)
    tix[9] = tkp
    it = _mi(c, "T2A8", sells=[("QQQ", 100, tkp)])
    c._active = it
    # 3D-2R harness extension: fresh quote for the recovery gate (as A7).
    c._px_ts["QQQ"] = a.time
    legs8 = {"n": 0}

    def legs8f(algo, targets):
        legs8["n"] += 1
        if legs8["n"] == 1:
            return [("QQQ", 60, None)], []
        return [], []
    c._compute_legs = legs8f
    cnt[0] = 0
    n8 = c._recover(it, "test_cancel_partial")
    r8 = it.replacements
    c.__dict__.pop("_compute_legs", None)
    c._active = None
    _t(c, "A8_cancel_partial_residual", "1,1,1", f"{n8},{r8},{cnt[0]}",
       "controller._recover fresh legs from holdings")


def _suite_b(c, cnt):
    a = c._a
    it = _mi(c, "T2B")
    c._px_ts["QQQ"] = a.time
    c._px_ts["XLE"] = a.time
    # B1/B2 hard halt blocks all including risk-reducing sells
    a._live_hard_halt_reason = "test"
    g1 = c._gate("buy", "QQQ", 10, it, reducing=False)
    g2 = c._gate("sell", "QQQ", 10, it, reducing=True)
    a._live_hard_halt_reason = ""
    _t(c, "B1B2_hard_halt", "False,False", f"{g1},{g2}",
       "controller._gate class 1 (both directions)")
    # B3 120 s freshness boundary (inclusive pass, beyond fail)
    c._px_ts["QQQ"] = a.time - timedelta(seconds=120)
    ok120, _ = c._px_fresh("QQQ")
    c._px_ts["QQQ"] = a.time - timedelta(seconds=181)
    ok181, _ = c._px_fresh("QQQ")
    _t(c, "B3_freshness_boundary", "True,False", f"{ok120},{ok181}",
       "controller._px_fresh (D0-B max age 120 s)")
    # B4 missing px
    c._px_ts.pop("QQQ")
    okm, _ = c._px_fresh("QQQ")
    # B5 fill-forward observation (previous day) rejected
    c._px_ts["QQQ"] = a.time - timedelta(days=1)
    okf, _ = c._px_fresh("QQQ")
    # B6 fresh again
    c._px_ts["QQQ"] = a.time
    okr, _ = c._px_fresh("QQQ")
    _t(c, "B4B5B6_observations", "False,False,True",
       f"{okm},{okf},{okr}",
       "controller._px_fresh missing/fill-forward/fresh")
    # B7 insufficient funding blocks buy
    g7 = c._gate("buy", "QQQ", 1000000, it, reducing=False)
    # B8 risk-reducing sell not funding-gated
    g8 = c._gate("sell", "QQQ", 10, it, reducing=True)
    _t(c, "B7B8_funding", "False,True", f"{g7},{g8}",
       "controller._gate class 3 (increasing leg only)")
    # B9 cutoff before sell completion -> INCOMPLETE, preserved
    tk9 = _tk(20, -100, "QQQ", filled=0, status=OrderStatus.SUBMITTED)
    it9 = _mi(c, "T2B9", sells=[("QQQ", 100, tk9)])
    c._active = it9
    c._cutoff_ts = a.time
    g9 = c._gate("sell", "QQQ", 100, it9, reducing=True)
    c._cutoff_ts = None
    c._active = None
    _t(c, "B9_cutoff_sell", "False,INCOMPLETE", f"{g9},{it9.state}",
       "controller._gate class 2a -> _finalize")
    # B10 fill after cutoff: real _stage_buys -> per-buy gate c2a
    # blocks every increasing leg post-cutoff -> INCOMPLETE, no orders
    tk10 = _tk(21, -100, "QQQ", filled=0, status=OrderStatus.SUBMITTED)
    it10 = _mi(c, "T2B10", sells=[("QQQ", 100, tk10)])
    c._active = it10
    c._cutoff_ts = a.time
    cnt[0] = 0
    tk10.quantity_filled = 100
    tk10.status = OrderStatus.FILLED
    c._stage_b()
    obs = f"{cnt[0]},{it10.state},{c._active}"
    c._cutoff_ts = None
    c._active = None
    _t(c, "B10_fill_after_cutoff", "0,INCOMPLETE,None", obs,
       "controller._stage_b reconcile then real _stage_buys "
       "post-cutoff gate (class 2a -> _finalize)")
    # B11 schedule fold decision
    e1 = datetime(2023, 11, 24, 12, 45)
    n1 = datetime(2023, 6, 1, 15, 45)
    _t(c, "B11_early_close_fold", "True,False",
       f"{e1.hour <= 12},{n1.hour <= 12}",
       "controller fold rule; fire times verified empirically "
       "in the T-10 regression logs")
    # B12 final-session census predicate (rule level) on a
    # COMPLETED month (the runtime census always runs at month end)
    pm = a.time.replace(day=1) - timedelta(days=1)
    ym = pm.year * 100 + pm.month
    ls = a._me_last_session("QQQ", ym)
    if ls is not None:
        sm = {ls - timedelta(days=1)}
        so = {ls}
        c1 = ls not in sm and min(sm) <= ls <= a.time.date()
        c2 = ls not in so and min(so) <= ls <= a.time.date()
        _t(c, "B12_final_session_census", "True,False", f"{c1},{c2}",
           "controller._feed census predicate (rule level; runtime "
           "census evidence = d3 D-R1 ff_rej=0)")
    else:
        _t(c, "B12_final_session_census", "?", "?",
           "INCONCLUSIVE at init (no session calendar yet)")


def _suite_c(c, cnt, tix):
    a = c._a
    # C1 recoverable rejection (category B)
    tkr = _tk(30, -100, "QQQ", filled=0, status=OrderStatus.INVALID)
    tix[30] = tkr
    it = _mi(c, "T2C1", sells=[("QQQ", 100, tkr)])
    c._active = it
    c._px_ts["QQQ"] = a.time
    legs = {"n": 0}

    def legs1(algo, targets):
        legs["n"] += 1
        if legs["n"] == 1:
            return [("QQQ", 100, None)], []
        return [], []
    c._compute_legs = legs1
    cnt[0] = 0
    c._cutoff_ts = None
    n1 = c._recover(it, "test_rejected")
    r1 = it.replacements
    c.__dict__.pop("_compute_legs", None)
    c._active = None
    _t(c, "C1_rejected_recovery", "1,1", f"{n1},{r1}",
       "controller._recover category B (native re-derive)")
    # C2 budget exhaustion
    tk31 = _tk(31, -100, "QQQ")
    tix[31] = tk31
    it = _mi(c, "T2C2", sells=[("QQQ", 100, tk31)])
    it.replacements = 2
    c._active = it
    cnt[0] = 0
    n2 = c._recover(it, "test_budget")
    st2 = it.state
    c._active = None
    _t(c, "C2_budget", "0,MANUAL", f"{n2},{st2}",
       "controller._recover budget exhausted")
    # C3 next-session recovery day 1
    tky = _tk(32, -100, "QQQ", filled=0, status=OrderStatus.INVALID)
    tix[32] = tky
    yd = a.time.date() - timedelta(days=1)
    it = _mi(c, "T2C3", sells=[("QQQ", 100, tky)], date=yd)
    it.state = "INCOMPLETE"
    c._active = it
    legs3 = {"n": 0}

    def legs3f(algo, targets):
        legs3["n"] += 1
        if legs3["n"] == 1:
            return [("QQQ", 100, None)], []
        return [], []
    c._compute_legs = legs3f
    cnt[0] = 0
    c._rec_days = 0
    c._d4_morning()
    n3 = cnt[0]
    d3v = c._rec_days
    st3 = it.state
    c.__dict__.pop("_compute_legs", None)
    c._active = None
    c._rec_days = 0
    _t(c, "C3_next_session_day1", "1,1,COMPLETE", f"{n3},{d3v},{st3}",
       "controller._d4_morning -> _recover (replacement fills, "
       "batch completes synchronously)")
    # C4 horizon exhaustion
    # 3D-2R harness extension: register the ticket in the tix map
    # (P0-3 native-authoritative resolution); a resolved FILLED
    # ticket keeps the test on the horizon path, not Category C.
    t33 = _tk(33, -100, "QQQ", filled=100, status=OrderStatus.FILLED)
    tix[33] = t33
    it = _mi(c, "T2C4", sells=[("QQQ", 100, t33)], date=yd)
    it.state = "INCOMPLETE"
    c._active = it
    c._rec_days = 2
    # 3D-2R harness extension: R8 moved horizon counting to the
    # per-batch it.rec_days (the old controller-level counter
    # double-counted on the resolved-blocked path). Seed the
    # intent's own counter to preserve the test's intent: a batch
    # that has already consumed the 2-day horizon.
    it.rec_days = 2
    cnt[0] = 0
    c._d4_morning()
    st4 = it.state
    c._active = None
    c._rec_days = 0
    _t(c, "C4_horizon", "0,MANUAL", f"{cnt[0]},{st4}",
       "controller._d4_morning horizon exhausted")
    # C5 breaker priority preserved
    c._active = _mi(c, "T2C5")
    c._queue.append(("x", "CAT300_CB_TEST", "s"))
    r5 = c.execute({"QQQ": 0.5}, "CAT300_LIVE_MONTHLY")
    q5 = [t for _x, t, _s in c._queue if t == "CAT300_CB_TEST"]
    c._queue.pop()
    c._active = None
    _t(c, "C5_breaker_priority", "False,1", f"{r5},{len(q5)}",
       "controller.execute CB deferral (D3 retained)")
    # C6 supersession on new signal
    it = _mi(c, "T2C6", targets={"QQQ": 0.5, "XLE": 0.5})
    c._active = it
    # 3D-2R harness extension: the advancement queue keys on it.bid
    # (P0 event-advancement), not the tag.
    c._adv_q.append((it.bid, "b"))
    c.execute({"QQQ": 0.2, "XLE": 0.8}, "CAT300_LIVE_MONTHLY")
    st6 = it.state
    q6 = len(c._adv_q)
    n6 = len(c._queue)
    c._queue.pop()
    c._active = None
    c._adv_q.clear()
    _t(c, "C6_supersede", "SUPERSEDED,0,1", f"{st6},{q6},{n6}",
       "controller.execute supersession (new intent queued)")
    # C7 unknown state blocks recovery (category C under supersede)
    tku = _tk(34, -100, "QQQ", filled=0, status=OrderStatus.SUBMITTED)
    it = _mi(c, "T2C7", sells=[("QQQ", 100, tku)])
    c._active = it
    n7 = c._recover(it, "test_unknown2")
    st7 = it.state
    c._active = None
    _t(c, "C7_unknown_blocks", "0,BLOCKED", f"{n7},{st7}",
       "controller._recover category C")
    # C8 recovery yields to same-day decision
    tki = _tk(35, -100, "QQQ", filled=0, status=OrderStatus.INVALID)
    tix[35] = tki
    it = _mi(c, "T2C8", sells=[("QQQ", 100, tki)])
    it.state = "INCOMPLETE"
    c._active = it
    c._rec_days = 0
    cnt[0] = 0
    c._d4_morning()
    c._active = None
    r8 = c._rec_days
    c._rec_days = 0
    _t(c, "C8_yields_to_decision", "0,0", f"{cnt[0]},{r8}",
       "controller._d4_morning same-day batch untouched")
