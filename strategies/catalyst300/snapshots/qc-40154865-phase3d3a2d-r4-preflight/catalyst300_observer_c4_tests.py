"""C4 focused tests: fixed-width decision evidence (C3K_DecMeta +
C3K_DecW) per the Batch 7 directive; B8 extends to C9-A linkage.

Representation under test: per confirmed decision seq (sequential
count), DecMeta = 5 transport slots x = anchor + seq*5 + j (j = 0
actual UTC ts as Unix seconds, 1 class, 2 signal ym, 3
allocation-present, 4 controller batch index by identity, -1 = no
batch / not found / ctrl absent); DecW = 9 slots x = anchor +
seq*9 + i (y = raw target weight, 0.0 when not targeted). Anchor =
the CONFIGURED start_date (independent of chart points); absent
slot x = missing, never zero-interpreted; no partial records;
drops in fields 32/34; cap 400 records = 2000 meta points.

Standalone on purpose (observer_tests.py is at its file cap).
Reuses that harness (AlgorithmImports stub, FakeAlgo, check/FAILS,
_series) via import - check() assertions land in the SAME FAILS
list. The _FA subclass adds start_date so the observer's anchor
reads the configured date. S10 exercises the ACTUAL integration
hooks: a REAL RebalanceController (catalyst300_execution) built on
the exec-tests harness fakes, its REAL register_intent /
register_breaker returns fed to the observer's decision().

UNEXECUTED on QuantConnect cloud (research node billing-gated);
the reviewer runs these locally per the Batch 1 acceptance
convention. Scenario names map 1:1 to the Batch 7 directive's
nine required C4 scenarios plus the B8 C9-A linkage scenarios.

RELOCATED observer.py R3 -> R4 correction record (F1-F12),
verbatim except F10's seq*4 superseded by seq*5 (B8):
F1  decision(action, sig, effective) classifies the decision: hold ->
    EV_DHOLD, rebalance -> EV_DREB, boot -> EV_DBOOT, breaker ->
    EV_DBREAK. EV_REG stays SINGLE-SOURCE at register_intent
    (execution.py). EV_HOLD=32 is RETIRED (not emitted).
F2  Per-timestamp event value = bitwise OR (code presence); exact
    per-code multiplicity is kept in the _evn counters (summary
    series).
F3  Timestamps: self._a.UtcTime (actual UTC) everywhere; session-date
    keys = UTC date of the observation (in-session = ET session
    date). batch execution_session = controller date label.
F4  funding() captures the ORIGINAL paired operands per evaluation
    (native cash, pending buy commitments, required funds, available
    funds as passed in) and retains the minimum PAIRED headroom
    (avail - need computed from the captured pair) with its UTC
    timestamp and ticker-schema identity.
F5  funding() records outcome AND reason for EVERY evaluation (passing
    and failing); operands are captured as-is (including friction
    loading already applied by the controller); no recomputation.
F6  census(batches) keys batches by INSERTION INDEX (stable unique
    identity, no same-session overwrite), counts dispositions,
    packs recovery/round state, and consumes the existing
    controller batch collection only (no second state machine).
F7  Lifecycle coverage: register_intent EV_REG + both supersession
    paths EV_SUP (execution.py), _breaker_done invalidation EV_SUP
    (execution.py), invalidate_stale_intent EV_SUP (predicates),
    drive-terminal BLOCKED EV_BLK (execution.py tail), gate-blocked
    proposals EV_GBLK (execution.py), plan blocks EV_PLANBLK,
    completion EV_COMP, manual EV_MAN, decision classes above.
F8  Caps with deterministic first-come admission, exact per-series
    dropped counts, same-key collision counts, and emitted-vs-admitted
    reconciliation reported in the summary series. Chart-series quota:
    9 custom series <= Free-tier 10-series quota; native result charts
    do NOT consume the series quota.
F9  C3K_Summary series: field-tagged points at UtcTime_end + k seconds
    (k = 1..80; field map below). The CAT300_OBS_END log line remains
    BEST-EFFORT (the log cap may cut it).
F10 C3K_DecMeta + C3K_DecW: per confirmed decision, FIXED-WIDTH
    INDEXED records on shared transport coordinates (slots, NOT
    event times): meta offset = seq*5 + field j; weight offset =
    seq*9 + ticker index; seq = sequential decision count; anchor
    = the CONFIGURED backtest start date (known to the decoder
    from run config, independent of any chart point). Records are
    recovered by pure x arithmetic - order-independent, no
    duplicate-x reliance. Raw double weights (no quantization);
    absent tickers emit 0.0.
F11 Six cash boundaries (od/pre/post/ord/sess/end) with per-boundary
    coverage counts, negative-cash counts, the global minimum cash
    with its UTC timestamp and boundary attribution, and margin
    requirement tracked SEPARATELY (margin is NOT borrowing).
F12 Submission outcomes reconciled at census: attempts vs final native
    states (Filled/Canceled/Invalid/unresolved), plus owned-order
    event counters from on_order_event. Gate-blocked proposals never
    enter attempts (they are counted via EV_GBLK events and the
    funding block counters).
"""
import random
from datetime import date, datetime
import random

import catalyst300_observer_tests as h
import catalyst300_exec_tests as ex

ob = h.ob


def check(name, cond, detail=""):
    # B8: failures land in FAILS WITH the detail (B-MICRO cuts the
    # printed lines; run-error text preserves FAILS content).
    ok = bool(cond)
    if not ok:
        h.FAILS.append(("%s %s" % (name, detail)).rstrip())
    print("%s %s %s" % ("PASS" if ok else "FAIL", name, detail))
_series = h._series
_summary = h._summary

_TICKS = ob._TICK_SCHEMA
_EPOCH = ob._EPOCH
_HALF = {"IWB": 0.5, "QQQ": 0.5}


class _FA(h.FakeAlgo):
    def __init__(self, start=None, utc=None):
        super().__init__(utc)
        if start is not None:
            self.start_date = start


def _obs(start):
    a = _FA(start=start)
    o = ob.Cat300Observer(a)
    o.enable("QQQ")
    return a, o


def _dec_meta(algo, anchor):
    recs = {}
    for x, y in _series(algo, "C3K_DecMeta").points:
        off = int((x - anchor).total_seconds())
        recs.setdefault(off // 5, {})[off % 5] = y
    return recs


def _dec_w(algo, anchor):
    recs = {}
    for x, y in _series(algo, "C3K_DecW").points:
        off = int((x - anchor).total_seconds())
        recs.setdefault(off // 9, {})[off % 9] = y
    return recs


def _unix(dt):
    return (dt - _EPOCH).total_seconds()


def test_c4_same_ts_two_decisions():
    # S1: two decisions at the SAME actual UTC timestamp -> two
    # distinct records with unique transport coordinates; the old
    # bump-a-duplicate-x scheme would have collided.
    a, o = _obs(datetime(2023, 3, 6))
    a._utc = datetime(2023, 3, 6)
    o.decision("rebalance", 202405, _HALF)
    o.decision("hold", 202406, _HALF)
    a._utc = datetime(2026, 8, 31, 20, 0)
    o.emit()
    m = _dec_meta(a, a.start_date)
    check("C4 S1 two meta records", sorted(m) == [0, 1],
          "seqs=%s" % sorted(m))
    check("C4 S1 ts fields identical",
          m[0][0] == m[1][0] == _unix(datetime(2023, 3, 6)),
          "%s vs %s" % (m[0][0], m[1][0]))
    w = _dec_w(a, a.start_date)
    check("C4 S1 both weight records", sorted(w) == [0, 1] and
          all(len(w[s]) == 9 for s in w))
    mx = [x for x, _ in _series(a, "C3K_DecMeta").points]
    wx = [x for x, _ in _series(a, "C3K_DecW").points]
    check("C4 S1 unique coords", len(set(mx)) == len(mx) and
          len(set(wx)) == len(wx))


def test_c4_different_ts():
    # S2: two decisions at different actual timestamps -> field 0
    # carries the exact Unix seconds of each decision's UtcTime.
    a, o = _obs(datetime(2023, 3, 6))
    t1, t2 = datetime(2024, 6, 3, 14, 45), datetime(2024, 7, 1, 14, 45)
    a._utc = t1
    o.decision("rebalance", 202405, _HALF)
    a._utc = t2
    o.decision("hold", 202406, _HALF)
    a._utc = datetime(2026, 8, 31, 20, 0)
    o.emit()
    m = _dec_meta(a, a.start_date)
    check("C4 S2 ts1 exact", m[0][0] == _unix(t1), "%s" % m[0][0])
    check("C4 S2 ts2 exact", m[1][0] == _unix(t2), "%s" % m[1][0])


def test_c4_sequence_and_fields():
    # S3: independent seq + field decoding across all four classes;
    # reorder-recovery (decode is pure x arithmetic, order-free).
    a, o = _obs(datetime(2023, 3, 6))
    a._utc = datetime(2024, 6, 3, 14, 45)
    o.decision("hold", 202405, None)
    o.decision("rebalance", 202406, {"QQQ": 1.0})
    o.decision("boot", 202302, _HALF)
    o.decision("breaker", 202307, _HALF)
    a._utc = datetime(2026, 8, 31, 20, 0)
    o.emit()
    m = _dec_meta(a, a.start_date)
    check("C4 S3 four records ascending",
          sorted(m) == [0, 1, 2, 3] and
          all(sorted(m[s]) == [0, 1, 2, 3, 4] for s in m))
    exp = [(0, 0, 202405, 0, -1), (1, 1, 202406, 1, -1),
           (2, 2, 202302, 1, -1), (3, 3, 202307, 1, -1)]
    check("C4 S3 class/sig/alloc/batch per seq",
          all(m[s][1] == c and m[s][2] == g and m[s][3] == al
              and m[s][4] == bi
              for s, c, g, al, bi in exp),
          "got=%s" % [(m[s][1], m[s][2], m[s][3], m[s][4])
                      for s in sorted(m)])
    # anchor = configured start date (first slot x == anchor exactly)
    pts = [x for x, _ in _series(a, "C3K_DecMeta").points]
    check("C4 S3 anchor is start_date", min(pts) == a.start_date)
    # reorder-recovery: shuffled points decode to identical records
    sh = list(_series(a, "C3K_DecMeta").points)
    random.Random(7).shuffle(sh)
    r2 = {}
    for x, y in sh:
        off = int((x - a.start_date).total_seconds())
        r2.setdefault(off // 5, {})[off % 5] = y
    check("C4 S3 reorder-recovery identical", r2 == m)


def test_c4_empty_vs_absent():
    # S4: effective=None -> flag 0, NO weight points; effective={}
    # -> flag 1 with nine explicit zeros.
    a, o = _obs(datetime(2023, 3, 6))
    a._utc = datetime(2024, 6, 3, 14, 45)
    o.decision("hold", None, None)
    o.decision("hold", None, {})
    a._utc = datetime(2026, 8, 31, 20, 0)
    o.emit()
    m = _dec_meta(a, a.start_date)
    check("C4 S4 flags", m[0][3] == 0 and m[1][3] == 1)
    w = _dec_w(a, a.start_date)
    check("C4 S4 absent seq has no slots", 0 not in w)
    check("C4 S4 empty seq = nine zeros",
          sorted(w[1]) == list(range(9)) and
          all(w[1][i] == 0.0 for i in range(9)))
    check("C4 S4 sig None encodes 0",
          m[0][2] == 0 and m[1][2] == 0)


def test_c4_weight_association():
    # S5: exact weight<->decision association via ticker slot index.
    a, o = _obs(datetime(2023, 3, 6))
    a._utc = datetime(2024, 6, 3, 14, 45)
    eff = {"TQQQ": 0.333333, "XLE": 0.666667}
    o.decision("rebalance", 202405, eff)
    a._utc = datetime(2026, 8, 31, 20, 0)
    o.emit()
    w = _dec_w(a, a.start_date)[0]
    ix = {t: i for i, t in enumerate(_TICKS)}
    check("C4 S5 XLE slot", w[ix["XLE"]] == 0.666667,
          "%s" % w[ix["XLE"]])
    check("C4 S5 TQQQ slot", w[ix["TQQQ"]] == 0.333333,
          "%s" % w[ix["TQQQ"]])
    others = [w[i] for i in range(9) if i not in (ix["XLE"],
                                                  ix["TQQQ"])]
    check("C4 S5 untargeted zeros", all(v == 0.0 for v in others))


def test_c4_missing_not_zero():
    # S6: a no-alloc decision leaves its DecW slots ABSENT (missing
    # x), never present-with-zeros; meta fields stay complete.
    a, o = _obs(datetime(2023, 3, 6))
    a._utc = datetime(2024, 6, 3, 14, 45)
    o.decision("hold", 202405, None)
    o.decision("rebalance", 202406, _HALF)
    a._utc = datetime(2026, 8, 31, 20, 0)
    o.emit()
    w = _dec_w(a, a.start_date)
    check("C4 S6 seq0 weight slots missing", 0 not in w)
    check("C4 S6 seq1 complete", sorted(w[1]) == list(range(9)))
    m = _dec_meta(a, a.start_date)
    check("C4 S6 meta fields complete both seqs",
          sorted(m[0]) == [0, 1, 2, 3, 4] and
          sorted(m[1]) == [0, 1, 2, 3, 4])


def test_c4_capacity_and_drops():
    # S7: 401st decision dropped at the 400-record cap, whole-record
    # semantics (no partial records), drop accounting in fields.
    a, o = _obs(datetime(2023, 3, 6))
    a._utc = datetime(2024, 6, 3, 14, 45)
    for k in range(401):
        o.decision("rebalance", 200000 + k, _HALF)
    a._utc = datetime(2026, 8, 31, 20, 0)
    end = a.UtcTime
    o.emit()
    check("C4 S7 counters", o._decs == 400 and o._dm_drop == 1 and
          len(o._dmeta) == 400 and len(o._dw) == 3600 and
          o._dw_drop == 0,
          "decs=%d dmdrop=%d meta=%d dw=%d dwdrop=%d" %
          (o._decs, o._dm_drop, len(o._dmeta), len(o._dw),
           o._dw_drop))
    s = _summary(o, end)
    check("C4 S7 summary fields",
          s[22] == 400 and s[32] == 1 and s[33] == 3600 and
          s[34] == 0,
          "22=%s 32=%s 33=%s 34=%s" % (s[22], s[32], s[33], s[34]))
    w = _dec_w(a, a.start_date)
    check("C4 S7 no partial weight records",
          len(w) == 400 and all(sorted(w[k]) == list(range(9))
                                for k in w))
    m = _dec_meta(a, a.start_date)
    check("C4 S7 no partial meta records",
          len(m) == 400 and all(sorted(m[k]) == [0, 1, 2, 3, 4]
                                for k in m))


def test_c4_unique_transport_coords():
    # S8: same-timestamp decisions still produce globally unique
    # transport coordinates in BOTH series.
    a, o = _obs(datetime(2023, 3, 6))
    for k in range(5):
        o.decision("hold", 202405, _HALF)
    a._utc = datetime(2026, 8, 31, 20, 0)
    o.emit()
    mx = [x for x, _ in _series(a, "C3K_DecMeta").points]
    wx = [x for x, _ in _series(a, "C3K_DecW").points]
    check("C4 S8 meta coords unique", len(set(mx)) == len(mx) == 25)
    check("C4 S8 weight coords unique",
          len(set(wx)) == len(wx) == 45)


def test_c4_disabled_observer():
    # S9: disabled observer -> decisions are no-ops, no records,
    # no charts.
    a = _FA(start=datetime(2023, 3, 6))
    a.params = {}  # S9 needs disabled; _FA inherits harness obs="1"
    o = ob.Cat300Observer(a)
    a._utc = datetime(2024, 6, 3, 14, 45)
    o.decision("rebalance", 202405, _HALF)
    check("C4 S9 no records", o._decs == 0 and not o._dmeta and
          not o._dw)
    a._utc = datetime(2026, 8, 31, 20, 0)
    o.emit()
    check("C4 S9 no charts built", len(a.charts) == 0,
          "charts=%d" % len(a.charts))


def test_c9a_linkage_real_controller():
    # S10 (B8/C9-A): ACTUAL integration hooks - a REAL
    # RebalanceController built on the exec-tests fakes, its REAL
    # register_intent / register_breaker returns fed through
    # decision(batch=...), field 4 decoded against the SAME
    # controller._batches collection the batch census uses.
    # B8: single enabled observer on this algo (enable() builds the
    # charts eagerly; a second enabled observer would shadow the
    # series lookup with an empty duplicate).
    a = _FA(start=datetime(2023, 3, 6))
    ea = ex.FakeAlgo(datetime(2023, 5, 1, 15, 50),
                     {"QQQ": 100.0, "XLE": 50.0})
    dl = ex._mk_data()
    ex._seed_px(dl, ea.time)
    ctl = ex.RebalanceController(ea, dl, ex.FakeSignals(),
                                 dl._securities["QQQ"])
    o = ob.Cat300Observer(a, ctrl=ctl)
    o.enable("QQQ")
    a._utc = datetime(2024, 6, 3, 14, 45)
    # boot: no batch -> -1 (no fabrication)
    o.decision("boot", 202302, _HALF)
    # new monthly batch -> index 0
    b = ctl.register_intent(202405, None, {"QQQ": 0.5},
                            execution_month=202406)
    o.decision("rebalance", 202405, {"QQQ": 0.5}, batch=b)
    # same-sig re-registration returns the EXISTING batch -> 0 again
    b2 = ctl.register_intent(202405, None, {"QQQ": 0.5},
                             execution_month=202406)
    o.decision("rebalance", 202405, {"QQQ": 0.5}, batch=b2)
    # stale signal rejected -> None -> NO fabricated linkage -> -1
    b3 = ctl.register_intent(202305, None, {"QQQ": 0.5})
    o.decision("rebalance", 202305, {"QQQ": 0.5}, batch=b3)
    # multiple batches on the same session: second intent -> 1
    b4 = ctl.register_intent(202406, None, {"QQQ": 0.6},
                             execution_month=202407)
    o.decision("rebalance", 202406, {"QQQ": 0.6}, batch=b4)
    # breaker batch -> 2; duplicate event key -> None -> -1
    brk = ctl.register_breaker({"QQQ": 1.0}, event_key="cb1")
    o.decision("breaker", None, {"QQQ": 1.0}, batch=brk)
    brk2 = ctl.register_breaker({"QQQ": 1.0}, event_key="cb1")
    o.decision("breaker", None, {"QQQ": 1.0}, batch=brk2)
    # hold: no batch -> -1
    o.decision("hold", 202407, None)
    a._utc = datetime(2026, 8, 31, 20, 0)
    o.emit()
    check("C4 S10 batch census", len(ctl._batches) == 3 and
          ctl._batches[0] is b and ctl._batches[1] is b4 and
          ctl._batches[2] is brk,
          "n=%d" % len(ctl._batches))
    check("C4 S10 none registrations", b3 is None and brk2 is None)
    m = _dec_meta(a, a.start_date)
    exp = [-1, 0, 0, -1, 1, 2, -1, -1]
    check("C4 S10 batch-index field", sorted(m) == list(range(8)) and
          all(m[s][4] == e for s, e in enumerate(exp)),
          "got=%s" % [m[s].get(4) for s in sorted(m)])
    check("C4 S10 five-field decode", all(sorted(m[s]) ==
          [0, 1, 2, 3, 4] for s in m))


class _HookSignals:
    """Scriptable signal engine for the REAL decision hooks."""

    def __init__(self):
        self.sig = 202304
        self.action = "rebalance"
        self.eff = {"QQQ": 0.5}
        self.cb = None
        self._cb_event = "cb1"
        self._done = set()

    def replay_ok(self):
        return True

    def drain_breaker_queue(self):
        ev, self.cb = self.cb, None
        return ev

    def latest_signal_ym(self, cur):
        return self.sig

    def needs_processing(self, sig):
        return sig not in self._done

    def resolve_decision(self, sig):
        return ({"cell": "up-above-rising", "sl_state": "idle",
                 "effective": dict(self.eff)}, False)

    def evaluate_action(self, effective):
        return (True, 0.0, self.action)

    def confirm(self, sig, info):
        self._done.add(sig)

    def effective_now(self):
        return dict(self.eff)

    def mark_executed(self, desired, book):
        pass


class _HookData:
    """data_ready-only data layer for the decision hooks."""

    def data_ready(self, sig, required_prices=None):
        return ([], [])


class _HookShell:
    """LiveProbe stand-in: the REAL main._boot/_decision_tick run
    unbound against this shell; only signals/data/px-sync are
    isolated (established _Shell + unbound-invocation pattern)."""

    TICKERS = ["QQQ", "XLE"]

    def __init__(self, ctl):
        self._exec = ctl
        self._booted = False
        self._last_dec_log_sig = None
        # px seeded at 12:00 (ea.time); shell time 15:00 makes every
        # controller drive block px-stale -> deterministic, no orders
        self.time = datetime(2023, 5, 1, 15, 0)

    def _sync_px(self):
        pass

    def log(self, msg):
        pass


def test_c9a_production_hooks():
    # S11 (B8R): the ACTUAL main.py decision hooks - LiveProbe
    # ._decision_tick (which calls ._boot) - drive a REAL controller
    # and an observer wired EXACTLY like production
    # (Cat300Observer(algo, ctrl)); only signals/data/px-sync faked.
    # Verifies the reviewer finding: pre-fix three batches registered
    # but every meta record carried -1 because the call sites
    # discarded the registration returns.
    import sys as _sys
    mp = _sys.modules.get("main") or _sys.modules.get("__main__")
    check("C4 S11 main module",
          mp is not None
          and hasattr(mp, "Catalyst300Composition"))
    if mp is None:
        return
    a = _FA(start=datetime(2023, 3, 6))
    ea = ex.FakeAlgo(datetime(2023, 5, 1, 12, 0),
                     {"QQQ": 100.0, "XLE": 50.0})
    dl = ex._mk_data()
    ex._seed_px(dl, ea.time)
    sg = _HookSignals()
    ctl = ex.RebalanceController(ea, dl, sg, dl._securities["QQQ"])
    o = ob.Cat300Observer(a, ctrl=ctl)
    o.enable("QQQ")
    a._utc = datetime(2023, 5, 1, 15, 0)
    sh = _HookShell(ctl)
    sh._signals = sg
    sh._data = _HookData()
    # production wiring: the hooks consult getattr(self, "_obs", None)
    sh._obs = o
    # the REAL _boot runs unbound too, like _decision_tick
    sh._boot = lambda: mp.Catalyst300Composition._boot(sh)
    # tick 1: boot batch (0) + first monthly batch (1), one pass
    mp.Catalyst300Composition._decision_tick(sh)
    # the production signal engine marks the cycle processed once the
    # intent is registered; the hook test scripts that transition
    sg._done.add(202304)
    # tick 2: same-signal recovery - identity retained, no new
    # batches, no duplicate decision record
    mp.Catalyst300Composition._decision_tick(sh)
    check("C4 S11 same-sig identity", len(ctl._batches) == 2)
    # tick 3: HOLD - confirmed, never registered, linkage -1
    sg._done.clear()
    sg.sig = 202305
    sg.action = "hold"
    mp.Catalyst300Composition._decision_tick(sh)
    check("C4 S11 hold no batch", len(ctl._batches) == 2)
    # tick 4: breaker - registration return forwarded to the record
    sg.cb = ({"QQQ": 1.0}, "trip")
    mp.Catalyst300Composition._decision_tick(sh)
    check("C4 S11 breaker batch", len(ctl._batches) == 3)
    # tick 5: stale signal - register_intent returns None -> -1
    sg._done.clear()
    sg.sig = 202301
    sg.action = "rebalance"
    mp.Catalyst300Composition._decision_tick(sh)
    check("C4 S11 ctrl wired", o._ctrl is ctl)
    check("C4 S11 batch census", len(ctl._batches) == 3,
          "n=%d" % len(ctl._batches))
    a._utc = datetime(2026, 8, 31, 20, 0)
    o.emit()
    m = _dec_meta(a, a.start_date)
    exp = [0, 1, -1, 2, -1]
    check("C4 S11 hook batch indices", sorted(m) == list(range(5)) and
          all(m[s][4] == e for s, e in enumerate(exp)),
          "got=%s" % [m[s].get(4) for s in sorted(m)])
    # runner: premature SystemExit and nonzero returns must fail
    import inspect
    src = inspect.getsource(mp.Catalyst300Composition.initialize)
    check("C4 S11 runner rejects sysexit",
          "unexpected exit" in src
          and "not in (None, 0, 1)" not in src)
    check("C4 S11 runner rejects nonzero",
          "ret not in (None, 0)" in src
          and src.count("OBS_SUITE %s failed") == 1)


class _C9Leg:
    def __init__(self):
        self.attempts = []


class _C9Bat:
    def __init__(self, phase, rounds=0, rec=0, sup=False,
                 pri="normal", es=None):
        self.phase = phase
        self.rounds_used = rounds
        self.recovery_sessions = rec
        self.superseded = sup
        self.priority = pri
        self.execution_session = es
        self.legs = [_C9Leg()]


def _bat_dec(a, o):
    # Decode C3K_Batches six-field transport: offset // 6 = batch
    # index i, offset % 6 = field j (order-independent).
    recs = {}
    for x, y in _series(a, "C3K_Batches").points:
        off = int((x - o._anchor).total_seconds())
        recs.setdefault(off // 6, {})[off % 6] = y
    return recs


def test_c9b_batch_census_fixed_width():
    # B9 S12: batch census fixed-width replacement (C9-B1). The
    # decimal pack lost recovery_sessions > 9 (recovery=10/sup=False
    # exported identically to recovery=0/sup=True); six independent
    # fields per batch now round-trip losslessly.
    # S1 collision (reviewer's confirmed defect pair) + S2 all phase
    # codes + S3 large recovery + S4 historical/missing dates + S5
    # same-session multiples + S6 stable identity, one census.
    a, o = _obs(datetime(2023, 3, 6))
    d0 = datetime(2026, 8, 31, 20, 0)
    a._utc = d0
    bats = [
        _C9Bat("MANUAL", rec=10, es=date(2024, 5, 1)),
        _C9Bat("MANUAL", rec=0, sup=True, es=date(2024, 5, 1)),
        _C9Bat("PENDING", es=date(2024, 5, 2)),
        _C9Bat("SELLING", rounds=2, es=date(2024, 5, 2)),
        _C9Bat("BUYING", rounds=3, rec=1, es=date(2024, 5, 3)),
        _C9Bat("COMPLETE", rounds=1, es=date(2024, 5, 3)),
        _C9Bat("BLOCKED", es=date(2024, 5, 5)),
        _C9Bat("MANUAL", rec=2, es=date(2024, 5, 5)),
        _C9Bat("mystery", es=date(2024, 5, 6)),
        _C9Bat("COMPLETE", rec=12345, es=date(2018, 6, 11)),
        _C9Bat("COMPLETE"),
        _C9Bat("SELLING", es=date(2024, 5, 6)),
        _C9Bat("BUYING", es=date(2024, 5, 6)),
    ]
    o.census(bats)
    o.emit()
    r = _bat_dec(a, o)
    check("S12 index count", sorted(r) == list(range(13)),
          "idx=%s" % sorted(r))
    # S1: the confirmed collision pair is now distinct in fields 2/3.
    check("S1 collision fields 2/3",
          r[0][2] == 10 and r[0][3] == 0 and
          r[1][2] == 0 and r[1][3] == 1,
          "b0=%s b1=%s" % (r[0], r[1]))
    check("S1 collision records distinct",
          tuple(r[0][k] for k in range(6)) !=
          tuple(r[1][k] for k in range(6)))
    # S2: every phase code 1..6 plus unknown -> 7.
    exp = [1, 2, 3, 4, 5, 6, 7, 4]
    check("S2 phase codes", [r[i][0] for i in range(2, 10)] == exp,
          "got=%s exp=%s" % ([r[i][0] for i in range(2, 10)], exp))
    # S3: large recovery count round-trips unbounded.
    check("S3 large recovery", r[9][2] == 12345, "got=%s" % r[9][2])
    # S4: historical dates decode + missing sentinel -1.
    check("S4 historical date", r[9][5] == (d0.date() -
          date(2018, 6, 11)).days, "sd=%s" % r[9][5])
    check("S4 missing sentinel", r[10][5] == -1, "sd=%s" % r[10][5])
    check("S4 missing differs from real offsets",
          r[10][5] != r[0][5] and r[10][5] != r[9][5])
    # S5: same-session batches share sd, keep distinct indices.
    check("S5 same session same sd",
          r[2][5] == r[3][5] and r[11][5] == r[12][5] and
          r[11][5] != r[2][5],
          "sd=%s/%s/%s" % (r[2][5], r[11][5], r[12][5]))
    # S6: stable identity = insertion order.
    check("S6 identity by insertion",
          r[0][5] == (d0.date() - date(2024, 5, 1)).days and
          r[3][1] == 2 and r[4][1] == 3)
    # S7: reordered chart points decode identically.
    pts = list(_series(a, "C3K_Batches").points)
    random.Random(7).shuffle(pts)
    reord = {}
    for x, y in pts:
        off = int((x - o._anchor).total_seconds())
        reord.setdefault(off // 6, {})[off % 6] = y
    check("S7 reorder recovers", reord == r)
    # S8: absent slot never zero-interpreted (drop one field point).
    drop = ((x, y) for x, y in pts
            if int((x - o._anchor).total_seconds()) % 6 == 2
            and int((x - o._anchor).total_seconds()) // 6 == 4)
    miss = {}
    skip = next(drop, None)
    for x, y in pts:
        off = int((x - o._anchor).total_seconds())
        if (x, y) == skip:
            continue
        miss.setdefault(off // 6, {})[off % 6] = y
    check("S8 missing slot detected",
          4 in miss and 2 not in miss[4] and len(miss[4]) == 5,
          "rec4=%s" % miss.get(4))
    check("S8 other fields intact", miss[4][5] == r[4][5])
    # S9: >_BATCH_CAP batches -> 600 points, whole-record drops in
    # Summary field 35.
    a2, o2 = _obs(datetime(2023, 3, 6))
    a2._utc = d0
    many = [_C9Bat("COMPLETE", rounds=k % 5, es=date(2024, 5, 1))
            for k in range(ob._BATCH_CAP + 5)]
    o2.census(many)
    a2._utc = datetime(2026, 8, 31, 20, 0)
    o2.emit()
    pts2 = _series(a2, "C3K_Batches").points
    check("S9 point cap 600", len(pts2) == 600,
          "n=%d" % len(pts2))
    r2_ = _bat_dec(a2, o2)
    check("S9 whole records kept",
          sorted(r2_) == list(range(ob._BATCH_CAP)) and
          all(len(r2_[i]) == 6 for i in r2_))
    s2 = _summary(o2, a2.UtcTime)
    check("S9 drop accounting field 35",
          s2[35] == 5, "35=%s" % s2[35])
    check("S9 cap batch fields", r2_[99][1] == 99 % 5 and
          r2_[0][1] == 0)


def main():
    test_c4_same_ts_two_decisions()
    test_c4_different_ts()
    test_c4_sequence_and_fields()
    test_c4_empty_vs_absent()
    test_c4_weight_association()
    test_c4_missing_not_zero()
    test_c4_capacity_and_drops()
    test_c4_unique_transport_coords()
    test_c4_disabled_observer()
    test_c9a_linkage_real_controller()
    test_c9a_production_hooks()
    test_c9b_batch_census_fixed_width()
    print("CHECKS_FAILED=%d" % len(h.FAILS))
    for f in h.FAILS:
        print("FAILED: " + f)
    if h.FAILS:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
