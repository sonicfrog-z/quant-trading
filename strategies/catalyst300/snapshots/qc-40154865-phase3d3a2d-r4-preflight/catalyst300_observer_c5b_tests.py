"""C5-B focused tests: minimum-sufficient funding evidence fields
73-80 in the C3K_Summary export (unsafe approvals, unexpected /
passed outcome accounting, min-headroom record carrying the
ORIGINAL captured operands), plus the disabled-observer no-op
contract.

Standalone on purpose: catalyst300_observer_tests.py is at its
file cap. Reuses that harness (AlgorithmImports stub, FakeAlgo,
check/FAILS, _summary, _assert_all_finite) via import - check()
assertions land in the SAME FAILS list.

UNEXECUTED on QuantConnect cloud (research node billing-gated);
the reviewer runs these locally per the Batch 1 acceptance
convention. Scenario names map 1:1 to the Batch 6 directive's
nine required C5-B scenarios.
"""
import catalyst300_observer_tests as h
import catalyst300_exec_tests as ex
import catalyst300_exec_predicates as ep
from datetime import datetime

ob = h.ob
check = h.check
FakeAlgo = h.FakeAlgo
_summary = h._summary
_assert_all_finite = h._assert_all_finite


def _obs():
    a = FakeAlgo()
    o = ob.Cat300Observer(a)
    o.enable("QQQ")
    return a, o


def _f(o, cash=100000.0, pend=4000.0, need=500.0, avail=96000.0,
       outcome="ok"):
    o.funding("QQQ", cash, pend, need, avail, outcome)


def test_c5b_all_valid_approvals():
    # S1: every evaluation "ok" with positive headroom -> no unsafe
    # approvals, passed = evaluations, no unexpected outcomes, and
    # all eight exported fields finite.
    a, o = _obs()
    _f(o)
    _f(o, need=1000)
    end = a.UtcTime
    o.emit()
    s = _summary(o, end)
    check("C5-B S1 no unsafe approvals", s[73] == 0, "f73=%s" % s[73])
    check("C5-B S1 passed=2 unexpected=0",
          s[75] == 2 and s[74] == 0,
          "f75=%s f74=%s" % (s[75], s[74]))
    check("C5-B S1 recon identity",
          s[11] == s[75] + s[12] + s[13] + s[74],
          "f11=%s" % s[11])
    check("C5-B S1 record present (code 1)",
          s[76] == 1 and s[14] == 95000.0,
          "f76=%s f14=%s" % (s[76], s[14]))
    _assert_all_finite(a)


def test_c5b_rejected_negative_headroom():
    # S2: negative headroom correctly REJECTED (block outcome) is
    # safe, never counted unsafe; the block lands in f12.
    a, o = _obs()
    _f(o, need=5000, avail=4000,
       outcome="insufficient_confirmed_cash")
    end = a.UtcTime
    o.emit()
    s = _summary(o, end)
    check("C5-B S2 rejected != unsafe", s[73] == 0, "f73=%s" % s[73])
    check("C5-B S2 f12=1 f75=0", s[12] == 1 and s[75] == 0,
          "f12=%s f75=%s" % (s[12], s[75]))
    check("C5-B S2 record code 2 (insufficient)",
          s[76] == 2 and s[79] == 5000.0 and s[80] == 4000.0,
          "f76=%s f79=%s f80=%s" % (s[76], s[79], s[80]))


def test_c5b_unsafe_negative_approval():
    # S3: "ok" outcome despite need > avail = unsafe approval;
    # counted exactly once, record keeps the unsafe evaluation.
    a, o = _obs()
    _f(o, need=5000, avail=4000, outcome="ok")
    end = a.UtcTime
    o.emit()
    s = _summary(o, end)
    check("C5-B S3 unsafe counted", s[73] == 1, "f73=%s" % s[73])
    check("C5-B S3 passed still counts the eval",
          s[75] == 1 and s[11] == 1, "f75=%s f11=%s" % (s[75], s[11]))
    check("C5-B S3 record code 1 with operands",
          s[76] == 1 and s[77] == 100000.0 and s[80] == 4000.0,
          "f76=%s f77=%s f80=%s" % (s[76], s[77], s[80]))


def test_c5b_nonfinite_unsafe_approvals():
    # S4: "ok" outcome despite nonfinite OPERANDS or a nonfinite
    # DERIVED headroom = unsafe; neither enters the head record.
    a, o = _obs()
    _f(o, cash=float("nan"), need=500, avail=4000, outcome="ok")
    _f(o, need=-1e308, avail=1e308, outcome="ok")  # head = +inf
    end = a.UtcTime
    o.emit()
    s = _summary(o, end)
    check("C5-B S4 both unsafe approvals counted", s[73] == 2,
          "f73=%s" % s[73])
    check("C5-B S4 no record from nonfinite evals",
          s[76] == 0 and s[77] == 0.0,
          "f76=%s f77=%s" % (s[76], s[77]))
    check("C5-B S4 evals still accounted", s[11] == 2 and s[75] == 2,
          "f11=%s f75=%s" % (s[11], s[75]))
    _assert_all_finite(a)


def test_c5b_min_record_original_operands():
    # S5: across multiple evaluations the record holds the
    # MINIMUM-headroom evaluation's ORIGINAL captured operands
    # (not aggregates, not the last evaluation).
    a, o = _obs()
    _f(o, cash=100000.0, pend=4000.0, need=500.0, avail=96000.0)
    _f(o, cash=200000.0, pend=0.0, need=0.0, avail=200000.0)
    _f(o, cash=150000.0, pend=0.0, need=0.0, avail=150000.0)
    end = a.UtcTime
    o.emit()
    s = _summary(o, end)
    check("C5-B S5 f14 = min head", s[14] == 95500.0, "f14=%s" % s[14])
    check("C5-B S5 record = first eval's ORIGINAL operands",
          s[76] == 1 and s[77] == 100000.0 and s[78] == 4000.0
          and s[79] == 500.0 and s[80] == 96000.0,
          "f76=%s f77=%s f78=%s f79=%s f80=%s"
          % (s[76], s[77], s[78], s[79], s[80]))


def test_c5b_equal_minima_keep_first():
    # S6: equal minima keep the FIRST evaluation (strict <).
    a, o = _obs()
    _f(o, cash=100000.0, pend=0.0, need=500.0, avail=90500.0)
    _f(o, cash=100000.0, pend=0.0, need=1000.0, avail=91000.0)
    end = a.UtcTime
    o.emit()
    s = _summary(o, end)
    check("C5-B S6 first minimum retained",
          s[14] == 90000.0 and s[79] == 500.0 and s[80] == 90500.0,
          "f14=%s f79=%s f80=%s" % (s[14], s[79], s[80]))


def test_c5b_missing_vs_genuine_zero():
    # S7: all-invalid history -> NO record (f76=0) distinguishable
    # from a genuine zero-head evaluation (f76=1, f14=0.0).
    a, o = _obs()
    _f(o, cash=float("nan"), need=float("nan"), avail=float("nan"),
       outcome="funding_nonfinite")
    end = a.UtcTime
    o.emit()
    s = _summary(o, end)
    check("C5-B S7 missing record coded 0",
          s[76] == 0 and s[14] == 0.0 and s[77] == 0.0,
          "f76=%s f14=%s f77=%s" % (s[76], s[14], s[77]))
    a2, o2 = _obs()
    _f(o2, cash=100000.0, pend=0.0, need=0.0, avail=0.0)
    end2 = a2.UtcTime
    o2.emit()
    s2 = _summary(o2, end2)
    check("C5-B S7 genuine zero coded 1",
          s2[76] == 1 and s2[14] == 0.0 and s2[77] == 100000.0,
          "f76=%s f14=%s f77=%s" % (s2[76], s2[14], s2[77]))


def test_c5b_reconciliation_mixed():
    # S8: across mixed outcomes the export reconciles:
    # f11 == f75(passed) + f12(insufficient) + f13(nonfinite)
    #      + f74(unexpected).
    a, o = _obs()
    _f(o)
    _f(o, need=1000)
    _f(o, need=5000, avail=4000,
       outcome="insufficient_confirmed_cash")
    _f(o, cash=float("nan"), outcome="funding_nonfinite")
    _f(o, avail=50000, outcome="weird_outcome")
    end = a.UtcTime
    o.emit()
    s = _summary(o, end)
    check("C5-B S8 counts", s[11] == 5 and s[75] == 2 and s[12] == 1
          and s[13] == 1 and s[74] == 1,
          "f11=%s f75=%s f12=%s f13=%s f74=%s"
          % (s[11], s[75], s[12], s[13], s[74]))
    check("C5-B S8 recon identity",
          s[11] == s[75] + s[12] + s[13] + s[74], "f11=%s" % s[11])


def test_c5b_disabled_observer_noop():
    # S9: disabled observer -> funding() is a no-op (no counts,
    # no record, no exception) and emit() builds nothing.
    a = FakeAlgo()
    a.params = {"obs": "0"}
    o = ob.Cat300Observer(a)
    check("C5-B S9 disabled flag", o.enabled is False)
    o.funding("QQQ", 100000.0, 0.0, 500.0, 96000.0, "ok")
    check("C5-B S9 no counts no record",
          o._fevals == 0 and o._funsafe == 0 and o._head_rec is None)
    o.emit()
    check("C5-B S9 no charts built", len(a.charts) == 0,
          "charts=%d" % len(a.charts))


class _FA(FakeAlgo):
    def __init__(self):
        FakeAlgo.__init__(self)
        self.start_date = datetime(2023, 3, 6)


def test_b10_snapshot_ev_mut():
    # B10: ensure_snapshot() bad branch emits EV_MUT (same notify as
    # mutation_clear) so recovery cannot hide an unexplained snapshot
    # mutation from the final batch census.
    ea = ex.FakeAlgo(datetime(2023, 5, 1, 15, 50),
                     {"QQQ": 100.0, "XLE": 50.0})
    dl = ex._mk_data()
    ex._seed_px(dl, ea.time)
    ctl = ex.RebalanceController(ea, dl, ex.FakeSignals(),
                                 dl._securities["QQQ"])
    codes = []
    ctl._obs = type("_S", (), {"event": lambda s, c: codes.append(c)})()
    b = ctl.register_intent(202405, None, {"QQQ": 0.5},
                            execution_month=202406)
    check("B10 reg notify", codes == [ob.EV_REG] and
          b.phase == ex.PENDING, "codes=%s" % codes)
    check("B10 refresh emits nothing",
          ep.ensure_snapshot(ctl, b) and codes == [ob.EV_REG])
    ea.portfolio.held["QQQ"] = 5
    check("B10 blocks fail-closed",
          ep.ensure_snapshot(ctl, b) is False and
          b.phase == ex.BLOCKED and
          b.block_reason == "snapshot_mutation_unexplained")
    check("B10 emits EV_MUT",
          codes == [ob.EV_REG, ob.EV_MUT], "codes=%s" % codes)
    check("B10 repeat still counted",
          ep.ensure_snapshot(ctl, b) is False and
          codes == [ob.EV_REG] + [ob.EV_MUT] * 2)
    b.reconciled_adjustments = {"QQQ": 5}
    check("B10 absorb heals silently",
          ep.ensure_snapshot(ctl, b) and ep.ensure_snapshot(ctl, b)
          and codes == [ob.EV_REG] + [ob.EV_MUT] * 2)
    # real enabled observer: attach BEFORE the anomaly; the counter
    # must survive the heal in the final census.
    a = _FA()
    o = ob.Cat300Observer(a)
    o.enable("QQQ")
    ctl._obs = o
    b2 = ctl.register_intent(202406, None, {"QQQ": 0.6},
                             execution_month=202407)
    ea.portfolio.held["QQQ"] = 9
    check("B10 real blocked twice",
          ep.ensure_snapshot(ctl, b2) is False and
          ep.ensure_snapshot(ctl, b2) is False and
          b2.phase == ex.BLOCKED)
    b2.reconciled_adjustments = {"QQQ": 4}
    check("B10 real heal", ep.ensure_snapshot(ctl, b2))
    o.census(ctl._batches)
    o.emit()
    k = 42 + ob._EV_CODES.index(ob.EV_MUT)
    check("B10 census keeps EV_MUT", _summary(o, a.UtcTime).get(k) == 2)
    # disabled observer: event() no-ops, blocking unchanged
    a2 = _FA()
    a2.params = {}  # S9-style disabled construction (see c4 S9)
    o2 = ob.Cat300Observer(a2)
    ctl._obs = o2
    b3 = ctl.register_intent(202407, None, {"QQQ": 0.7},
                             execution_month=202408)
    ea.portfolio.held["QQQ"] = 12
    check("B10 disabled still blocks",
          ep.ensure_snapshot(ctl, b3) is False and
          b3.block_reason == "snapshot_mutation_unexplained")
    o2.census([])
    o2.emit()
    check("B10 disabled no charts", a2.charts == [])


# ---------------- Batch 11 (C10) submission/recon tests -------------
# Focused submission-accountability tests: attempts are produced by
# the REAL _submit_leg / _reconcile / _cancel_open_owned paths and
# evidence is read through the EXPORTED C3K_Summary fields 23-28 and
# 37-41. Statuses come from the exec module's own OrderStatus binding
# so the tests run under both the LEAN and stubbed AlgorithmImports.
_OS = ex.OrderStatus


class _C10Algo(ex.FakeAlgo):
    # exec harness fake + the observer-facing surface (mirrors
    # h.FakeAlgo: charts, params, get_parameter, UtcTime, margin).
    def __init__(self, now, px, held=None, cash=100000.0,
                 sync_fill=True):
        ex.FakeAlgo.__init__(self, now, px, held, cash,
                             sync_fill=sync_fill)
        self.charts = []
        self.params = {"obs": "1"}
        self._utc = datetime(2026, 8, 31, 20, 0)
        self.portfolio.total_margin_used = 0.0
        # enable() registers a session-end scheduled event
        self.date_rules = h._Rules()
        self.time_rules = h._Rules()
        self.schedule = h._Schedule()

    def get_parameter(self, k, d=""):
        return self.params.get(k, d)

    @property
    def UtcTime(self):
        return self._utc

    def add_chart(self, ch):
        self.charts.append(ch)


class _C10Exc(_C10Algo):
    def market_order(self, symbol, qty, order_properties=None):
        raise RuntimeError("simulated submission exception")


class _C10None(_C10Algo):
    def market_order(self, symbol, qty, order_properties=None):
        return None


class _C10Ev:
    # minimal native order event
    def __init__(self, oid, status):
        self.order_id, self.status = oid, status


def _c10_harness(cls=_C10Algo, ctrl_obs=False, **kw):
    a = cls(datetime(2023, 3, 1, 15, 50), ex._PX, **kw)
    dl = ex._mk_data()
    ex._seed_px(dl, a.time)
    ctl = ex.RebalanceController(a, dl, ex.FakeSignals(),
                                 dl._securities["QQQ"])
    ctl._count_sessions_since = lambda b, today: 0
    ctl.authorize("all")
    o = ob.Cat300Observer(a,
                          ctrl=ctl if ctrl_obs else None)
    o.enable("QQQ")
    return a, dl, ctl, o


def _c10_leg(b, ticker, qty, kind, base):
    leg = ex.ExecutionLeg(ex.FakeSymbol(ticker), ticker, qty,
                          kind, base)
    b.legs.append(leg)
    return leg


def _c10_census(ctl, o, end):
    o.census(ctl._batches)
    o.emit()
    return _summary(o, end)


def test_c10_success_census_identity():
    # S1: successful submission -> attempt/owned bijection, sync
    # fill, exported fields 23-25 with the reconciliation identity
    # 23 = 25+26+27+28; owned-event fields 37-41 (owned-other
    # derivable as 37-39-40-41 = 0 here).
    a, dl, ctl, o = _c10_harness()
    b = ex._reg(ctl, {"QQQ": 1.0})
    leg = _c10_leg(b, "QQQ", 100, "buy", 0)
    ctl._submit_leg(b, leg, 100)
    att = leg.attempts[0]
    check("C10 S1 attempt id + owned bijection",
          att["id"] == 1 and ctl._owned == {1: (b, leg)},
          "id=%s" % att["id"])
    check("C10 S1 sync fill terminal + booked",
          att["status"] == _OS.Filled and att["filled"] == 100
          and leg.filled_total == 100,
          "st=%s f=%s" % (att["status"], att["filled"]))
    o.order_event(_C10Ev(1, _OS.Filled), True)
    s = _c10_census(ctl, o, a.UtcTime)
    check("C10 S1 f23=1 f24=1 f25=1",
          s[23] == 1 and s[24] == 1 and s[25] == 1,
          "23=%s 24=%s 25=%s" % (s[23], s[24], s[25]))
    check("C10 S1 identity 23=25+26+27+28",
          s[23] == s[25] + s[26] + s[27] + s[28],
          "25=%s 26=%s 27=%s 28=%s" % (s[25], s[26], s[27], s[28]))
    check("C10 S1 missing-id = 23-24 = 0",
          s[23] - s[24] == 0, "23-24=%s" % (s[23] - s[24]))
    check("C10 S1 owned events 37=39 no foreign/other",
          s[37] == 1 and s[38] == 0 and s[39] == 1 and
          s[40] == 0 and s[41] == 0,
          "37=%s 38=%s 39=%s" % (s[37], s[38], s[39]))


def test_c10_submission_exception():
    # S2: market_order raising -> attempt retained id-less, batch
    # fail-closed, exception logged, the unknown attempt blocks
    # resubmission (leg_outstanding) and completion (T:unknown),
    # census counts it unresolved without a native id.
    a, dl, ctl, o = _c10_harness(_C10Exc)
    b = ex._reg(ctl, {"QQQ": 1.0})
    leg = _c10_leg(b, "QQQ", 100, "buy", 0)
    ctl._submit_leg(b, leg, 100)
    att = leg.attempts[0]
    check("C10 S2 attempt retained idless",
          len(leg.attempts) == 1 and att["id"] is None and
          att["status"] is None)
    check("C10 S2 batch fail-closed",
          b.phase == ex.BLOCKED and
          b.block_reason == "submission_exception",
          "phase=%s reason=%s" % (b.phase, b.block_reason))
    check("C10 S2 exception logged",
          any("CAT300_EXEC_SUBMIT_EXC" in m for m in a.logs))
    ok, why = ctl._gate(b, leg, 100)
    check("C10 S2 gate blocked first",
          not ok and why == "blocked:submission_exception", why)
    b.block_reason = None
    b.phase = ex.PENDING
    ok, why = ctl._gate(b, leg, 100)
    check("C10 S2 unknown blocks resubmission",
          not ok and why == "leg_outstanding:QQQ", why)
    # production _completion delegates to predicates completion(),
    # whose plans_not_ready S2 gate precedes T; mark the batch past
    # planning so the unknown-attempt T check is the one exercised.
    b.sells_planned = b.buys_planned = True
    c, w = ctl._completion(b, {"QQQ": 0}, a.portfolio.cash)
    check("C10 S2 T unknown blocks completion",
          not c and w == "T:QQQ:unknown", w)
    s = _c10_census(ctl, o, a.UtcTime)
    check("C10 S2 census unknown unresolved",
          s[23] == 1 and s[24] == 0 and s[28] == 1 and
          s[23] == s[25] + s[26] + s[27] + s[28],
          "23=%s 24=%s 28=%s" % (s[23], s[24], s[28]))


def test_c10_none_ticket():
    # S3: market_order returning None (no ticket) -> the same id-less
    # census shape with NO exception log and NO block reason; async
    # reconcile marker set; resubmission blocked leg_outstanding.
    a, dl, ctl, o = _c10_harness(_C10None)
    b = ex._reg(ctl, {"QQQ": 1.0})
    leg = _c10_leg(b, "QQQ", 100, "buy", 0)
    ctl._submit_leg(b, leg, 100)
    att = leg.attempts[0]
    check("C10 S3 attempt idless no owned",
          att["id"] is None and ctl._owned == {})
    check("C10 S3 no exception block",
          b.phase == ex.PENDING and b.block_reason is None and
          not any("SUBMIT_EXC" in m for m in a.logs))
    check("C10 S3 async reconcile marker", ctl._reconcile_needed)
    ok, why = ctl._gate(b, leg, 100)
    check("C10 S3 unknown blocks resubmission",
          not ok and why == "leg_outstanding:QQQ", why)
    s = _c10_census(ctl, o, a.UtcTime)
    check("C10 S3 census unknown unresolved",
          s[23] == 1 and s[24] == 0 and s[28] == 1,
          "23=%s 24=%s 28=%s" % (s[23], s[24], s[28]))


def test_c10_duplicate_id_overwrite():
    # S4: a duplicated native id silently overwrites _owned; the
    # id-set-attempts vs _owned cardinality mismatch is the
    # identity-level detector; reconcile updates ONLY the reachable
    # attempt (the orphan goes stale, keeping its old status).
    a, dl, ctl, o = _c10_harness()
    b1 = ex._reg(ctl, {"QQQ": 1.0})
    leg1 = _c10_leg(b1, "QQQ", 100, "buy", 0)
    ctl._submit_leg(b1, leg1, 100)
    att1 = leg1.attempts[0]
    b2 = ex._reg(ctl, {"QQQ": 1.0}, sig=202403)
    leg2 = _c10_leg(b2, "QQQ", 50, "buy", 0)
    ctl._owned[1] = (b2, leg2)
    att2 = {"id": 1, "qty": 50, "filled": 0, "status": None,
            "cancel_requested": False, "round": 0,
            "recoverable": False, "invalid_cause": ""}
    leg2.attempts.append(att2)
    check("C10 S4 owned overwritten len 1",
          len(ctl._owned) == 1 and ctl._owned[1][1] is leg2)
    n_id = sum(1 for bb in ctl._batches for l in bb.legs
               for at in l.attempts if at["id"] is not None)
    check("C10 S4 id-set vs owned mismatch detectable",
          n_id == 2 and len(ctl._owned) == 1,
          "n_id=%d owned=%d" % (n_id, len(ctl._owned)))
    a.transactions.tickets[1].status = _OS.Canceled
    ctl._reconcile()
    check("C10 S4 reachable attempt updated",
          att2["status"] == _OS.Canceled and att2["filled"] == 100,
          "st=%s" % att2["status"])
    check("C10 S4 orphan attempt stale",
          att1["status"] == _OS.Filled)
    check("C10 S4 filled_total recomputed reachable only",
          leg2.filled_total == 100 and leg1.filled_total == 100)


def test_c10_partial_cancel_replacement():
    # S5: native partial fill -> reconcile records the partial, the
    # cancel of the remainder is terminal, the replacement of the
    # residual 60 completes the leg; census 23=2/24=2/25=1/26=1/28=0.
    a, dl, ctl, o = _c10_harness()
    b = ex._reg(ctl, {"QQQ": 1.0})
    leg = _c10_leg(b, "QQQ", 100, "buy", 0)
    ctl._submit_leg(b, leg, 100)
    t = a.transactions.tickets[1]
    t.quantity_filled = 40
    t.status = None  # simulate native partial (open ticket)
    ctl._reconcile()
    att = leg.attempts[0]
    check("C10 S5 partial recorded unresolved",
          att["filled"] == 40 and leg.filled_total == 40 and
          leg.unresolved() == [att], "f=%s" % att["filled"])
    check("C10 S5 residual 60 not done",
          leg.residual() == 60 and not leg.done())
    t.status = _OS.Canceled
    ctl._reconcile()
    check("C10 S5 cancel remainder terminal",
          att["status"] == _OS.Canceled and leg.unresolved() == [])
    ctl._submit_leg(b, leg, 60)
    att2 = leg.attempts[1]
    check("C10 S5 replacement fills residual",
          att2["id"] == 2 and att2["status"] == _OS.Filled and
          att2["filled"] == 60,
          "id=%s st=%s" % (att2["id"], att2["status"]))
    check("C10 S5 filled_total sums attempts",
          leg.filled_total == 100 and leg.done(),
          "ft=%s" % leg.filled_total)
    s = _c10_census(ctl, o, a.UtcTime)
    check("C10 S5 census 23=2 24=2 25=1 26=1 28=0",
          s[23] == 2 and s[24] == 2 and s[25] == 1 and
          s[26] == 1 and s[28] == 0,
          "23=%s 24=%s 25=%s 26=%s 28=%s" %
          (s[23], s[24], s[25], s[26], s[28]))
    check("C10 S5 identity holds",
          s[23] == s[25] + s[26] + s[27] + s[28])


def test_c10_cancel_request_and_unknown_supersession():
    # S6a: a cancel REQUEST is not terminal; the native confirmation
    # heals the attempt through reconcile.
    a, dl, ctl, o = _c10_harness(sync_fill=False)
    b = ex._reg(ctl, {"QQQ": 1.0})
    leg = _c10_leg(b, "QQQ", 100, "buy", 0)
    ctl._submit_leg(b, leg, 100)
    att = leg.attempts[0]
    ctl._cancel_open_owned(b)
    check("C10 S6a request not terminal",
          att["cancel_requested"] and att["status"] is None and
          a.transactions.tickets[1].nc == 1,
          "cr=%s st=%s" % (att["cancel_requested"], att["status"]))
    a.transactions.tickets[1].status = _OS.Canceled
    ctl._reconcile()
    check("C10 S6a resolved after native confirm",
          att["status"] == _OS.Canceled and leg.unresolved() == [])
    # S6b: an id-less (unknown-outcome) attempt predating supersession
    # is skipped by cancel (cannot cancel an unowned submission) and
    # survives unresolved; production _conflicts still SEES it.
    # AUDIT CORRECTION (cloud runs d6c9561c/83c1c9ba): production
    # _conflicts (execution.py:623) iterates old.legs' unresolved
    # attempts and counts id-None ones as "unknown:{ticker}" - leg-
    # level, NOT ownership-bound (the mia.ipynb 2B draft is stale on
    # this point); an unknown attempt correctly BLOCKS supersession.
    a2, dl2, ctl2, o2 = _c10_harness()
    b3 = ex._reg(ctl2, {"QQQ": 1.0})
    leg3 = _c10_leg(b3, "QQQ", 100, "buy", 0)
    ctl2._submit_leg(b3, leg3, 100)  # id 1 filled
    leg4 = _c10_leg(b3, "QQQ", 5, "buy", 0)
    leg4.attempts.append({"id": None, "qty": 5, "filled": 0,
                          "status": None, "cancel_requested": False,
                          "round": 0, "recoverable": False,
                          "invalid_cause": ""})
    b4 = ex._reg(ctl2, {"QQQ": 1.0}, sig=202403)
    check("C10 S6b unknown survives supersession",
          leg4.attempts[0]["status"] is None and
          leg4.attempts[0]["cancel_requested"] is False)
    cf = ctl2._conflicts(b4, b3)
    check("C10 S6b unknown VISIBLE to conflicts",
          cf == ["unknown:QQQ"], "cf=%s" % (cf,))
    check("C10 S6b superseded_conflict blocks",
          b4.phase == ex.BLOCKED and
          b4.block_reason == "superseded_conflict",
          "ph=%s rs=%s" % (b4.phase, b4.block_reason))
    check("C10 S6b still_blocked persists",
          ctl2._still_blocked(b4))
    s = _c10_census(ctl2, o2, a2.UtcTime)
    check("C10 S6b census 23=2 24=1 25=1 28=1",
          s[23] == 2 and s[24] == 1 and s[25] == 1 and s[28] == 1,
          "23=%s 24=%s 25=%s 28=%s" % (s[23], s[24], s[25], s[28]))
    check("C10 S6b identity holds",
          s[23] == s[25] + s[26] + s[27] + s[28])


def test_c10_final_census_staleness():
    # S7: a native state change AFTER the last reconcile (the
    # structural on_end window: census runs before any reconcile in
    # the end hook) leaves the ATTEMPT stale; one _reconcile()
    # (read-only state sync, not a trading operation) heals the
    # census. Modeled on the async path: an OPEN attempt (id synced,
    # status None) whose native Canceled confirmation arrives after
    # the last advance - the real staleness window (a stale post-fill
    # Filled attempt cannot occur: the sync path reconciles before
    # returning and only reconcile updates attempt state).
    a, dl, ctl, o = _c10_harness(sync_fill=False)
    b = ex._reg(ctl, {"QQQ": 1.0})
    leg = _c10_leg(b, "QQQ", 100, "buy", 0)
    ctl._submit_leg(b, leg, 100)
    a.transactions.tickets[1].status = _OS.Canceled
    o.census(ctl._batches)
    o.emit()
    s = _summary(o, a.UtcTime)
    check("C10 S7 census stale unresolved",
          s[28] == 1 and s[25] == 0, "28=%s 25=%s" % (s[28], s[25]))
    ctl._reconcile()
    o.census(ctl._batches)
    o.emit()
    # same end -> identical keys; the second emit's points overwrite
    # the first in the decode dict (insertion order)
    s2 = _summary(o, a.UtcTime)
    check("C10 S7 reconcile heals census",
          s2[26] == 1 and s2[28] == 0 and
          s2[23] == s2[25] + s2[26] + s2[27] + s2[28],
          "26=%s 28=%s" % (s2[26], s2[28]))


import catalyst300_observer_att_tests as att


def main():
    test_c5b_all_valid_approvals()
    test_c5b_rejected_negative_headroom()
    test_c5b_unsafe_negative_approval()
    test_c5b_nonfinite_unsafe_approvals()
    test_c5b_min_record_original_operands()
    test_c5b_equal_minima_keep_first()
    test_c5b_missing_vs_genuine_zero()
    test_c5b_reconciliation_mixed()
    test_c5b_disabled_observer_noop()
    test_b10_snapshot_ev_mut()
    # Batch 11 (C10): submission & native order reconciliation
    test_c10_success_census_identity()
    test_c10_submission_exception()
    test_c10_none_ticket()
    test_c10_duplicate_id_overwrite()
    test_c10_partial_cancel_replacement()
    test_c10_cancel_request_and_unknown_supersession()
    test_c10_final_census_staleness()
    # Batch 11 CORRECTION: attempt-census export suite (same FAILS)
    att.run()
    print("CHECKS_FAILED=%d" % len(h.FAILS))
    for f in h.FAILS:
        print("FAILED: " + f)
    if h.FAILS:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
