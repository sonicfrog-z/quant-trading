"""Batch 1 (C1-C3) focused tests for catalyst300_observer.py.

Standalone runnable: python catalyst300_observer_tests.py
(Reviewer executes locally; no cloud execution attempted.)

Harness = the proven R3-preflight pattern: stub the AlgorithmImports
module BEFORE importing, then import the REAL Cat300Observer and drive
it through its public API (cash_obs / event / census / emit). Every
assertion reads the EXPORTED evidence (the chart series points the
observer emits), never a reimplemented encoding.

Previously passing focused checks: none exist yet (the R4 T1-T16 suite
was designed but never executed - research node blocked), so there is
nothing to preserve beyond these tests.

Covered:
  C1  coverage collision (od=2000,pre=1 vs od=1000,pre=2), large-counter
      round-trip, explicit zeros for never-observed boundaries.
  C2  distinct historical batch session dates (2023-03-07 vs 2025-05-01),
      correct decode (days before final session), missing
      execution_session decodes as MISSING (negative y), never as a
      valid date; lower decades (base) unaffected.
  C3  identical bitwise-OR masks with distinguishable exported
      multiplicity (REGISTER x2/COMPLETE x1 vs x1/x2); repeated
      identical events not misclassified; multiplicity ledger sums to
      the admissions counter.
  C7  chronological merged export of minute events and daily drive
      aggregates (the 20:01 REGISTER / 20:00 DRIVE_OK repro), equal-
      timestamp determinism (minute before drive, no record dropped),
      empty collections; per-code multiplicities from SEPARATE event
      calls (OK=3 REG=2 COMP=1).
  C6  nonfinite cash/margin/funding excluded from extrema and numeric
      series; valid subsequent observations still processed; coverage
      counts preserved; exported nonfinite counts (fields 62-64);
      all-invalid history distinguishable from a genuine zero;
      finite-input extrema preserved; no nonfinite output points
      (all 9 series incl. Summary). Correction round: -inf cash
      classified as nonfinite ONLY (never negative / never EV_NEG);
      nonfinite derived headroom from finite operands counted in
      field 64 with EV_FNONFIN evidence; emit's own end observation
  C8  retention-counter export: overflow drops (reduced caps) for
      cash/margin/funding with explicit zeros elsewhere, repeated-key
      same-day aggregation counted as collisions NOT drops, MIN/MAX
      fold values verified in the day series.
  C5-A original operand order: cash captured at site, forwarded unchanged.
      included in field 62 expectations; validity via field 10
      (boundary kind) != 0 with the ts, never `ts >= 0` (a valid ts
      of -1 s overlaps the missing sentinel); headroom validity via
      the funding-series points.
"""

import sys
import types
from datetime import datetime, timedelta, date
from math import inf, isfinite, isnan

# ---- stub AlgorithmImports BEFORE importing the observer ------------
_st = types.ModuleType("AlgorithmImports")


class _SeriesType:
    LINE = 1
    SCATTER = 2


class _Series:
    def __init__(self, name, st):
        self.name = name
        self.type = st
        self.points = []

    def add_point(self, x, y):
        self.points.append((x, y))


class _Chart:
    def __init__(self, name):
        self.name = name
        self.series = []

    def add_series(self, s):
        self.series.append(s)


class _OrderStatus:
    Filled = "Filled"
    Canceled = "Canceled"
    Invalid = "Invalid"


_st.Chart = _Chart
_st.Series = _Series
_st.SeriesType = _SeriesType
_st.OrderStatus = _OrderStatus
sys.modules["AlgorithmImports"] = _st

import catalyst300_observer as ob  # the REAL implementation
import catalyst300_execution as ex  # REAL controller (C5-A seam)


# ---------------------------- fake algo ------------------------------
class _Portfolio:
    def __init__(self, cash=100000.0, margin=0.0):
        self.cash = cash
        self.total_margin_used = margin


class _Rules:
    def every_day(self, sym):
        return ("every_day", sym)

    def before_market_close(self, sym, m):
        return ("bmc", sym, m)


class _Schedule:
    def __init__(self):
        self.events = []

    def on(self, dr, tr, cb):
        self.events.append((dr, tr, cb))


class FakeAlgo:
    def __init__(self, utc=None):
        self._utc = utc or datetime(2026, 8, 31, 20, 0)
        self.portfolio = _Portfolio()
        self.date_rules = _Rules()
        self.time_rules = _Rules()
        self.schedule = _Schedule()
        self.charts = []
        self.logs = []
        self.params = {"obs": "1"}

    @property
    def UtcTime(self):
        return self._utc

    def get_parameter(self, k, d=""):
        return self.params.get(k, d)

    def add_chart(self, ch):
        self.charts.append(ch)

    def log(self, s):
        self.logs.append(s)


# ------------------------ exported-evidence helpers ------------------
def _series(algo, name):
    for ch in algo.charts:
        for s in ch.series:
            if s.name == name:
                return s
    raise AssertionError("series not found: " + name)


def _summary(obs, end):
    """Field map (k -> value) from the EXPORTED C3K_Summary points."""
    d = {}
    for x, y in _series(obs._a, "C3K_Summary").points:
        d[int((x - end).total_seconds())] = y
    return d


FAILS = []


def check(name, cond, detail=""):
    ok = bool(cond)
    if not ok:
        FAILS.append(name)
    print("%s %s %s" % ("PASS" if ok else "FAIL", name, detail))


# ------------------------------- C1 ----------------------------------
def test_c1_collision_and_roundtrip():
    # A: od=2000, pre=1  (old packing would emit 3000)
    a = FakeAlgo()
    oa = ob.Cat300Observer(a)
    oa.enable("QQQ")
    for _ in range(2000):
        oa.cash_obs("od")
    oa.cash_obs("pre")
    # B: od=1000, pre=2  (old packing would ALSO emit 3000)
    b = FakeAlgo()
    obn = ob.Cat300Observer(b)
    obn.enable("QQQ")
    for _ in range(1000):
        obn.cash_obs("od")
    obn.cash_obs("pre")
    obn.cash_obs("pre")
    ea, eb = a.UtcTime, b.UtcTime
    oa.emit()
    obn.emit()
    fa, fb = _summary(oa, ea), _summary(obn, eb)
    check("C1 summary has 83 fields",
          len(fa) == 83 and len(fb) == 83,
          "a=%d b=%d" % (len(fa), len(fb)))
    check("C1 A od=2000 pre=1 (large counter round-trips)",
          fa[1] == 2000 and fa[2] == 1,
          "od=%s pre=%s" % (fa[1], fa[2]))
    check("C1 B od=1000 pre=2", fb[1] == 1000 and fb[2] == 2,
          "od=%s pre=%s" % (fb[1], fb[2]))
    check("C1 collision resolved (evidence pairs differ)",
          (fa[1], fa[2]) != (fb[1], fb[2]))
    # never-observed boundaries are explicit zeros; 'end' observed at
    # emit itself
    check("C1 zeros explicit",
          fa[3] == 0 and fa[4] == 0 and fa[5] == 0 and fa[6] == 1,
          "post,ord,sess,end=%s,%s,%s,%s" % (fa[3], fa[4], fa[5], fa[6]))


def test_c1_fresh_zero_state():
    a = FakeAlgo()
    o = ob.Cat300Observer(a)
    o.enable("QQQ")
    e = a.UtcTime
    o.emit()
    f = _summary(o, e)
    check("C1 fresh od/pre/post/ord/sess all explicit zeros",
          all(f[k] == 0 for k in (1, 2, 3, 4, 5)),
          "1..5=%s" % [f[k] for k in (1, 2, 3, 4, 5)])
    check("C1 fresh end boundary observed once", f[6] == 1)


# ------------------------------- C2 ----------------------------------
def test_c2_dates():
    a = FakeAlgo(utc=datetime(2026, 8, 31, 20, 0))
    o = ob.Cat300Observer(a)
    o.enable("QQQ")
    d0 = a.UtcTime.date()

    class Leg:
        def __init__(self):
            self.attempts = []

    class B:
        def __init__(self, phase, sup, pri, es, rounds, rec):
            self.phase = phase
            self.superseded = sup
            self.priority = pri
            self.execution_session = es
            self.rounds_used = rounds
            self.recovery_sessions = rec
            self.legs = [Leg()]

    batches = [
        B("COMPLETE", False, "rebalance", date(2023, 3, 7), 0, 0),
        B("PENDING", False, "rebalance", date(2025, 5, 1), 1, 0),
        B("COMPLETE", False, "rebalance", None, 0, 0),
    ]
    e = a.UtcTime
    o.census(batches)
    o.emit()
    by_i = {}
    an = o._anchor
    for x, y in _series(a, "C3K_Batches").points:
        off = int((x - an).total_seconds())
        by_i.setdefault(off // 6, {})[off % 6] = y
    check("C2 three batch records exported",
          sorted(by_i) == [0, 1, 2], "idx=%s" % sorted(by_i))
    r1, r2, r3 = by_i[0], by_i[1], by_i[2]
    check("C2 six fields per record",
          all(len(r) == 6 for r in (r1, r2, r3)))
    sd1, sd2, sd3 = r1[5], r2[5], r3[5]
    exp1 = (d0 - date(2023, 3, 7)).days
    exp2 = (d0 - date(2025, 5, 1)).days
    check("C2 2023-03-07 distinct + decodes",
          sd1 == exp1 and exp1 > 0, "sd=%s exp=%s" % (sd1, exp1))
    check("C2 2025-05-01 distinct + decodes",
          sd2 == exp2 and exp2 != exp1, "sd=%s exp=%s" % (sd2, exp2))
    check("C2 dates round-trip",
          d0 - timedelta(days=sd1) == date(2023, 3, 7)
          and d0 - timedelta(days=sd2) == date(2025, 5, 1))
    check("C2 missing es sentinel -1 (MISSING)",
          sd3 == -1, "sd=%s" % sd3)
    check("C2 missing not a real offset",
          sd3 != sd1 and sd3 != sd2)
    check("C2 phase field COMPLETE=4", r1[0] == 4, "ph=%s" % r1[0])
    check("C2 PENDING rounds=1", r2[0] == 1 and r2[1] == 1,
          "ph=%s rd=%s" % (r2[0], r2[1]))


# ------------------------------- C3 ----------------------------------
def test_c3_multiplicity():
    # A: REGISTER x2, COMPLETE x1 - all at the SAME UtcTime
    a = FakeAlgo()
    oa = ob.Cat300Observer(a)
    oa.enable("QQQ")
    oa.event(ob.EV_REG)
    oa.event(ob.EV_REG)
    oa.event(ob.EV_COMP)
    # B: REGISTER x1, COMPLETE x2 - same UtcTime, identical OR mask
    b = FakeAlgo()
    obn = ob.Cat300Observer(b)
    obn.enable("QQQ")
    obn.event(ob.EV_REG)
    obn.event(ob.EV_COMP)
    obn.event(ob.EV_COMP)
    ea, eb = a.UtcTime, b.UtcTime
    oa.emit()
    obn.emit()
    ya = [y for x, y in _series(a, "C3K_Events").points if x == ea]
    yb = [y for x, y in _series(b, "C3K_Events").points if x == eb]
    want = ob.EV_REG | ob.EV_COMP
    check("C3 identical OR masks exported",
          ya == [want] and yb == [want], "A=%s B=%s" % (ya, yb))
    fa, fb = _summary(oa, ea), _summary(obn, eb)
    kreg = 42 + ob._EV_CODES.index(ob.EV_REG)
    kcomp = 42 + ob._EV_CODES.index(ob.EV_COMP)
    check("C3 A REG=2 COMP=1",
          fa[kreg] == 2 and fa[kcomp] == 1,
          "reg=%s comp=%s" % (fa[kreg], fa[kcomp]))
    check("C3 B REG=1 COMP=2",
          fb[kreg] == 1 and fb[kcomp] == 2,
          "reg=%s comp=%s" % (fb[kreg], fb[kcomp]))
    check("C3 multiplicities distinguishable (identical masks)",
          (fa[kreg], fa[kcomp]) != (fb[kreg], fb[kcomp]))
    others = [fa[42 + j] for j, c in enumerate(ob._EV_CODES)
              if c not in (ob.EV_REG, ob.EV_COMP)]
    check("C3 repeated events not misclassified (no other code)",
          sum(others) == 0, "others_sum=%s" % sum(others))
    tot = sum(fa[42 + j] for j in range(len(ob._EV_CODES)))
    check("C3 multiplicity ledger sums to admissions (field 29)",
          tot == fa[29], "sum=%s adds=%s" % (tot, fa[29]))


# ------------------------------- C7 ----------------------------------
def test_c7_chronology():
    # Repro of the reviewer's finding: minute REGISTER at 20:01,
    # drive aggregate at 20:00 -> export must be chronological.
    a = FakeAlgo(utc=datetime(2026, 8, 31, 19, 59, 0))
    o = ob.Cat300Observer(a)
    o.enable("QQQ")
    o.event(ob.EV_OK)                    # drive day 1 (19:59)
    a._utc = datetime(2026, 8, 31, 20, 1, 0)
    o.event(ob.EV_REG)                   # minute AFTER the drive ts
    a._utc = datetime(2026, 8, 31, 20, 0, 0)
    o.event(ob.EV_OK)                    # drive ts moves to 20:00
    a._utc = datetime(2026, 9, 1, 19, 59, 0)
    o.event(ob.EV_OK)                    # drive day 2 (19:59)
    a._utc = datetime(2026, 9, 1, 20, 0, 0)
    o.event(ob.EV_REG)                   # minute day 2 (20:00)
    o.event(ob.EV_COMP)                  # minute day 2 (20:00)
    o.emit()
    pts = _series(a, "C3K_Events").points
    check("C7 four event points exported (day-1 drives OR-merge)",
          len(pts) == 4, "n=%s" % len(pts))
    xs = [x for x, y in pts]
    check("C7 chronological export",
          all(xs[i] <= xs[i + 1] for i in range(len(xs) - 1)),
          "xs=%s" % xs)
    check("C7 drive 20:00 precedes minute 20:01 (repro order)",
          pts[0] == (datetime(2026, 8, 31, 20, 0, 0), ob.EV_OK)
          and pts[1] == (datetime(2026, 8, 31, 20, 1, 0), ob.EV_REG),
          "p0=%s p1=%s" % (pts[0], pts[1]))
    check("C7 interleaved across days (daily + minute kinds)",
          pts[2] == (datetime(2026, 9, 1, 19, 59, 0), ob.EV_OK)
          and pts[3] == (datetime(2026, 9, 1, 20, 0, 0),
                         ob.EV_REG | ob.EV_COMP),
          "p2=%s p3=%s" % (pts[2], pts[3]))
    f = _summary(o, a.UtcTime)
    kok = 42 + ob._EV_CODES.index(ob.EV_OK)
    kreg = 42 + ob._EV_CODES.index(ob.EV_REG)
    kcomp = 42 + ob._EV_CODES.index(ob.EV_COMP)
    check("C7 multiplicity preserved (OK=3 REG=2 COMP=1)",
          f[kok] == 3 and f[kreg] == 2 and f[kcomp] == 1,
          "ok=%s reg=%s comp=%s" % (f[kok], f[kreg], f[kcomp]))
    tot = sum(f[42 + j] for j in range(len(ob._EV_CODES)))
    check("C7 multiplicity ledger sums to admissions (field 29)",
          tot == f[29], "sum=%s adds=%s" % (tot, f[29]))


def test_c7_equal_timestamps():
    # Minute event and drive aggregate at the SAME UtcTime: both
    # records kept, deterministic order (minute first), values not
    # merged across kinds.
    a = FakeAlgo(utc=datetime(2026, 8, 31, 20, 0, 0))
    o = ob.Cat300Observer(a)
    o.enable("QQQ")
    o.event(ob.EV_REG)                   # minute code
    o.event(ob.EV_OK)                    # drive code, same UtcTime
    o.emit()
    pts = _series(a, "C3K_Events").points
    check("C7 both records kept at equal ts (no discard)",
          len(pts) == 2, "n=%s" % len(pts))
    check("C7 equal-ts deterministic (minute before drive)",
          pts[0] == (a.UtcTime, ob.EV_REG)
          and pts[1] == (a.UtcTime, ob.EV_OK),
          "p=%s" % (pts,))


def test_c7_empty_collections():
    a = FakeAlgo()
    o = ob.Cat300Observer(a)
    o.enable("QQQ")
    o.emit()
    check("C7 empty event collections export no points",
          _series(a, "C3K_Events").points == [])


# ------------------------------- C6 ----------------------------------
def _assert_all_finite(a):
    # One assertion per series (Batch 4): an empty or fully finite
    # series passes with a single check().
    for name in ("C3K_CashMin", "C3K_MarginUsed", "C3K_FundNeed",
                 "C3K_FundAvail", "C3K_Summary", "C3K_Events",
                 "C3K_Batches", "C3K_DecMeta", "C3K_DecW"):
        pts = _series(a, name).points
        check("C6 no nonfinite numeric output in " + name,
              all(isfinite(y) for _x, y in pts),
              "n=%d" % len(pts))


def test_c6_nonfinite_cash():
    # NaN cash first, then valid negative cash: the valid value must
    # become BOTH the daily and the global minimum; the NaN and the
    # infinities must not enter any numeric output.
    a = FakeAlgo(utc=datetime(2026, 8, 31, 15, 0, 0))
    o = ob.Cat300Observer(a)
    o.enable("QQQ")
    a.portfolio.cash = float("nan")
    o.cash_obs("pre")
    a.portfolio.cash = -10.0
    o.cash_obs("ord")
    a.portfolio.cash = inf
    o.cash_obs("post")
    e = a.UtcTime
    o.emit()
    f = _summary(o, e)
    check("C6 valid -10 becomes global min after NaN",
          f[8] == -10.0 and f[10] != 0 and f[9] == 0.0,
          "gmin=%s ts=%s kind=%s" % (f[8], f[9], f[10]))
    check("C6 min-cash boundary attributes to ord", f[10] == 4)
    check("C6 coverage counts nonfinite observations too",
          f[2] == 1 and f[3] == 1 and f[4] == 1 and f[6] == 1,
          "pre,ord,post,end=%s,%s,%s,%s" % (f[2], f[3], f[4], f[6]))
    check("C6 nonfinite cash count exported (NaN + inf + end)",
          f[62] == 3)
    pts = _series(a, "C3K_CashMin").points
    check("C6 daily min is the valid -10 (single finite point)",
          pts == [(e.date(), -10.0)], "pts=%s" % (pts,))
    check("C6 negative counter counts only the valid -10",
          f[7] == 1, "neg=%s" % f[7])
    _assert_all_finite(a)


def test_c6_nonfinite_margin():
    # Nonfinite margin with valid cash: the margin series excludes
    # the NaN, the cash extremum keeps working.
    a = FakeAlgo(utc=datetime(2026, 8, 31, 15, 0, 0))
    o = ob.Cat300Observer(a)
    o.enable("QQQ")
    a.portfolio.cash = 500.0
    a.portfolio.total_margin_used = float("nan")
    o.cash_obs("pre")
    a.portfolio.total_margin_used = 250.0
    o.cash_obs("post")
    e = a.UtcTime
    o.emit()
    f = _summary(o, e)
    check("C6 nonfinite margin count exported", f[63] == 1)
    check("C6 valid cash extremum preserved alongside NaN margin",
          f[8] == 500.0 and f[10] != 0)
    marg = _series(a, "C3K_MarginUsed").points
    check("C6 margin series keeps only the valid 250",
          marg == [(e.date(), 250.0)], "pts=%s" % (marg,))
    _assert_all_finite(a)


def test_c6_nonfinite_funding():
    # Nonfinite funding operands, then valid funding: the funding
    # series and headroom must hold only the valid evaluation; the
    # evals counter covers both.
    a = FakeAlgo(utc=datetime(2026, 8, 31, 15, 0, 0))
    o = ob.Cat300Observer(a)
    o.enable("QQQ")
    o.funding("QQQ", 1e5, 0.0, float("nan"), 95000.0,
              "funding_nonfinite")
    a._utc = datetime(2026, 8, 31, 15, 1, 0)
    o.funding("QQQ", 1e5, 0.0, 5000.0, 95000.0, "pass")
    e = a.UtcTime
    o.emit()
    f = _summary(o, e)
    check("C6 nonfinite funding count exported", f[64] == 1)
    check("C6 funding evals still count both outcomes", f[11] == 2)
    check("C6 gate-outcome counters preserved",
          f[12] == 0 and f[13] == 1,
          "blk=%s nonfin=%s" % (f[12], f[13]))
    check("C6 headroom = the valid pair only (validity via series)",
          f[14] == 90000.0
          and len(_series(a, "C3K_FundNeed").points) == 1
          and len(_series(a, "C3K_FundAvail").points) == 1,
          "head=%s need=%s avl=%s"
          % (f[14], _series(a, "C3K_FundNeed").points,
             _series(a, "C3K_FundAvail").points))
    _assert_all_finite(a)


def test_c6_all_invalid_vs_zero():
    # All-invalid observations must be distinguishable from a valid
    # zero: a nan-only history has NO min-cash ts (sentinel -1) and
    # no daily point; a genuine zero carries a real ts and a 0.0
    # daily point.
    a = FakeAlgo(utc=datetime(2026, 8, 31, 15, 0, 0))
    o = ob.Cat300Observer(a)
    o.enable("QQQ")
    a.portfolio.cash = float("nan")
    o.cash_obs("pre")
    o.emit()
    f = _summary(o, a.UtcTime)
    check("C6 all-invalid: no valid min (ts sentinel + kind 0)",
          f[8] == 0.0 and f[9] == -1.0 and f[10] == 0,
          "gmin=%s ts=%s kind=%s" % (f[8], f[9], f[10]))
    check("C6 all-invalid: nonfinite count incl. end + coverage",
          f[62] == 2 and f[6] == 1)
    check("C6 all-invalid: no daily cash point",
          _series(a, "C3K_CashMin").points == [])

    b = FakeAlgo(utc=datetime(2026, 8, 31, 15, 0, 0))
    o2 = ob.Cat300Observer(b)
    o2.enable("QQQ")
    b.portfolio.cash = 0.0
    o2.cash_obs("pre")
    e2 = b.UtcTime
    o2.emit()
    g = _summary(o2, e2)
    check("C6 genuine zero: real min kind, zero daily point",
          g[8] == 0.0 and g[10] == 2 and g[9] == 0.0
          and _series(b, "C3K_CashMin").points == [(e2.date(), 0.0)],
          "kind=%s ts=%s pts=%s"
          % (g[10], g[9], _series(b, "C3K_CashMin").points))
    check("C6 genuine zero: no nonfinite count", g[62] == 0)


def test_c6_neg_infinity():
    # Negative infinity is nonfinite ONLY: it counts in field 62,
    # never in field 7 (negative cash) and never emits EV_NEG.
    # The valid -5.0 is observed twice (ord + emit's end obs), so
    # field 7 = 2 and the EV_NEG multiplicity = 2.
    a = FakeAlgo(utc=datetime(2026, 8, 31, 15, 0, 0))
    o = ob.Cat300Observer(a)
    o.enable("QQQ")
    a.portfolio.cash = -inf
    o.cash_obs("pre")
    o.cash_obs("post")
    a.portfolio.cash = -5.0
    o.cash_obs("ord")
    e = a.UtcTime
    o.emit()
    f = _summary(o, e)
    check("C6 -inf counts nonfinite only (ord + end negatives)",
          f[62] == 2 and f[7] == 2,
          "nf=%s neg=%s" % (f[62], f[7]))
    check("C6 EV_NEG fires only for the two valid negatives",
          f[29] == 2
          and f[42 + ob._EV_CODES.index(ob.EV_NEG)] == 2,
          "admissions=%s negmult=%s"
          % (f[29], f[42 + ob._EV_CODES.index(ob.EV_NEG)]))
    check("C6 -inf never enters the extremum or the series",
          f[8] == -5.0 and f[10] != 0
          and _series(a, "C3K_CashMin").points == [(e.date(), -5.0)],
          "gmin=%s kind=%s pts=%s"
          % (f[8], f[10], _series(a, "C3K_CashMin").points))
    _assert_all_finite(a)


def test_c6_nonfinite_headroom():
    # Finite operands can overflow to a nonfinite derived headroom
    # (avail - need = -1e308 - 1e308 = -inf): it must count in
    # field 64 (with EV_FNONFIN gate evidence) and never enter the
    # headroom extremum or the funding series; a valid later
    # evaluation still lands.
    a = FakeAlgo(utc=datetime(2026, 8, 31, 15, 0, 0))
    o = ob.Cat300Observer(a)
    o.enable("QQQ")
    o.funding("QQQ", 100000.0, 0.0, 1e308, -1e308, "pass")
    a._utc = datetime(2026, 8, 31, 15, 1, 0)
    o.funding("QQQ", 100000.0, 0.0, 5000.0, 95000.0, "pass")
    e = a.UtcTime
    o.emit()
    f = _summary(o, e)
    check("C6 nonfinite derived headroom counts in field 64",
          f[64] == 1 and f[11] == 2, "nf=%s evals=%s" % (f[64], f[11]))
    check("C6 overflow head keeps EV_FNONFIN gate evidence",
          f[29] == 1 and f[12] == 0,
          "admissions=%s blk=%s" % (f[29], f[12]))
    check("C6 overflow head never enters the extremum",
          f[14] == 90000.0, "head=%s" % f[14])
    need_pts = _series(a, "C3K_FundNeed").points
    avl_pts = _series(a, "C3K_FundAvail").points
    check("C6 funding series carry only the valid evaluation",
          len(need_pts) == 1 and need_pts[0][1] == 5000.0
          and len(avl_pts) == 1 and avl_pts[0][1] == 95000.0,
          "need=%s avl=%s" % (need_pts, avl_pts))
    _assert_all_finite(a)


# ------------------------------- C8 ----------------------------------
def test_c8_cash_margin_overflow():
    # Reduced series caps: the third distinct day and emit's own
    # end observation (same third day) both DROP for cash and
    # margin; collisions stay zero (no repeated keys).
    old_cash = ob._CASH_CAP
    ob._CASH_CAP = 2
    try:
        a = FakeAlgo(utc=datetime(2026, 8, 31, 15, 0, 0))
        o = ob.Cat300Observer(a)
        o.enable("QQQ")
        a.portfolio.cash = 100.0
        a.portfolio.total_margin_used = 10.0
        o.cash_obs("pre")
        a._utc = datetime(2026, 9, 1, 15, 0, 0)
        a.portfolio.cash = 90.0
        a.portfolio.total_margin_used = 20.0
        o.cash_obs("pre")
        a._utc = datetime(2026, 9, 2, 15, 0, 0)
        a.portfolio.cash = 80.0
        a.portfolio.total_margin_used = 30.0
        o.cash_obs("pre")
        e = a.UtcTime
        o.emit()
    finally:
        ob._CASH_CAP = old_cash
    f = _summary(o, e)
    check("C8 cash drop counted (3rd day + end obs)",
          f[65] == 2, "f65=%s" % f[65])
    check("C8 margin drop counted (3rd day + end obs)",
          f[66] == 2, "f66=%s" % f[66])
    check("C8 funding drops zero without funding overflow",
          f[67] == 0 and f[68] == 0)
    check("C8 collisions zero (distinct keys only)",
          f[69] == 0 and f[70] == 0)
    _assert_all_finite(a)


def test_c8_funding_overflow():
    # Reduced funding cap: the third distinct-ts evaluation drops
    # for BOTH series; aggregations stay zero.
    old_env = ob._ENV_CAP
    ob._ENV_CAP = 2
    try:
        a = FakeAlgo(utc=datetime(2026, 8, 31, 15, 0, 0))
        o = ob.Cat300Observer(a)
        o.enable("QQQ")
        o.funding("QQQ", 100.0, 0.0, 1.0, 2.0, "pass")
        a._utc = datetime(2026, 8, 31, 15, 1, 0)
        o.funding("QQQ", 100.0, 0.0, 1.0, 2.0, "pass")
        a._utc = datetime(2026, 8, 31, 15, 2, 0)
        o.funding("QQQ", 100.0, 0.0, 1.0, 2.0, "pass")
        e = a.UtcTime
        o.emit()
    finally:
        ob._ENV_CAP = old_env
    f = _summary(o, e)
    check("C8 funding drops counted (need + avail)",
          f[67] == 1 and f[68] == 1,
          "need=%s avl=%s" % (f[67], f[68]))
    check("C8 cash/margin untouched by funding overflow",
          f[65] == 0 and f[66] == 0)
    check("C8 funding aggregations zero (distinct ts)",
          f[71] == 0 and f[72] == 0)
    _assert_all_finite(a)


def test_c8_coll_aggregation():
    # Repeated same-day keys aggregate (MIN cash / MAX margin),
    # counted as collisions NOT drops; no overflow -> explicit
    # zero drop counters.
    a = FakeAlgo(utc=datetime(2026, 8, 31, 15, 0, 0))
    o = ob.Cat300Observer(a)
    o.enable("QQQ")
    a.portfolio.cash = 100.0
    a.portfolio.total_margin_used = 10.0
    o.cash_obs("pre")
    a.portfolio.cash = 60.0
    a.portfolio.total_margin_used = 40.0
    o.cash_obs("ord")
    e = a.UtcTime
    o.emit()
    f = _summary(o, e)
    check("C8 same-day repeats count as collisions (pre+ord+end)",
          f[69] == 2 and f[70] == 2,
          "cash=%s marg=%s" % (f[69], f[70]))
    check("C8 explicit zero drops without overflow",
          f[65] == 0 and f[66] == 0 and f[67] == 0 and f[68] == 0
          and f[71] == 0 and f[72] == 0)
    check("C8 aggregation folds MIN cash / MAX margin",
          _series(a, "C3K_CashMin").points == [(e.date(), 60.0)]
          and _series(a, "C3K_MarginUsed").points == [(e.date(), 40.0)],
          "cash=%s marg=%s" % (_series(a, "C3K_CashMin").points,
                               _series(a, "C3K_MarginUsed").points))
    _assert_all_finite(a)


def test_c5a_capture_order_and_forwarding():
    # Execution seam: _gate stub - operand order + forwarding + outcomes.
    def env(px):
        seq, st, rec = [], [0, 0], []

        def pend():
            st[1] += 1
            seq.append("pend")
            return 4000.0

        class _P:
            @property
            def cash(self):
                st[0] += 1
                seq.append("cash")
                return 100000.0

        ctl = ex.RebalanceController.__new__(ex.RebalanceController)
        ctl._active = lambda: b
        ctl._halt = False
        ctl._foreign_open = []
        ctl._owned = {}
        ctl._px_ok = lambda t: True
        ctl._regular_open = lambda: True
        ctl._in_window = lambda b: True
        ctl._fric = lambda: 0.0
        ctl._buy_commitments = pend
        ctl._algo = types.SimpleNamespace(portfolio=_P())
        ctl._data = types.SimpleNamespace(
            _securities={"QQQ": types.SimpleNamespace(price=px)})
        ctl._obs = types.SimpleNamespace(
            funding=lambda t, c, p, n, a, o_:
                rec.append((t, c, p, n, a, o_)))
        return ctl, seq, st, rec

    b = types.SimpleNamespace(superseded=False, phase="PENDING",
                              block_reason=None, current_round=0)
    leg = types.SimpleNamespace(kind="buy", ticker="QQQ", attempts=[])
    old_cg = ex.cross_gate
    ex.cross_gate = lambda *a: (True, "ok")
    try:
        ctl, seq, st, rec = env(50.0)
        ok, why = ctl._gate(b, leg, 10)
        check("C5-A gate passes with unchanged funding",
              ok and why == "ok", "ok=%s why=%s" % (ok, why))
        check("C5-A cash before pending, once each",
              seq == ["cash", "pend"] and st == [1, 1],
              "seq=%s counts=%s" % (seq, st))
        check("C5-A captured cash forwarded unchanged",
              rec[0] == ("QQQ", 100000.0, 4000.0, 500.0, 96000.0,
                         "ok"), "rec=%s" % (rec[0],))
        ctl, seq, st, rec = env(50.0)
        ok, why = ctl._gate(b, leg, 2000)
        check("C5-A insufficient outcome unchanged",
              not ok and why == "insufficient_confirmed_cash"
              and rec[0] == ("QQQ", 100000.0, 4000.0, 100000.0,
                             96000.0, "insufficient_confirmed_cash"),
              "rec=%s" % (rec[0],))
        ctl, seq, st, rec = env(float("inf"))
        ok, why = ctl._gate(b, leg, 10)
        check("C5-A nonfinite-need outcome unchanged",
              not ok and why == "funding_nonfinite" and st == [1, 1],
              "ok=%s why=%s st=%s" % (ok, why, st))
    finally:
        ex.cross_gate = old_cg


def test_c5a_nonfinite_cash():
    # Nonfinite captured cash: f64 + EV_FNONFIN, out of extrema/series.
    a = FakeAlgo(utc=datetime(2026, 8, 31, 15, 0, 0))
    o = ob.Cat300Observer(a)
    o.enable("QQQ")
    o.funding("QQQ", float("nan"), 0.0, 1.0, 2.0, "funding_nonfinite")
    a._utc = datetime(2026, 8, 31, 15, 1, 0)
    o.funding("QQQ", 100.0, 0.0, 1.0, 2.0, "pass")
    e = a.UtcTime
    o.emit()
    f = _summary(o, e)
    m = f[42 + ob._EV_CODES.index(ob.EV_FNONFIN)]
    check("C5-A nonfinite cash: f64=1, EV_FNONFIN once",
          f[64] == 1 and f[11] == 2 and f[29] == 1 and m == 1,
          "f64=%s fevals=%s adm=%s m=%s" % (f[64], f[11], f[29], m))
    npts = (len(_series(a, "C3K_FundNeed").points)
            + len(_series(a, "C3K_FundAvail").points))
    check("C5-A nonfinite cash excluded from headroom (series validity)",
          f[14] == 1.0 and npts == 2, "head=%s npts=%s" % (f[14], npts))
    _assert_all_finite(a)


def main():
    print("observer _NFIELDS=%s len(_EV_CODES)=%s"
          % (ob._NFIELDS, len(ob._EV_CODES)))
    test_c1_collision_and_roundtrip()
    test_c1_fresh_zero_state()
    test_c2_dates()
    test_c3_multiplicity()
    test_c6_nonfinite_cash()
    test_c6_nonfinite_margin()
    test_c6_nonfinite_funding()
    test_c6_all_invalid_vs_zero()
    test_c6_neg_infinity()
    test_c6_nonfinite_headroom()
    test_c8_cash_margin_overflow()
    test_c8_funding_overflow()
    test_c8_coll_aggregation()
    test_c5a_capture_order_and_forwarding()
    test_c5a_nonfinite_cash()
    test_c7_chronology()
    test_c7_equal_timestamps()
    test_c7_empty_collections()
    print("CHECKS_FAILED=%d" % len(FAILS))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
