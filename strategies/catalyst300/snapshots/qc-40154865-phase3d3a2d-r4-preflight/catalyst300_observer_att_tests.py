"""Batch 11 CORRECTION (C10 export): attempt-census verification.

Extends the Batch 11 C10 work: verifies the read-only attempt
census the observer emits at C3K_Batches offsets >= 600 (11 fields
per attempt record, cap 300 whole records) plus Summary fields
81-83 (controller ownership-map cardinality / attempts not
exported / native tickets observed) and the -1 sentinels when the
controller or the transactions API is absent.

Standalone module: catalyst300_observer_c5b_tests.py is within
~150 B of its 30,400 B cap and cannot host these cases readably;
this suite is INVOKED from c5b main() (the cloud runner executes
c5b), sharing the SAME FAILS list through catalyst300_observer_tests
- a failure here fails the combined run. The c5b harness
(_c10_harness/_c10_leg/_c10_census) is reused via call-time
attribute access, which keeps the cross-import safe.

Cases N1-N11: (1) ctrl-wired S1 flow record + ctrl-None -1
sentinels; (2) re-pointed ownership exports 0 (mismatch kept as
evidence); (3) cardinalities f81/f83 with an extra owned entry /
extra native ticket; (4) id-None vs id-with-no-native-ticket
shapes; (5) S5 partial/cancel/replacement exports BOTH attempts;
(6) id-None unknown-outcome attempt visible (Summary f28); (7)
suppressed reconcile keeps the cached-vs-native divergence
unrepaired; (8) emit is read-only on controller state; (9) decode
is order-independent + a dropped point decodes as None; (10) cap
300 complete records with f82 = 5; (11) a disabled observer never
reads transactions. FINAL CORRECTION adds: F83 availability
semantics (tx absent -1 vs empty-but-available 0), both spellings
of the compound statuses, missing-vs-unsupported, _NFIELDS = 83,
and duplicate attempt ids exported.

UNEXECUTED on QuantConnect cloud until the diagnostic backtest
run; per the Batch 1 acceptance convention this is never claimed
passed without that run.
"""
import catalyst300_observer_tests as h
import catalyst300_observer_c5b_tests as c5
import catalyst300_exec_tests as ex

# Test-side additive patch: the fake transactions gain the native
# get_order_tickets() API the read-only traversal reads.
ex.FakeTransactions.get_order_tickets = lambda self: list(self.tickets.values())

check = h.check
FakeAlgo = h.FakeAlgo
_summary = h._summary
ob = h.ob
_OS = ex.OrderStatus


def _at(q, oid=None, fl=0):
    # attempt dict factory (controller attempt schema)
    return {"id": oid, "qty": q, "filled": fl, "status": None,
            "cancel_requested": False, "round": 0,
            "recoverable": False, "invalid_cause": ""}


def _att_recs(pts, anchor):
    # Attempt census decode: offset >= 600; seq = (off-600)//11,
    # field j = (off-600)%11 (order-independent); an incomplete
    # group (dropped point) decodes as None.
    recs = {}
    for x, y in pts:
        off = int((x - anchor).total_seconds())
        if off >= 600:
            k = off - 600
            recs.setdefault(k // 11, {})[k % 11] = y
    return dict((s, r if len(r) == 11 else None)
                for s, r in recs.items())


def _recs(a, o):
    return _att_recs(h._series(a, "C3K_Batches").points,
                     o._anchor)


def _sub(**kw):
    # harness + one submitted QQQ buy attempt (the S1 flow)
    a, dl, ctl, o = c5._c10_harness(ctrl_obs=True, **kw)
    b = ex._reg(ctl, {"QQQ": 1.0})
    leg = c5._c10_leg(b, "QQQ", 100, "buy", 0)
    ctl._submit_leg(b, leg, 100)
    return a, ctl, o, b, leg


def test_att_export_and_sentinels():
    # N1: ctrl-wired S1 flow exports ONE complete 11-field record
    # (cached == native, owned pair match, f81/82/83 = 1/0/1);
    # N1b: a ctrl-None enabled emit leaves 81/82/83 = -1 sentinels
    # (never reads as a successful zero-order reconciliation).
    a, ctl, o, b, leg = _sub()
    s = c5._c10_census(ctl, o, a.UtcTime)
    recs = _recs(a, o)
    check("ATT N1 one complete record", len(recs) == 1 and
          recs[0] is not None and len(recs[0]) == 11)
    r = recs[0]
    check("ATT N1 fields 0-10",
          r[0] == 0 and r[1] == 0 and
          r[2] == ob._STI["QQQ"] and r[3] == 0 and r[4] == 1 and
          r[5] == 100 and r[6] == 4 and r[7] == 100 and
          r[8] == 4 and r[9] == 100 and r[10] == 1, str(r))
    check("ATT N1 f81/82/83", s[81] == 1 and s[82] == 0 and
          s[83] == 1, "81=%s 82=%s 83=%s" % (s[81], s[82], s[83]))
    a2 = FakeAlgo()
    o2 = ob.Cat300Observer(a2)
    o2.enable("QQQ")
    o2.emit()
    s2 = _summary(o2, a2.UtcTime)
    check("ATT N1b ctrl-None sentinels -1", s2[81] == -1 and
          s2[82] == -1 and s2[83] == -1,
          "81=%s 82=%s 83=%s" % (s2[81], s2[82], s2[83]))


def test_att_ownership_and_cards():
    # N2: a test-side re-point of the _owned entry to a DIFFERENT
    # leg of the same batch exports ownership 0 while the native
    # views stay identical (mismatch preserved, never repaired);
    # N3: f81 counts the ownership MAP (extra entry -> 2 vs one
    # attempt), f83 counts native tickets (extra ticket -> 2).
    a, ctl, o, b, leg = _sub()
    other = c5._c10_leg(b, "QQQ", 0, "zero", 0)
    ctl._owned[1] = (b, other)
    c5._c10_census(ctl, o, a.UtcTime)
    r = _recs(a, o)[0]
    check("ATT N2 ownership 0 + native identical", r[10] == 0 and
          r[4] == 1 and r[8] == 4 and r[9] == 100, str(r))
    a3, ctl3, o3, b3, leg3 = _sub()
    ctl3._owned[99] = (b3, leg3)
    a3.transactions.mint(77, 10)
    s3 = c5._c10_census(ctl3, o3, a3.UtcTime)
    check("ATT N3 f81=2 f83=2 one record", s3[81] == 2 and
          s3[83] == 2 and len(_recs(a3, o3)) == 1)


def test_att_missing_id_vs_no_ticket():
    # N4: an id-None attempt (f4 = -1) and an id-carrying attempt
    # with no native ticket (f4 >= 0) BOTH export f8/f9/f10 = -1;
    # the decoder distinguishes them by field 4; f81 = 0 (empty
    # ownership map).
    a, dl, ctl, o = c5._c10_harness(ctrl_obs=True)
    b = ex._reg(ctl, {"QQQ": 1.0})
    leg = c5._c10_leg(b, "QQQ", 100, "buy", 0)
    leg.attempts += [_at(5), _at(7, 5)]
    s = c5._c10_census(ctl, o, a.UtcTime)
    recs = _recs(a, o)
    check("ATT N4 two records", len(recs) == 2, str(len(recs)))
    r0, r1 = recs[0], recs[1]
    check("ATT N4 shapes", r0[4] == -1 and r1[4] == 5 and
          r0[8] == -1 and r0[9] == -1 and r0[10] == -1 and
          r1[8] == -1 and r1[9] == -1 and r1[10] == -1 and
          r0[5] == 5 and r1[5] == 7, "%s %s" % (r0, r1))
    check("ATT N4 f81=0", s[81] == 0)


def test_att_partial_replacement():
    # N5: the S5 flow exports BOTH attempts: r0 canceled partial
    # (cached 6/40, native 6/40), r1 replacement filled (qty 60,
    # 4/60/4/60, native id 2); both owned pairs match.
    a, ctl, o, b, leg = _sub()
    t = a.transactions.tickets[1]
    t.quantity_filled = 40
    t.status = None
    ctl._reconcile()
    t.status = _OS.Canceled
    ctl._reconcile()
    ctl._submit_leg(b, leg, 60)
    s = c5._c10_census(ctl, o, a.UtcTime)
    recs = _recs(a, o)
    check("ATT N5 two records", len(recs) == 2, str(len(recs)))
    r0, r1 = recs[0], recs[1]
    check("ATT N5 r0 canceled partial", r0[5] == 100 and
          r0[6] == 6 and r0[7] == 40 and r0[8] == 6 and
          r0[9] == 40 and r0[10] == 1, str(r0))
    check("ATT N5 r1 replacement filled", r1[5] == 60 and
          r1[6] == 4 and r1[7] == 60 and r1[8] == 4 and
          r1[9] == 60 and r1[10] == 1 and r1[4] == 2, str(r1))
    check("ATT N5 f81=2 both ids owned", s[81] == 2)


def test_att_unknown_and_stale():
    # N6: an id-None unknown-outcome attempt (S6b flow) is
    # exported with f4/f6/f8 = -1 and its qty; Summary f28 counts
    # it at the controller layer; N7: with reconcile suppressed
    # the export keeps BOTH views (cached f6=-1/f7=0 stale vs
    # native f8=4/f9=100) - divergence kept as evidence.
    a, dl, ctl, o = c5._c10_harness(ctrl_obs=True)
    b = ex._reg(ctl, {"QQQ": 1.0})
    leg = c5._c10_leg(b, "QQQ", 100, "buy", 0)
    ctl._submit_leg(b, leg, 100)
    leg.attempts.append(_at(5))
    s = c5._c10_census(ctl, o, a.UtcTime)
    recs = _recs(a, o)
    r1 = recs[1]
    check("ATT N6 unknown exported", len(recs) == 2 and
          r1[4] == -1 and r1[6] == -1 and r1[8] == -1 and
          r1[5] == 5 and r1[10] == -1 and s[28] == 1, str(r1))
    a7, ctl7, o7, b7, leg7 = _sub(sync_fill=False)
    a7.transactions.tickets[1].status = _OS.Filled
    a7.transactions.tickets[1].quantity_filled = 100
    c5._c10_census(ctl7, o7, a7.UtcTime)
    r7 = _recs(a7, o7)[0]
    check("ATT N7 stale cached vs native filled", r7[6] == -1 and
          r7[7] == 0 and r7[8] == 4 and r7[9] == 100, str(r7))


def test_att_read_only_and_decode():
    # N8: emit is read-only on the controller - attempts, the
    # ownership-map identities and filled totals are identical
    # before/after census+emit (two batches, two attempts); N9:
    # the decode is order-independent and a dropped point makes
    # its group incomplete (None).
    a, ctl, o, b, leg = _sub()
    b2 = ex._reg(ctl, {"QQQ": 1.0}, sig=202403)
    ctl._submit_leg(b2, c5._c10_leg(b2, "QQQ", 50, "buy", 0), 50)

    def sn():
        return ([(x.get("id"), x.get("status"), x.get("filled"))
                 for bb in ctl._batches for l in bb.legs
                 for x in l.attempts],
                [(k, id(v[0]), id(v[1]))
                 for k, v in ctl._owned.items()])
    before = sn()
    c5._c10_census(ctl, o, a.UtcTime)
    check("ATT N8 emit read-only", sn() == before)
    pts = list(h._series(a, "C3K_Batches").points)
    r1 = _att_recs(pts, o._anchor)[0]
    d1 = _att_recs(pts[:-1], o._anchor)
    check("ATT N9 reorder + dropped point",
          _att_recs(list(reversed(pts)), o._anchor)[0] == r1 and
          r1[4] == 1 and len(d1) == 2 and d1[1] is None)


def test_att_cap_and_disabled():
    # N10: 305 attempts export 300 COMPLETE records (whole-record
    # cap; max seq 299) and f82 = 5; N11: a disabled observer
    # emits nothing and never reads transactions (the emit guard
    # precedes the traversal).
    a, dl, ctl, o = c5._c10_harness(ctrl_obs=True)
    b = ex._reg(ctl, {"QQQ": 1.0})
    leg = c5._c10_leg(b, "QQQ", 100, "buy", 0)
    leg.attempts += [_at(1) for _ in range(305)]
    s = c5._c10_census(ctl, o, a.UtcTime)
    recs = _recs(a, o)
    check("ATT N10 300 complete records", len(recs) == 300 and
          all(r is not None for r in recs.values()) and
          max(recs) == 299)
    check("ATT N10 f82=5", s[82] == 5, "82=%s" % s[82])

    class _Tx:
        n = 0

        def get_order_tickets(self):
            self.n += 1
            return []
    a2 = FakeAlgo()
    a2.params = {"obs": "0"}
    a2.transactions = _Tx()
    o2 = ob.Cat300Observer(a2, ctrl=type("C", (), {"_owned": {},
                                                   "_batches": []})())
    check("ATT N11 disabled flag", o2.enabled is False)
    o2.emit()
    check("ATT N11 zero reads no charts",
          a2.transactions.n == 0 and len(a2.charts) == 0)


def test_att_f83_and_status_names():
    # F83: controller present + transactions ABSENT -> f83 = -1
    # (unavailable) while an empty-but-AVAILABLE collection is 0
    # (the pre-fix bug exported 0 for both); STC: camelCase and
    # SNAKE_CASE spellings of the three compound statuses map
    # identically (underscore-stripped keys), missing (-1) and
    # unsupported (0) stay distinguishable; DUP: two attempts
    # sharing one native id export BOTH records (duplicates
    # visible, never deduped), same native views.
    a2 = FakeAlgo()
    o2 = ob.Cat300Observer(a2, ctrl=type("C", (), {"_owned": {},
                                                   "_batches": []})())
    o2.enable("QQQ")
    o2.emit()
    s2 = _summary(o2, a2.UtcTime)
    check("ATT F83 tx absent -1", s2[83] == -1 and s2[81] == 0,
          "83=%s 81=%s" % (s2[83], s2[81]))
    a3, dl3, ctl3, o3 = c5._c10_harness(ctrl_obs=True)
    s3 = c5._c10_census(ctl3, o3, a3.UtcTime)
    check("ATT F83 empty collection 0", s3[83] == 0 and s3[81] == 0,
          "83=%s 81=%s" % (s3[83], s3[81]))
    check("ATT STC camelCase", ob._stc("PartiallyFilled") == 3 and
          ob._stc("CancelPending") == 9 and
          ob._stc("UpdateSubmitted") == 10)
    check("ATT STC snake_case", ob._stc("PARTIALLY_FILLED") == 3 and
          ob._stc("CANCEL_PENDING") == 9 and
          ob._stc("UPDATE_SUBMITTED") == 10)
    check("ATT STC missing vs unsupported",
          ob._stc(None) == -1 and ob._stc("WHAT") == 0 and
          ob._NFIELDS == 83)
    a4, dl4, ctl4, o4 = c5._c10_harness(ctrl_obs=True)
    b4 = ex._reg(ctl4, {"QQQ": 1.0})
    leg4 = c5._c10_leg(b4, "QQQ", 100, "buy", 0)
    ctl4._submit_leg(b4, leg4, 100)
    leg4.attempts.append(_at(50, 1))
    s4 = c5._c10_census(ctl4, o4, a4.UtcTime)
    recs = _recs(a4, o4)
    check("ATT DUP ids visible", len(recs) == 2 and
          recs[0][4] == 1 and recs[1][4] == 1 and
          recs[0][8] == recs[1][8] and recs[0][9] == recs[1][9] and
          recs[0][10] == 1 and recs[1][10] == 1 and s4[83] == 1,
          str(sorted(recs)))


def run():
    test_att_export_and_sentinels()
    test_att_ownership_and_cards()
    test_att_missing_id_vs_no_ticket()
    test_att_partial_replacement()
    test_att_unknown_and_stale()
    test_att_read_only_and_decode()
    test_att_cap_and_disabled()
    test_att_f83_and_status_names()
