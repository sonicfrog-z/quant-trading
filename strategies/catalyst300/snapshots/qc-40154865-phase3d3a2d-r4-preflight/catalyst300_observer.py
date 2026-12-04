"""Catalyst 300 R4 observation-only evidence collector (3D-3A-2D-R4).

Observation-only: reads state via injected references; never
mutates controller/strategy state; no monkey-patching. Disabled
by default (obs param == "1" AND enable() called by main.py).

Correction history: the F1-F12 record was RELOCATED verbatim to
catalyst300_observer_c4_tests.py. B8 (C9-A): decision() takes
batch=None; DecMeta = 5 fields (see C3K_DecMeta).

Fixed ticker schema (slot order = main.TICKERS):
    0 IWB, 1 QQQ, 2 BIL, 3 XLE, 4 TQQQ, 5 SGOL, 6 PDBC, 7 DBMF, 8 CAOS

Charts / series (9 custom; <= 10 Free quota): C3K Cash Safety =
C3K_CashMin LINE + C3K_MarginUsed LINE; C3K Funding Gate =
C3K_FundNeed/C3K_FundAvail SCATTER; C3K Execution Evidence =
C3K_Events/C3K_Batches SCATTER; C3K Decision Evidence =
C3K_DecMeta/C3K_DecW/C3K_Summary SCATTER.

Series encodings:
    C3K_CashMin    x = UTC session date; y = MIN cash that date
                   (all boundaries); budget 1000.
    C3K_MarginUsed x = UTC session date; y = MAX margin req
                   (NOT borrowing); budget 1000.
    C3K_FundNeed   x = UTC ts; y = MAX required funds
                   (supplementary); cap 3500.
    C3K_FundAvail  x = UTC ts; y = MIN available funds
                   (supplementary); cap 3500.
    C3K_Events     x = UTC ts: minute events (codes >= EV_HOLD)
                   carry their event ts; drive codes (< EV_HOLD,
                   DAY) carry the day's LAST drive ts. y = bitwise
                   OR of codes present.
                   C7: one chronological emission, (ts, kind)
                   sort, minute events first. Budget 3800.
    C3K_Batches    x = anchor + batch index i*6 + field j (TRANSPORT
                   slot, anchor = start_date like Decision
                   Evidence); y = field j of batch i (six-field
                   census below); cap 100 batches = 600 points.
    C3K_DecMeta    x = anchor + seq*5 + field j; y = field j of
                   record seq: 0 UTC ts (Unix s), 1 class (0 hold,
                   1 rebalance, 2 boot, 3 breaker), 2 signal ym
                   (0 none), 3 alloc-present, 4 batch index by
                   identity in ctrl._batches (-1 none/not found/
                   ctrl absent); 5 fields required per seq;
                   absent slot = missing; drops in field 32;
                   cap 400 = 2000 points.
    C3K_DecW       x = anchor + seq*9 + ticker index; y = raw
                   target weight (0.0 when not targeted); 9 points
                   per
                   record with an allocation; absent slot x =
                   missing (never zero-interpreted); cap 4000
                   points.
    C3K_Summary    x = UtcTime_end + k seconds (k = 1..83); y = field
                   value (map below).

Batch census fields (C3K_Batches):
    x = anchor + i*6 + field j (TRANSPORT slot; anchor = the
    Decision Evidence anchor, i = batch insertion index in the
    controller's batch list). y = field j of batch i, six
    INDEPENDENT fixed-width fields: 0 phase_num (PENDING 1, SELLING 2, BUYING 3, COMPLETE 4,
    BLOCKED 5, MANUAL 6, other 7; phase values are the
    controller's string constants), 1 replacement rounds used,
    2 recovery sessions (unbounded), 3 superseded flag,
    4 breaker flag (priority == "breaker"), 5
    session_day_offset = days before the final session (d0 -
    execution_session, >= 0); -1 = execution_session
    missing/unresolvable (MISSING sentinel, never a valid
    date; decode date = final-session date minus offset).
    All 6 fields required per batch; absent slot x = missing
    (never zero-interpreted); decoder: offset // 6 = i,
    offset % 6 = j (order-independent); drops whole-record
    in Summary field 35.

Attempt census (C10, offsets >= 600): x = anchor + 600 +
    seq*11 + j; y = field j of the seq-th attempt, insertion
    order (read-only at emit, no reconcile/mutation; cap 300
    whole records, excess = field 82). 0 batch idx, 1 leg
    idx, 2 ticker idx, 3 round, 4 native id (-1 missing),
    5 signed requested qty, 6 controller cached status,
    7 controller signed cum fill, 8 native ticket status,
    9 native ticket cum fill, 10 ownership (1 exact pair,
    0 mismatch, -1 none/no id). Status codes: 1 NEW 2
    SUBMITTED 3 PARTIALLY_FILLED 4 FILLED 6 CANCELED 7 NONE
    8 INVALID 9 CANCEL_PENDING 10 UPDATE_SUBMITTED -1
    missing 0 unknown.

Summary field map (k -> value):
     1 coverage: od observations (independent count, no packing)
     2 coverage: pre observations
     3 coverage: post observations
     4 coverage: ord observations
     5 coverage: sess observations
     6 coverage: end observations
     (independent counters; 0 = boundary never observed)
     7 total negative-cash observations (finite values only;
       nonfinite negatives count only in field 62)
     8 global minimum observed cash (raw double; 0.0 if none)
     9 global min-cash ts: seconds relative to emit UtcTime
       (-1 none; validity = field 10 != 0 + this ts)
    10 global min-cash boundary: 1 od, 2 pre, 3 post, 4 ord, 5 sess,
       6 end (0 none)
    11 funding evaluations (all outcomes, pass + fail)
    12 funding blocks: insufficient_confirmed_cash
    13 funding blocks: funding_nonfinite
    14 minimum PAIRED funding headroom (avail - need; 0.0 if none)
    15 min-headroom ts: seconds relative to emit UtcTime
       (-1 none; pair with the funding-series points)
    16 min-headroom ticker schema index (-1 none)
    17 batches registered
    18 batches COMPLETE
    19 batches superseded
    20 batches MANUAL
    21 batches terminal-BLOCKED (unresolved at census)
    22 decisions recorded
    23 submission attempts total (all legs)
    24 attempts with a native order id
    25 attempts final Filled
    26 attempts final Canceled
    27 attempts final Invalid
    28 attempts unresolved (None / non-terminal status)
    29 event admissions attempted (all codes)
    30 events dropped by the combined events budget
    31 event same-key collisions (OR-presence is lossless; count is
       informational)
    32 decisions dropped by the 400-decision cap
    33 decision-weight points admitted
    34 decision-weight points dropped by the 4000 cap
    35 batch census RECORDS dropped by the 100 cap
    36 drive days recorded (C3K_Events day points)
    37 owned order events received
    38 foreign (non-owned) order events received
    39 owned order events Filled
    40 owned order events Canceled
    41 owned order events Invalid
    42..61 per-code event multiplicity: field 42 + j = j-th code
    of _EV_CODES ((1, 2, ... 524288), 20 codes); counts include
    budget-dropped events (ledger complete even when the
    OR-presence series is truncated); 0 = never fired; sum of
    42..61 = field 29; C3K_Events OR encoding unchanged.
    62 nonfinite CASH observations (excluded from extrema and the
       cash series; coverage counts unchanged)
    63 nonfinite MARGIN observations (excluded from the margin
       series)
    64 nonfinite FUNDING evaluations (nonfinite operands OR a
       nonfinite derived headroom from finite operands; excluded
       from the funding series and the minimum headroom; field 11
       still counts every evaluation)
    65-68 dropped records (budget): cash/margin/FundNeed/FundAvail
    69-72 same-key MIN/MAX folds (NOT drops): same four
    73 unsafe approvals; 74 unexpected; 75 passed (derived);
    76-80 min-headroom record: outcome code (_FOK, 0 missing)
    + cash/pend/need/avail
    81 controller ownership-map cardinality (-1 ctrl absent)
    82 attempts not exported (cap 300)
    83 native tickets observed (-1 no transactions)
    All-nonfinite history: f8 0.0, f9 -1, no C3K_CashMin point;
    genuine zero: real ts + 0.0 point. Validity is NOT ts >= 0:
    see the field 9/15 notes + funding-series points.
"""
from AlgorithmImports import *
from datetime import datetime as _DT
from datetime import timedelta as _TD
from math import isfinite

EV_OK = 1
EV_AUTH = 2
EV_WIN = 4
EV_MUT = 8
EV_NONFIN = 16
EV_HOLD = 32  # retired in R4 (F1): no longer emitted; kept so legacy
              # imports/tests referencing it keep working
EV_REG = 64
EV_SUP = 128
EV_COMP = 256
EV_MAN = 512
EV_PLANBLK = 1024
EV_NEG = 2048
EV_FBLK = 4096
EV_FNONFIN = 8192
EV_DHOLD = 16384
EV_DREB = 32768
EV_DBOOT = 65536
EV_DBREAK = 131072
EV_BLK = 262144
EV_GBLK = 524288

_TICK_SCHEMA = ("IWB", "QQQ", "BIL", "XLE", "TQQQ",
                "SGOL", "PDBC", "DBMF", "CAOS")
_EV_BUDGET = 3800
_ENV_CAP = 3500
_CASH_CAP = 1000
_BATCH_CAP = 100
_DEC_CAP = 400
_DW_CAP = 4000
_NFIELDS = 83
# C5-B: funding outcome codes (0 = missing record).
_FOK = {"ok": 1, "insufficient_confirmed_cash": 2,
        "funding_nonfinite": 3}
_EPOCH = _DT(1970, 1, 1)
_PHASE_NUM = {"PENDING": 1, "SELLING": 2, "BUYING": 3,
              "COMPLETE": 4, "BLOCKED": 5, "MANUAL": 6}
_BOUND_NUM = {"od": 1, "pre": 2, "post": 3,
              "ord": 4, "sess": 5, "end": 6}
# C3: fixed ascending code list (summary fields 42..61 = per-code
# multiplicity counters in this order; see field map).
_EV_CODES = (1, 2, 4, 8, 16, 32, 64, 128, 256, 512, 1024, 2048,
             4096, 8192, 16384, 32768, 65536, 131072, 262144, 524288)
_ATT_CAP = 300
# C10: native OrderStatus -> exported code (-1 missing, 0
# unknown). Keyed by UPPERCASE name, underscores stripped, so the
# real IntEnum (.name camelCase) and string stubs map identically.
_ST = {"NEW": 1, "SUBMITTED": 2, "PARTIALLYFILLED": 3, "FILLED": 4,
       "CANCELED": 6, "NONE": 7, "INVALID": 8, "CANCELPENDING": 9,
       "UPDATESUBMITTED": 10}
_STI = dict((t, i) for i, t in enumerate(_TICK_SCHEMA))


def _stc(s):
    if s is None:
        return -1
    return _ST.get(str(getattr(s, "name", s)).upper().replace("_", ""), 0)


class Cat300Observer:
    """Disabled-by-default observation hooks (R4: F1-F12)."""

    def __init__(self, algo, ctrl=None):
        # B8/C9-A: ctrl = the RebalanceController whose
        # register_intent / register_breaker returns are fed to
        # decision(batch=...); used only to resolve batch indexes.
        self._a = algo
        self._ctrl = ctrl
        self._on = str(algo.get_parameter("obs", "")) == "1"
        self._cov = {"od": 0, "pre": 0, "post": 0, "ord": 0,
                     "sess": 0, "end": 0}
        self._cash_min = {}
        self._margin = {}
        self._need = {}
        self._avail = {}
        self._ev = {}
        self._drv = {}
        self._evn = {}
        self._ev_adds = 0
        self._ev_drop = 0
        self._ev_coll = 0
        self._cash_drop = self._cash_coll = 0
        self._marg_drop = self._marg_coll = 0
        self._need_drop = self._need_coll = 0
        self._avail_drop = self._avail_coll = 0
        self._neg = 0
        self._nf_cash = 0
        self._nf_marg = 0
        self._nf_fund = 0
        self._gmin = None
        self._gmin_ts = None
        self._gmin_kind = 0
        self._head = None
        self._head_ts = None
        self._head_tick = None
        self._head_rec = None
        self._funsafe = 0
        self._fevals = 0
        self._fblk = {"insufficient_confirmed_cash": 0,
                      "funding_nonfinite": 0}
        self._bats = []
        self._bat_drop = 0
        self._disp = {"reg": 0, "complete": 0, "superseded": 0,
                      "manual": 0, "blocked": 0}
        self._att = {"total": 0, "id": 0, "filled": 0, "canceled": 0,
                     "invalid": 0, "unresolved": 0}
        self._dmeta = []
        self._dm_drop = 0
        self._anchor = getattr(self._a, "start_date", None) or self._a.UtcTime
        self._dw = []
        self._dw_drop = 0
        self._decs = 0
        self._oev = {"filled": 0, "canceled": 0, "invalid": 0,
                     "other": 0}
        self._oev_f = 0

    @property
    def enabled(self):
        return self._on

    def enable(self, qqq):
        """Register the session-end boundary and build the charts
        early so any platform series-quota warning lands in the
        persisted log head. No-op when disabled."""
        if not self._on:
            return
        a = self._a
        a.schedule.on(a.date_rules.every_day(qqq),
                      a.time_rules.before_market_close(qqq, 1),
                      self._session_end)
        ch1 = Chart("C3K Cash Safety")
        a.add_chart(ch1)
        self._s_cash = Series("C3K_CashMin", SeriesType.LINE)
        self._s_marg = Series("C3K_MarginUsed", SeriesType.LINE)
        ch1.add_series(self._s_cash)
        ch1.add_series(self._s_marg)
        ch2 = Chart("C3K Funding Gate")
        a.add_chart(ch2)
        self._s_need = Series("C3K_FundNeed", SeriesType.SCATTER)
        self._s_avail = Series("C3K_FundAvail", SeriesType.SCATTER)
        ch2.add_series(self._s_need)
        ch2.add_series(self._s_avail)
        ch3 = Chart("C3K Execution Evidence")
        a.add_chart(ch3)
        self._s_ev = Series("C3K_Events", SeriesType.SCATTER)
        self._s_cen = Series("C3K_Batches", SeriesType.SCATTER)
        ch3.add_series(self._s_ev)
        ch3.add_series(self._s_cen)
        ch4 = Chart("C3K Decision Evidence")
        a.add_chart(ch4)
        self._s_dm = Series("C3K_DecMeta", SeriesType.SCATTER)
        self._s_dw = Series("C3K_DecW", SeriesType.SCATTER)
        self._s_sum = Series("C3K_Summary", SeriesType.SCATTER)
        ch4.add_series(self._s_dm)
        ch4.add_series(self._s_dw)
        ch4.add_series(self._s_sum)

    # -------------------------------------------------- boundaries
    def cash_obs(self, kind):
        """Actual cash/margin observation at a named boundary (P0-C).
        Settled vs unsettled: under ImmediateSettlement the platform
        has no unsettled cash bucket (code-proven), so portfolio.cash
        IS the settled figure; recorded for completeness. Margin is
        tracked separately: margin requirement is NOT borrowing."""
        if not self._on:
            return
        ts = self._a.UtcTime
        d = ts.date()
        self._cov[kind] = self._cov.get(kind, 0) + 1
        c = float(self._a.portfolio.cash)
        if isfinite(c):
            r = self._put(self._cash_min, d, c, False, _CASH_CAP)
            self._cash_coll += (r == 1)
            self._cash_drop += (r == 2)
            if self._gmin is None or c < self._gmin:
                self._gmin = c
                self._gmin_ts = ts
                self._gmin_kind = _BOUND_NUM.get(kind, 0)
            if c < 0:
                self._neg += 1
                self._ev_add(EV_NEG)
        else:
            # C6: nonfinite cash never enters extrema or the cash
            # series; the observation still counts toward coverage.
            self._nf_cash += 1
        m = float(self._a.portfolio.total_margin_used)
        if isfinite(m):
            r = self._put(self._margin, d, m, True, _CASH_CAP)
            self._marg_coll += (r == 1)
            self._marg_drop += (r == 2)
        else:
            self._nf_marg += 1

    def _session_end(self):
        self.cash_obs("sess")

    # ------------------------------------------- execution evidence
    def event(self, code):
        if self._on:
            self._ev_add(code)

    def _batch_idx(self, b):
        # B8/C9-A: identity index in the EXISTING controller
        # _batches collection; -1 = no batch/not found/ctrl absent.
        if b is None or self._ctrl is None:
            return -1
        for i, x in enumerate(self._ctrl._batches):
            if x is b:
                return i
        return -1

    def decision(self, action, sig=None, effective=None, batch=None):
        """F1/F10: classify the confirmed decision and record its
        evidence (classification, signal ym, target weights on the
        fixed ticker schema). One entry point for hold / rebalance /
        boot / breaker; EV_REG stays single-source at register_intent.
        B8: batch = the register_intent/register_breaker return;
        field 4 = its _batches index (-1 when None)."""
        if not self._on:
            return
        cls = {"hold": 0, "rebalance": 1, "boot": 2, "breaker": 3}.get(
            action, 0)
        self._ev_add((EV_DHOLD, EV_DREB, EV_DBOOT, EV_DBREAK)[cls])
        if self._decs >= _DEC_CAP:
            self._dm_drop += 1
            return
        seq = self._decs
        self._decs += 1
        alloc = 0 if effective is None else 1
        self._dmeta.append((self._a.UtcTime, cls,
                            0 if sig is None else sig, alloc,
                            self._batch_idx(batch)))
        if not alloc:
            return
        if len(self._dw) + 9 > _DW_CAP:
            self._dw_drop += 9
            return
        for i, t in enumerate(_TICK_SCHEMA):
            self._dw.append((self._anchor + _TD(seconds=seq * 9 + i),
                             float((effective or {}).get(t, 0.0))))

    def funding(self, ticker, cash, pend, need, avail, outcome):
        """F4/F5: capture ORIGINAL operands (cash captured at the
        controller site, not reconstructed; others as-is) and the
        outcome/reason for every evaluation. Paired headroom =
        avail - need from the captured pair (no recomputation)."""
        if not self._on:
            return
        ts = self._a.UtcTime
        self._fevals += 1
        self._fblk[outcome] = self._fblk.get(outcome, 0) + 1
        finite = (isfinite(cash) and isfinite(need)
                  and isfinite(avail) and isfinite(pend))
        head = avail - need if finite else 0.0
        # C6: finite operands can still overflow to a nonfinite
        # derived headroom; validate the computed head with the same
        # finite logic and nonfinite funding counter.
        finite = finite and isfinite(head)
        if outcome == "insufficient_confirmed_cash":
            self._ev_add(EV_FBLK)
        elif outcome == "funding_nonfinite" or not finite:
            self._ev_add(EV_FNONFIN)
        # C5-B: unsafe-approval check (observation-only).
        if outcome == "ok" and (not finite or need > avail):
            self._funsafe += 1
        if finite:
            if self._head is None or head < self._head:
                self._head = head
                self._head_ts = ts
                self._head_tick = (_TICK_SCHEMA.index(ticker)
                                   if ticker in _TICK_SCHEMA else -1)
                self._head_rec = (cash, pend, need, avail,
                                  _FOK.get(outcome, 4))
        if not finite:
            # C6: nonfinite operands or derived headroom never enter
            # the funding series or the headroom extremum (already
            # guarded above); the evaluation still counts in
            # _fevals and _fblk.
            self._nf_fund += 1
            return
        r = self._put(self._need, ts, float(need), True, _ENV_CAP)
        self._need_coll += (r == 1)
        self._need_drop += (r == 2)
        r = self._put(self._avail, ts, float(avail), False, _ENV_CAP)
        self._avail_coll += (r == 1)
        self._avail_drop += (r == 2)

    def order_event(self, ev, owned):
        """F12: count native order-event outcomes, owned vs foreign."""
        if not self._on:
            return
        if not owned:
            self._oev_f += 1
            return
        st = ev.status
        if st == OrderStatus.Filled:
            self._oev["filled"] += 1
        elif st == OrderStatus.Canceled:
            self._oev["canceled"] += 1
        elif st == OrderStatus.Invalid:
            self._oev["invalid"] += 1
        else:
            self._oev["other"] += 1

    def census(self, batches):
        """F6/F12: index-keyed unique batch census (no same-session
        overwrite) + dispositions + attempt/native-outcome
        reconciliation, from the existing controller batch list."""
        if not self._on:
            return
        self._bats = []
        self._disp = {"reg": 0, "complete": 0, "superseded": 0,
                      "manual": 0, "blocked": 0}
        self._att = {"total": 0, "id": 0, "filled": 0, "canceled": 0,
                     "invalid": 0, "unresolved": 0}
        d0 = self._a.UtcTime.date()
        for i, b in enumerate(batches):
            self._disp["reg"] += 1
            if b.phase == "COMPLETE":
                self._disp["complete"] += 1
            if b.superseded:
                self._disp["superseded"] += 1
            if b.phase == "MANUAL":
                self._disp["manual"] += 1
            if b.phase == "BLOCKED":
                self._disp["blocked"] += 1
            if i < _BATCH_CAP:
                # C2: days BEFORE the final session (>= 0 for every
                # real batch, so historical dates stay distinct and
                # recoverable); -1 = execution_session missing, which
                # decodes as MISSING, never as a valid date.
                # C9-B1: fixed-width six-field record (replaces the
                # decimal pack; recovery sessions are unbounded).
                sd = -1
                if b.execution_session is not None:
                    sd = (d0 - b.execution_session).days
                self._bats.append((
                    _PHASE_NUM.get(b.phase, 7),
                    b.rounds_used,
                    b.recovery_sessions,
                    1 if b.superseded else 0,
                    1 if b.priority == "breaker" else 0,
                    sd))
            else:
                self._bat_drop += 1
            for leg in b.legs:
                for att in leg.attempts:
                    self._att["total"] += 1
                    if att.get("id") is not None:
                        self._att["id"] += 1
                    st = att.get("status")
                    if st == OrderStatus.Filled:
                        self._att["filled"] += 1
                    elif st == OrderStatus.Canceled:
                        self._att["canceled"] += 1
                    elif st == OrderStatus.Invalid:
                        self._att["invalid"] += 1
                    else:
                        self._att["unresolved"] += 1

    # ------------------------------------------------------- helpers
    def _ev_add(self, code):
        self._evn[code] = self._evn.get(code, 0) + 1
        self._ev_adds += 1
        ts = self._a.UtcTime
        if code < EV_HOLD:
            # drive codes: DAY resolution (per-day OR pack at the
            # day's last drive timestamp)
            d0 = ts.date()
            if d0 in self._drv:
                self._drv[d0][1] |= code
                self._drv[d0][0] = ts
            elif len(self._ev) + len(self._drv) < _EV_BUDGET:
                self._drv[d0] = [ts, code]
            else:
                self._ev_drop += 1
            return
        if ts in self._ev:
            self._ev[ts] |= code
            self._ev_coll += 1
        elif len(self._ev) + len(self._drv) < _EV_BUDGET:
            self._ev[ts] = code
        else:
            self._ev_drop += 1

    @staticmethod
    def _put(d, key, val, keep_max, cap):
        if key in d:
            cur = d[key]
            if (keep_max and val > cur) or (not keep_max and val < cur):
                d[key] = val
            return 1
        if len(d) >= cap:
            return 2
        d[key] = val
        return 0

    @staticmethod
    def _rel(ts, end):
        return -1.0 if ts is None else (ts - end).total_seconds()

    # ---------------------------------------------------------- emit
    def emit(self):
        """Flush all buffered points at their real timestamps. Runs at
        the TOP of on_end_of_algorithm, before the halt guard."""
        if not self._on:
            return
        self.cash_obs("end")
        end = self._a.UtcTime
        for d in sorted(self._cash_min):
            self._s_cash.add_point(d, self._cash_min[d])
        for d in sorted(self._margin):
            self._s_marg.add_point(d, self._margin[d])
        for ts in sorted(self._need):
            self._s_need.add_point(ts, self._need[ts])
        for ts in sorted(self._avail):
            self._s_avail.add_point(ts, self._avail[ts])
        # C7: single chronological emission of minute-level events
        # and daily drive aggregates; at equal timestamps minute
        # events (kind 0) sort before drive aggregates (kind 1);
        # no record is dropped and no timestamp is fabricated
        # (drive points keep the day's real last-drive timestamp).
        pts = [(ts, 0, v) for ts, v in self._ev.items()]
        pts += [(self._drv[d0][0], 1, self._drv[d0][1])
                for d0 in self._drv]
        for ts, _, v in sorted(pts):
            self._s_ev.add_point(ts, v)
        for i, r in enumerate(self._bats):
            b = self._anchor + _TD(seconds=i * 6)
            for j, y in enumerate(r):
                self._s_cen.add_point(b + _TD(seconds=j),
                                      float(y))
        # C10: read-only attempt census; offsets >= 600.
        f81 = f82 = f83 = -1
        c = self._ctrl
        if c is not None:
            f81 = len(c._owned)
            tx = getattr(self._a, "transactions", None)
            tk = dict((t.order_id, t) for t in
                      tx.get_order_tickets()) if tx else {}
            f83 = -1 if not tx else len(tk)
            tot = 0
            for bi, cb in enumerate(c._batches):
                for li, leg in enumerate(cb.legs):
                    for at in leg.attempts:
                        if tot >= _ATT_CAP:
                            tot += 1
                            continue
                        oid = at.get("id")
                        t = tk.get(oid) if oid is not None else None
                        ow = (c._owned.get(oid)
                              if oid is not None else None)
                        n8 = _stc(t.status) if t is not None else -1
                        n9 = t.quantity_filled if t is not None else -1
                        rec = (bi, li, _STI.get(leg.ticker, -1),
                               at.get("round", -1),
                               -1 if oid is None else oid,
                               at.get("qty", 0),
                               _stc(at.get("status")),
                               at.get("filled", 0), n8, n9,
                               int(ow[0] is cb and ow[1] is leg)
                               if ow is not None else -1)
                        x = self._anchor + _TD(seconds=600 + tot * 11)
                        for j, y in enumerate(rec):
                            self._s_cen.add_point(
                                x + _TD(seconds=j), float(y))
                        tot += 1
            f82 = max(0, tot - _ATT_CAP)
        for s, r in enumerate(self._dmeta):
            b = self._anchor + _TD(seconds=s * 5)
            ys = ((r[0] - _EPOCH).total_seconds(),
                  float(r[1]), float(r[2]), float(r[3]),
                  float(r[4]))
            for j, y in enumerate(ys):
                self._s_dm.add_point(b + _TD(seconds=j), y)
        for ts, w in self._dw:
            self._s_dw.add_point(ts, w)
        cov = self._cov
        nf = {
            1: cov.get("od", 0),
            2: cov.get("pre", 0),
            3: cov.get("post", 0),
            4: cov.get("ord", 0),
            5: cov.get("sess", 0),
            6: cov.get("end", 0),
            7: self._neg,
            8: 0.0 if self._gmin is None else self._gmin,
            9: self._rel(self._gmin_ts, end),
            10: self._gmin_kind,
            11: self._fevals,
            12: self._fblk.get("insufficient_confirmed_cash", 0),
            13: self._fblk.get("funding_nonfinite", 0),
            14: 0.0 if self._head is None else self._head,
            15: self._rel(self._head_ts, end),
            16: -1 if self._head_tick is None else self._head_tick,
            17: self._disp["reg"],
            18: self._disp["complete"],
            19: self._disp["superseded"],
            20: self._disp["manual"],
            21: self._disp["blocked"],
            22: self._decs,
            23: self._att["total"],
            24: self._att["id"],
            25: self._att["filled"],
            26: self._att["canceled"],
            27: self._att["invalid"],
            28: self._att["unresolved"],
            29: self._ev_adds,
            30: self._ev_drop,
            31: self._ev_coll,
            32: self._dm_drop,
            33: len(self._dw),
            34: self._dw_drop,
            35: self._bat_drop,
            36: len(self._drv),
            37: sum(self._oev.values()),
            38: self._oev_f,
            39: self._oev["filled"],
            40: self._oev["canceled"],
            41: self._oev["invalid"],
        }
        for j, c in enumerate(_EV_CODES):
            nf[42 + j] = self._evn.get(c, 0)
        nf[62] = self._nf_cash
        nf[63] = self._nf_marg
        nf[64] = self._nf_fund
        nf[65] = self._cash_drop
        nf[66] = self._marg_drop
        nf[67] = self._need_drop
        nf[68] = self._avail_drop
        nf[69] = self._cash_coll
        nf[70] = self._marg_coll
        nf[71] = self._need_coll
        nf[72] = self._avail_coll
        # C5-B fields 73-80 (docstring field map).
        nf[73] = self._funsafe
        fb = sum(self._fblk.values())
        ok = self._fblk.get("ok", 0)
        nf[74] = fb - nf[12] - nf[13] - ok
        nf[75] = ok
        hr = self._head_rec
        nf[76] = 0 if hr is None else hr[4]
        for k in range(4):
            nf[77 + k] = 0.0 if hr is None else hr[k]
        nf[81] = f81
        nf[82] = f82
        nf[83] = f83
        for k in sorted(nf):
            self._s_sum.add_point(end + _TD(seconds=k), nf[k])
        self._a.log("CAT300_OBS_END ev_adds=%d ev_drop=%d ev_coll=%d "
                    "drv_days=%d decs=%d dw=%d dw_drop=%d bats=%d "
                    "bat_drop=%d neg=%d cashmin=%s cov=%s f_evals=%d "
                    "fblk=%s head=%s atts=%s disp=%s oev=%s"
                    % (self._ev_adds, self._ev_drop,
                       self._ev_coll, len(self._drv),
                       self._decs, len(self._dw), self._dw_drop,
                       len(self._bats), self._bat_drop, self._neg,
                       self._gmin, self._cov, self._fevals,
                       self._fblk, self._head, self._att,
                       self._disp, self._oev))
