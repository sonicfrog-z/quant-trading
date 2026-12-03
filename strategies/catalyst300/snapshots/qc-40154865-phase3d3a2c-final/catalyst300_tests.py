"""Catalyst 300 Phase 1B deterministic test suite.

Pure-Python scenarios over the core state machines. Each test returns a
row (name, expected, actual, pass). Legacy replicas are run alongside the
corrected machines so the original defects are demonstrated as failures
marked LEGACY_DEMO.
"""

__version__ = "1.0.0"

from catalyst300_core import (SmartLeverageFSM, SmartLeverageLegacyFSM,
                              EnergyBreakerFSM, DORMANT, ARMED, DEPLOYED)

M = 0.005  # generic positive momentum vs cash
CASH = -0.001
QQQ = 100.0


def _drive_sl(fsm, months):
    """months: list of (ym, close, qwa, bwa, has_qqq) tuples.

    Trace rows are (ym, deployed_bool, transition, state_string).
    """
    trace = []
    for ym, close, qwa, bwa, hq in months:
        r = fsm.on_month_end(ym, close, qwa, bwa, hq)
        trace.append((ym, r["deployed"], r["transition"], fsm.state))
    return fsm, trace


def _states(trace):
    return [t[3] for t in trace]


def sl_tests():
    rows = []

    def check(name, expected, actual, demo=False):
        ok = expected == actual
        rows.append((name + (" LEGACY_DEMO" if demo else ""),
                     expected, actual, ok))

    # T1: arm then deploy on a later confirmation month.
    fsm, tr = _drive_sl(SmartLeverageFSM(), [
        (202001, 100.0, 0.0, 0.0, True),    # ATH 100, dd 0 -> DORMANT
        (202002, 85.0, CASH, 0.0, True),    # dd 15% -> ARMED (no deploy)
        (202003, 88.0, M, 0.0, True),       # confirm -> DEPLOYED
        (202004, 90.0, M, 0.0, True),       # held
    ])
    check("T1 arm-then-deploy", [DORMANT, ARMED, DEPLOYED, DEPLOYED], _states(tr))

    # T2: no deploy on the arming month-end itself (same-decision block).
    fsm, tr = _drive_sl(SmartLeverageFSM(), [
        (202001, 100.0, 0.0, 0.0, True),
        (202002, 80.0, M, 0.0, True),       # dd 20% AND momentum ok -> armed only
    ])
    check("T2 no arm+deploy same decision", [DORMANT, ARMED], _states(tr))

    # T3: 13-month cap - deployment month counts as month 1; exit decided at
    # the month-end that would begin a 14th leveraged holding month; exactly
    # 13 leveraged holding months. Close sits exactly at 0.90 * ATH: this is
    # also the arming-boundary regression (dd must be >= 10% here).
    months = [(200001, 100.0, 0.0, 0.0, True)]
    ym = 200001
    for _ in range(15):  # 200002..200104 (year-wrapping calendar months)
        ym = ym + 1 if ym % 100 < 12 else ym + 89
        months.append((ym, 90.0, M, 0.0, True))
    fsm, tr = _drive_sl(SmartLeverageFSM(), months)
    held = sum(1 for t in tr if t[1])
    cap_exit = next(t for t in tr if t[2] == "exit:13m cap")
    check("T3 cap holds exactly 13 months", 13, held)
    check("T3 cap exit ym is 14th leveraged month-end", 200104, cap_exit[0])

    # T4: no same-month redeployment after a cap exit (fix 3.1).
    fsm, tr = _drive_sl(SmartLeverageFSM(), [
        (202001, 100.0, 0.0, 0.0, True),
        (202002, 80.0, CASH, 0.0, True),    # armed
        (202003, 85.0, M, 0.0, True),       # deploy month 1
        (202004, 86.0, M, 0.0, True), (202005, 87.0, M, 0.0, True),
        (202006, 88.0, M, 0.0, True), (202007, 89.0, M, 0.0, True),
        (202008, 90.0, M, 0.0, True), (202009, 91.0, M, 0.0, True),
        (202010, 92.0, M, 0.0, True), (202011, 93.0, M, 0.0, True),
        (202012, 94.0, M, 0.0, True), (202101, 95.0, M, 0.0, True),
        (202102, 96.0, M, 0.0, True),       # month 11
        (202103, 97.0, M, 0.0, True),       # month 12
        (202104, 98.0, M, 0.0, True),       # month 13
        (202105, 99.0, M, 0.0, True),       # cap exit; conditions still hold
    ])
    check("T4 no same-step redeploy after cap exit",
          ["exit:13m cap", None], [tr[-2][2], tr[-1][2]])
    # And no redeploy the next month without a fresh re-arm: dd < 10% now.
    r = fsm.on_month_end(202106, 100.0, M, 0.0, True)
    check("T4b redeploy needs fresh arm (recovered)", False, r["deployed"])

    # T5: spent arming - after an exit, no redeploy next month-end even with
    # dd >= 10% and momentum ok, until a fresh arm month-end passed (fix 3.3).
    fsm, tr = _drive_sl(SmartLeverageFSM(), [
        (202001, 100.0, 0.0, 0.0, True),
        (202002, 80.0, CASH, 0.0, True),
        (202003, 85.0, M, 0.0, True),       # deploy
        (202004, 86.0, CASH, 0.0, True),    # momentum exit
        (202005, 84.0, M, 0.0, True),       # dd >= 10%, momentum ok
    ])
    check("T5 no stale-arming redeploy", False, _states(tr)[-1] == DEPLOYED)
    r = fsm.on_month_end(202006, 84.0, M, 0.0, True)  # fresh arm was 202005
    check("T5b re-arm then deploy", True, r["deployed"])

    # T6: re-arm during a continuing drawdown, deploy two months later.
    fsm, tr = _drive_sl(SmartLeverageFSM(), [
        (202001, 100.0, 0.0, 0.0, True),
        (202002, 80.0, CASH, 0.0, True),    # arm
        (202003, 75.0, M, 0.0, True),       # deploy
        (202004, 76.0, CASH, 0.0, True),    # momentum exit
        (202005, 74.0, M, 0.0, True),       # dd >= 10% -> fresh arm only
        (202006, 75.0, M, 0.0, True),       # confirm -> deploy
    ])
    check("T6 re-arm in continuing decline then deploy",
          ["exit:momentum below cash", "arm", "deploy"],
          [tr[3][2], tr[4][2], tr[5][2]])

    # T7: recovery within 10% of high disarms (pullback used up).
    fsm, tr = _drive_sl(SmartLeverageFSM(), [
        (202001, 100.0, 0.0, 0.0, True),
        (202002, 85.0, CASH, 0.0, True),    # arm
        (202003, 95.0, M, 0.0, True),       # dd 5% -> disarm, no deploy
    ])
    check("T7 disarm on recovery within 10pct", [DORMANT, ARMED, DORMANT],
          _states(tr))

    # T8/T9: momentum and regime exits.
    fsm, tr = _drive_sl(SmartLeverageFSM(), [
        (202001, 100.0, 0.0, 0.0, True),
        (202002, 80.0, CASH, 0.0, True),
        (202003, 82.0, M, 0.0, True),       # deploy
        (202004, 81.0, 0.0, 0.0, True),     # tie -> momentum exit
    ])
    check("T8 momentum tie is an exit (tie=below convention)",
          "exit:momentum below cash", tr[3][2])
    fsm, tr = _drive_sl(SmartLeverageFSM(), [
        (202001, 100.0, 0.0, 0.0, True),
        (202002, 80.0, CASH, 0.0, True),
        (202003, 82.0, M, 0.0, True),
        (202004, 83.0, M, 0.0, False),      # regime without QQQ
    ])
    check("T9 regime exit", "exit:regime left tech", tr[3][2])

    # T10/T11/T12: confirmation timing.
    fsm, tr = _drive_sl(SmartLeverageFSM(), [
        (202001, 100.0, 0.0, 0.0, True),
        (202002, 80.0, CASH, 0.0, True),
        (202003, 78.0, CASH, 0.0, True),    # still armed, no confirm
        (202004, 79.0, M, 0.0, True),       # confirm at month-end after arming
    ])
    check("T12 stays armed without confirmation", [DORMANT, ARMED, ARMED, DEPLOYED],
          _states(tr))

    # T13: ATH update is incremental (new high raises the reference).
    fsm, tr = _drive_sl(SmartLeverageFSM(), [
        (202001, 100.0, 0.0, 0.0, True),
        (202002, 110.0, 0.0, 0.0, True),    # new ATH
        (202003, 100.0, 0.0, 0.0, True),    # dd 9.09% -> still dormant
    ])
    check("T13 incremental ATH no false arm", [DORMANT, DORMANT, DORMANT],
          _states(tr))

    # LEGACY DEMO - the original implementation's defect: a cap exit with
    # momentum and regime conditions still holding AND dd still >= 10%
    # redeploys in the same month-end evaluation (the stale arming from the
    # original trigger), defeating the duration cap and the
    # one-trigger-one-deployment rule. Path: flat at 85 (dd 10% vs ATH 100).
    seq = [(202001, 100.0, 0.0, 0.0, True),
           (202002, 85.0, CASH, 0.0, True),   # arm
           (202003, 85.0, M, 0.0, True)]      # deploy month 1
    ym = 202003
    for _ in range(15):                        # 202004..202018
        ym = ym + 1 if ym % 100 < 12 else ym + 89
        seq.append((ym, 85.0, M, 0.0, True))
    fsm, tr = _drive_sl(SmartLeverageLegacyFSM(), seq)
    # 202104 would be the 14th leveraged month-end (cap exit), but the
    # stale arming redeploys in the SAME evaluation:
    check("T14 LEGACY_DEMO same-eval redeploy after cap exit",
          True, tr[15][1], demo=True)
    check("T14 LEGACY_DEMO exit transition overwritten by redeploy",
          "deploy", tr[15][2], demo=True)
    check("T14 LEGACY_DEMO deployment continues next month",
          True, tr[16][1], demo=True)

    # T15: the corrected FSM in the IDENTICAL scenario: cap exit at 202104
    # spends the arming; re-arm at 202105; deploy only at 202106.
    fsm, tr = _drive_sl(SmartLeverageFSM(), seq)
    check("T15 corrected cap exit spends arming",
          ["exit:13m cap", False], [tr[15][2], tr[15][1]])
    check("T15 holds exactly 13 months", 13,
          sum(1 for t in tr[:15] if t[1]))
    check("T15 redeploy only after fresh arm+confirm",
          ["arm", "deploy"], [tr[16][2], tr[17][2]])

    # Phase 1C: persist=True - the ARMED state survives drawdown recovery
    # (official DMS FAQ: "the drawdown condition is NOT re-tested at
    # deployment"; arm can wait years; deployments near recent highs).
    # P1: Dec-2023 pattern - arm, recover below 10% (no cancel), deploy on
    # the later confirmation month with QQQ in the allocation.
    fsm, tr = _drive_sl(SmartLeverageFSM(persist=True), [
        (202309, 100.0, 0.0, 0.0, True),
        (202310, 88.0, CASH, 0.0, True),    # dd 12% -> ARMED
        (202311, 95.0, CASH, 0.0, True),    # dd 5%, momentum below cash -> hold arm
        (202312, 96.0, M, 0.0, True),       # confirm (dd 4%) -> DEPLOY
    ])
    check("P1 arm persists through recovery then deploys",
          [DORMANT, ARMED, ARMED, DEPLOYED], _states(tr))

    # P2: confirmation while ARMED in a month whose regime has no QQQ does
    # not spend the arm; deployment waits for a QQQ-containing cell.
    fsm, tr = _drive_sl(SmartLeverageFSM(persist=True), [
        (202309, 100.0, 0.0, 0.0, True),
        (202310, 88.0, CASH, 0.0, False),   # arm; commodities cell
        (202311, 90.0, M, 0.0, False),      # momentum ok but no QQQ cell
        (202312, 91.0, M, 0.0, True),       # QQQ cell -> DEPLOY
    ])
    check("P2 non-tech confirmation does not spend arm",
          [DORMANT, ARMED, ARMED, DEPLOYED], _states(tr))

    # P3: Jun-2025 pattern - arm at dd 10.1%, still armed at dd 8.8%, deploy
    # at dd ~0.5% (near the high) once momentum confirms with QQQ present.
    fsm, tr = _drive_sl(SmartLeverageFSM(persist=True), [
        (202501, 100.0, 0.0, 0.0, True),
        (202503, 89.9, CASH, 0.0, False),   # dd 10.1% -> ARMED
        (202504, 91.2, M, 0.0, False),      # dd 8.8% - no cancel, no QQQ cell
        (202505, 99.5, M, 0.0, True),       # dd 0.5% -> DEPLOY near high
    ])
    check("P3 deploy near high from standing arm",
          [DORMANT, ARMED, ARMED, DEPLOYED], _states(tr))

    # P4: deployment with the reference at a NEW all-time high (dd=0) from
    # an earlier arm - official Jun 2020 - Jan 2021 episode shape.
    fsm, tr = _drive_sl(SmartLeverageFSM(persist=True), [
        (202001, 100.0, 0.0, 0.0, True),
        (202002, 85.0, CASH, 0.0, True),    # arm
        (202003, 101.0, M, 0.0, True),      # new ATH, dd 0 -> DEPLOY
    ])
    check("P4 deploy at new ATH from standing arm",
          [DORMANT, ARMED, DEPLOYED], _states(tr))

    # P5: post-exit "pullback used up" - after an exit, a shallow dd with
    # favorable momentum must NOT redeploy; a fresh 10% decline is required.
    fsm, tr = _drive_sl(SmartLeverageFSM(persist=True), [
        (202001, 100.0, 0.0, 0.0, True),
        (202002, 80.0, CASH, 0.0, True),    # arm
        (202003, 85.0, M, 0.0, True),       # deploy
        (202004, 86.0, CASH, 0.0, True),    # momentum exit (arming spent)
        (202005, 95.0, M, 0.0, True),       # dd 5% - no fresh arm
        (202006, 95.0, M, 0.0, True),       # still DORMANT
        (202007, 80.0, CASH, 0.0, True),    # fresh arm
        (202008, 82.0, M, 0.0, True),       # deploy
    ])
    check("P5 pullback used up after exit",
          [DORMANT, ARMED, DEPLOYED, DORMANT, DORMANT, DORMANT, ARMED,
           DEPLOYED], _states(tr))

    # P6: persist boundary - exact 10% arm still fires with persist=True
    # (dd=(ath-close)/ath form), and no same-step deploy.
    fsm, tr = _drive_sl(SmartLeverageFSM(persist=True), [
        (202001, 100.0, 0.0, 0.0, True),
        (202002, 90.0, M, 0.0, True),       # dd exactly 10% -> ARM only
    ])
    check("P6 persist exact-boundary arm no same-step deploy",
          [DORMANT, ARMED], _states(tr))

    # P7: contrast - default FSM (persist=False) still disarms at T7's
    # recovery; persist FSM stays ARMED in the identical scenario.
    fsm_a, tr_a = _drive_sl(SmartLeverageFSM(), [
        (202001, 100.0, 0.0, 0.0, True),
        (202002, 85.0, CASH, 0.0, True),
        (202003, 95.0, CASH, 0.0, True)])
    fsm_b, tr_b = _drive_sl(SmartLeverageFSM(persist=True), [
        (202001, 100.0, 0.0, 0.0, True),
        (202002, 85.0, CASH, 0.0, True),
        (202003, 95.0, CASH, 0.0, True)])
    check("P7 persist vs default recovery contrast",
          [DORMANT, ARMED, DORMANT], _states(tr_a))
    check("P7b persist stays armed on recovery",
          [DORMANT, ARMED, ARMED], _states(tr_b))
    return rows


def cb_tests():
    rows = []

    def check(name, expected, actual, demo=False):
        rows.append((name + (" LEGACY_DEMO" if demo else ""),
                     expected, actual, expected == actual))

    fsm = EnergyBreakerFSM()
    seq = [61.0, 62.0, 64.0, 65.0]  # high water 65
    acts = [fsm.on_close(c, True) for c in seq]
    check("B1 stretch high water updates", ["", "", "", ""], acts)
    check("B1 high value", 65.0, fsm.stretch_high)

    acts = [fsm.on_close(c, True) for c in [60.0, 57.0]]  # -7.7%, -12.3%
    check("B2 decline under 15pct no trip", ["", ""], acts)
    check("B2 still inactive", False, fsm.active)

    act = fsm.on_close(55.0, True)  # 55 <= 0.85*65 = 55.25 -> trip
    check("B3 trip at 15pct below stretch high", "trip", act)
    check("B3 trip high frozen", 65.0, fsm.trip_high)

    acts = [fsm.on_close(c, True) for c in [52.0, 56.0]]
    check("B4 stays in CAOS while active", ["", ""], acts)

    act = fsm.on_close(58.0, True)  # 58 < 0.9*65 = 58.5 -> no recover
    check("B5 partial recovery below 10pct no recover", "", act)
    act = fsm.on_close(59.0, True)  # >= 58.5 -> recover
    check("B6 recovery to within 10pct returns to XLE", "recover", act)
    check("B6 stretch high reset on recovery", 59.0, fsm.stretch_high)

    # B7: regime leaves XLE-full - breaker cleared for a fresh cycle.
    fsm = EnergyBreakerFSM()
    fsm.on_close(65.0, True)
    fsm.on_close(50.0, True)  # trip
    fsm.on_regime_left_xle_full()
    check("B7 regime change clears breaker", False, fsm.active)
    check("B7 stretch high cleared", None, fsm.stretch_high)
    act = fsm.on_close(55.0, False)  # not xle-full: no trip logic
    check("B7b no trip logic outside XLE-full", "", act)

    # B8: fresh cycle after recovery - a new 15% decline trips again.
    fsm = EnergyBreakerFSM()
    for c in [65.0, 55.0, 59.0]:  # trip then recover
        fsm.on_close(c, True)
    # New stretch high 62 -> fresh trip level 0.85*62 = 52.7; 52 trips.
    acts = [fsm.on_close(c, True) for c in [62.0, 59.0, 52.0]]
    check("B8 new cycle can trip again", ["", "", "trip"], acts)

    # B9: recovery is reported by the FSM whenever price returns to within
    # 10% of the trip high while still active; the ENGINE gates the XLE
    # buy on the regime still being XLE-full (see main.py _cb_act). The
    # month-end regime change clears the breaker separately (B7).
    fsm = EnergyBreakerFSM()
    fsm.on_close(65.0, True)
    fsm.on_close(50.0, True)
    act = fsm.on_close(60.0, False)
    check("B9 FSM reports recovery; engine gates the trade", "recover", act)

    # B10: active breaker survives a month-end with regime still XLE-full.
    # (Engine-level rule; validated structurally: FSM state is untouched by
    # month-end evaluation - verified by the main.py override unit path.)
    return rows


def run_all_tests():
    return sl_tests() + cb_tests()


# =========================================================================
# Production-path assertions (3D-3A-2C-R section 9). Pinned R-fix map:
# (1) data.py feed_daily strictly-chronological exactly-once feeding;
# (2) fill-forward rejection; (3) invalid-close skip; (4) _plan_sells
# clamp via pending_sells; (5) plan_buys immaterial residual skip;
# (6) residual-revision sell charged as a replacement round; (7)
# has_pending_work BLOCKED counting (main.py on_data advance gate);
# (8) close_review unresolved observability; (9) register_breaker
# event-key dedup. Disclosed seams: controller scenarios reuse the
# exec_tests harness (FakeAlgo/DataLayer(None)); the section 5/6 book
# mutations are synthetic apply_fill injections; section 4 calls the
# production planner directly on a hand-built ExecutionBatch.
def r_fix_tests():
    from datetime import datetime as DT
    from catalyst300_exec_tests import (_harness, _reg, _fill_owned,
                                        _cancel_owned)
    from catalyst300_exec_predicates import (pending_sells,
                                             has_pending_work,
                                             close_review)
    from catalyst300_execution import (ExecutionBatch, BLOCKED, MANUAL,
                                       COMPLETE, OrderStatus)
    from catalyst300_data import DataLayer

    rows = []

    def ck(name, cond, detail=""):
        rows.append((name, bool(cond)))
        if not cond:
            print("R9FAIL %s %s" % (name, detail))

    class _StubHist:
        def __init__(self, bars):
            self._b = bars

        def __getitem__(self, tp):
            return lambda *a, **k: self._b

    class _StubA:
        def __init__(self, now, bars):
            self.time, self._b, self.logs = now, bars, []

        def log(self, m):
            self.logs.append(str(m))

        @property
        def history(self):
            return _StubHist(self._b)

    class _B:
        def __init__(self, y, m, d, c, ff=False):
            self.end_time = DT(y, m, d)
            self.close = c
            self.is_fill_forward = ff

    def mkdl(bars, now):
        dl = DataLayer(None)
        dl._a = _StubA(now, bars)
        dl._symbols["XLE"] = "XLE"  # stub history ignores the symbol
        dl._me_closes["XLE"] = {}
        return dl

    d = lambda y, m, dd: DT(y, m, dd).date()
    now = DT(2023, 3, 10)

    # R9-1 feed_daily exactly-once chronology (overlapping windows)
    dl = mkdl([_B(2023, 3, 3, 42.0), _B(2023, 3, 6, 43.0)], now)
    out = dl.feed_daily("XLE", now=now)
    ck("R9-1a first feed returns all new sessions",
       out == [(d(2023, 3, 3), 42.0), (d(2023, 3, 6), 43.0)], str(out))
    dl._a._b = [_B(2023, 3, 1, 40.0), _B(2023, 3, 3, 41.0),
                _B(2023, 3, 6, 44.0), _B(2023, 3, 8, 45.0)]
    out = dl.feed_daily("XLE", now=now)
    ck("R9-1b overlap re-feeds only the strictly-new session",
       out == [(d(2023, 3, 8), 45.0)], str(out))
    ck("R9-1c consumed close never re-fed; latest wins",
       dl._me_closes["XLE"] == {202303: 45.0}
       and dl._bar_date["XLE"] == d(2023, 3, 8))

    # R9-2 fill-forward rejection
    dl = mkdl([_B(2023, 3, 3, 42.0), _B(2023, 3, 6, 50.0, ff=True),
               _B(2023, 3, 8, 45.0)], now)
    out = dl.feed_daily("XLE", now=now)
    ck("R9-2 fill-forward bar rejected",
       out == [(d(2023, 3, 3), 42.0), (d(2023, 3, 8), 45.0)]
       and dl._me_closes["XLE"][202303] == 45.0, str(out))

    # R9-3 invalid close skipped without advancing the bar date
    dl = mkdl([_B(2023, 3, 3, float("nan")), _B(2023, 3, 6, 42.0)], now)
    out = dl.feed_daily("XLE", now=now)
    ck("R9-3 invalid close skipped without advancing bar date",
       out == [(d(2023, 3, 6), 42.0)]
       and dl._bar_date["XLE"] == d(2023, 3, 6), str(out))

    # R9-4 _plan_sells clamp: other batch's pending sell
    algo, dl, sig, ctl = _harness(now=DT(2023, 4, 3, 15, 50),
                                  held={"XLE": 100}, sync_fill=False)
    b1 = _reg(ctl, {"XLE": 0.02}, sig=202303)
    ctl.advance()
    ck("R9-4a other batch's sell is pending (-61)",
       pending_sells(ctl, None, "XLE") == -61
       and pending_sells(ctl, b1, "XLE") == 0)
    b2 = ExecutionBatch(202304, {"XLE": 0.02})
    b2.execution_month = 202304
    ctl._batches.append(b2)
    ok = ctl._plan_sells(b2)
    ck("R9-4b clamp: fully-covered reduction plans no leg, no block",
       ok and b2.legs == [] and b2.sells_planned
       and b2.phase != BLOCKED and b2.block_reason is None)
    algo, dl, sig, ctl = _harness(now=DT(2023, 4, 3, 15, 50),
                                  held={"XLE": 100}, sync_fill=False)
    b1 = _reg(ctl, {"XLE": 0.02}, sig=202303)
    ctl.advance()
    b2 = ExecutionBatch(202304, {"XLE": 0.001})
    b2.execution_month = 202304
    ctl._batches.append(b2)
    ctl._plan_sells(b2)
    ck("R9-4c clamp: partial coverage plans the residual only",
       len(b2.legs) == 1 and b2.legs[0].planned_qty == -38
       and b2.legs[0].kind == "sell"
       and b2.phase != BLOCKED)

    # R9-5 late reduction, immaterial residual: skipped, no revision
    # (R2d-R premise: TPV-driven stage-2 re-target, not a declared
    # transfer - TPV 98,000 -> tgt 38 vs held 39 = -1 @50 = $50 <=
    # max($100, 0.5% x 98,000) -> immaterial skip; census 39==39).
    algo, dl, sig, ctl = _harness(now=DT(2023, 4, 3, 15, 50),
                                  held={"XLE": 400}, sync_fill=False)
    b = _reg(ctl, {"XLE": 0.02}, sig=202303)
    ctl.advance()
    _fill_owned(ctl, algo)
    algo.portfolio.total_portfolio_value = 98000.0
    ctl.advance()
    ck("R9-5a immaterial residual: no revision leg, buys planned",
       b.buys_planned
       and not [l for l in b.legs if getattr(l, "revision", False)])
    ck("R9-5b immaterial re-target reconciles",
       b.phase == COMPLETE)

    # R9-6 material residual: revision sell, charged replacement
    # (R2d-R premise: TPV-driven stage-2 re-target, not a declared
    # transfer - TPV 50,000 -> tgt int(19.8)=19 vs held 39 = -20 @50
    # = $1,000 > max($100, 0.5% x 50,000) -> material revision).
    algo, dl, sig, ctl = _harness(now=DT(2023, 4, 3, 15, 50),
                                  held={"XLE": 400}, sync_fill=False)
    b = _reg(ctl, {"XLE": 0.02}, sig=202303)
    ctl.advance()
    _fill_owned(ctl, algo)
    algo.portfolio.total_portfolio_value = 50000.0
    ctl.advance()
    rev = [l for l in b.legs if getattr(l, "revision", False)]
    # disclosure: the real _drive re-submits sells AFTER stage-2
    # planning, so the revision sell is planned and submitted on the
    # SAME drive (advance #2); controller init applies the 1% buffer
    # (BUFFER_PCT) -> tgt 19, held 39 -> delta -20
    ck("R9-6a material residual: revision sell planned+submitted",
       len(rev) == 1 and rev[0].planned_qty == -20
       and rev[0].attempts
       and any(a["round"] == 1 for a in rev[0].attempts))
    ck("R9-6b revision charged as replacement round",
       b.current_round == 1 and b.rounds_used == 1 and b.budget == 1)
    ck("R9-6c revision logged",
       any("CAT300_EXEC_RESIDUAL_REVISION" in m for m in algo.logs))
    # R9-6d the TPV-driven revision completes: the census reconciles
    # 400-361-20 = 19 against the actual book after the fill
    # (revision baselines ignored; latest-leg adoption handles it).
    _fill_owned(ctl, algo)
    ctl.advance()
    ck("R9-6d TPV-driven revision reconciles to COMPLETE",
       b.phase == COMPLETE)

    # R9-6e P0-B discriminator: px drift AFTER the sell fill. Fresh
    # sizing re-targets (tgt int(1980/104)=19) and plans a material
    # revision (-20 @104 = $2,080 > $500 materiality). The stale
    # per-leg expectation (400-361=39) would block forever as
    # gate:R:XLE 19/39; the latest-leg rule must complete it.
    algo, dl, sig, ctl = _harness(now=DT(2023, 4, 3, 15, 50),
                                  held={"XLE": 400}, sync_fill=False)
    b = _reg(ctl, {"XLE": 0.02}, sig=202303)
    ctl.advance()
    _fill_owned(ctl, algo)
    algo.px["XLE"] = 104.0
    ctl.advance()
    _fill_owned(ctl, algo)
    ctl.advance()
    ck("R9-6e latest-leg R-rule: px-drift revision completes",
       b.phase == COMPLETE
       and algo.portfolio.held.get("XLE", 0) == 19)

    # R9-7 has_pending_work contract (on_data advance gate)
    algo, dl, sig, ctl = _harness()
    ck("R9-7a no work: has_pending_work False",
       not has_pending_work(ctl))
    b = ExecutionBatch(202303, {"XLE": 0.02})
    ctl._intent = b
    ctl._batches.append(b)
    ck("R9-7b unplanned batch is pending", has_pending_work(ctl))
    b.phase = BLOCKED
    ck("R9-7c BLOCKED batch counts as pending", has_pending_work(ctl))
    b.phase = MANUAL
    ck("R9-7d MANUAL batch does not", not has_pending_work(ctl))

    # R9-8 close_review observes unresolved, silent once resolved
    algo, dl, sig, ctl = _harness(now=DT(2023, 4, 3, 15, 50),
                                  held={"XLE": 100}, sync_fill=False)
    b = _reg(ctl, {"XLE": 0.02}, sig=202303)
    ctl.advance()
    close_review(ctl)
    n1 = sum("CAT300_EXEC_UNRESOLVED" in m for m in algo.logs)
    _fill_owned(ctl, algo)
    close_review(ctl)
    n2 = sum("CAT300_EXEC_UNRESOLVED" in m for m in algo.logs)
    ck("R9-8 unresolved observed once, silent once resolved",
       n1 == 1 and n2 == 1)

    # R9-9 breaker event-key dedup
    algo, dl, sig, ctl = _harness()
    r1 = ctl.register_breaker({"XLE": 1.0}, event_key="k1")
    r2 = ctl.register_breaker({"XLE": 1.0}, event_key="k1")
    ck("R9-9 breaker re-notification never re-mints",
       r1 is not None and r2 is None
       and any("CAT300_EXEC_BREAKER_DUP" in m for m in algo.logs))

    # R9-10 per-TICKET partial fill completes correctly (helper
    # derives remaining from the ticket, never the aggregate leg)
    algo, dl, sig, ctl = _harness(now=DT(2023, 4, 3, 15, 50),
                                  sync_fill=False)
    b = _reg(ctl, {"QQQ": 0.5}, sig=202303)
    ctl.advance()
    t1 = algo.transactions.tickets[list(ctl._owned)[0]]
    t1.quantity_filled = 200
    algo.portfolio.apply_fill("QQQ", 200, algo.px["QQQ"])
    _fill_owned(ctl, algo)
    ctl.advance()
    ck("R9-10 partial ticket completes per-ticket",
       t1.quantity_filled == 495 and t1.status == OrderStatus.Filled
       and b.phase == COMPLETE
       and algo.portfolio.held.get("QQQ", 0) == 495)

    # R9-11 cancellation preserves executed cumulative fills
    algo, dl, sig, ctl = _harness(now=DT(2023, 4, 3, 15, 50),
                                  sync_fill=False)
    b = _reg(ctl, {"QQQ": 0.5}, sig=202303)
    ctl.advance()
    t1 = algo.transactions.tickets[list(ctl._owned)[0]]
    t1.quantity_filled = 200
    algo.portfolio.apply_fill("QQQ", 200, algo.px["QQQ"])
    _cancel_owned(ctl, algo)
    ck("R9-11 cancel preserves cumulative fills",
       t1.status == OrderStatus.Canceled
       and t1.quantity_filled == 200
       and not algo.transactions.open)

    # R9-12 partial + canceled + replacement completes (reviewer
    # reproduction: t1 +200 Canceled, t2 +295, leg total 495)
    algo, dl, sig, ctl = _harness(now=DT(2023, 4, 3, 15, 50),
                                  sync_fill=False)
    b = _reg(ctl, {"QQQ": 0.5}, sig=202303)
    ctl.advance()
    oid1 = list(ctl._owned)[0]
    t1 = algo.transactions.tickets[oid1]
    t1.quantity_filled = 200
    algo.portfolio.apply_fill("QQQ", 200, algo.px["QQQ"])
    _cancel_owned(ctl, algo)
    ctl.advance()
    t2 = algo.transactions.tickets[
        [o for o in ctl._owned if o != oid1][0]]
    _fill_owned(ctl, algo)
    ctl.advance()
    ck("R9-12 partial+cancel+replacement completes",
       b.phase == COMPLETE
       and algo.portfolio.held.get("QQQ", 0) == 495)
    ck("R9-12b per-attempt fills never cross tickets",
       [a["filled"] for a in b.legs[0].attempts] == [200, 295]
       and t1.quantity_filled == 200 and t2.quantity_filled == 295)
    ck("R9-14 holdings equal reconciled native fills",
       algo.portfolio.held.get("QQQ", 0)
       == sum(t.quantity_filled
              for t in algo.transactions.tickets.values())
       == b.legs[0].filled_total)

    # R9-13 no simulated fill beyond the ticket's signed quantity
    algo, dl, sig, ctl = _harness(now=DT(2023, 4, 3, 15, 50),
                                  sync_fill=False)
    b = _reg(ctl, {"QQQ": 0.5}, sig=202303)
    ctl.advance()
    t1 = algo.transactions.tickets[list(ctl._owned)[0]]
    t1.quantity_filled = t1.quantity
    _fill_owned(ctl, algo)
    ck("R9-13 no fill beyond signed quantity",
       t1.quantity_filled == 495 and t1.status == OrderStatus.Filled
       and algo.portfolio.held.get("QQQ", 0) == 0)
    return rows
