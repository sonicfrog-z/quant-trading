# R4 evidence schema — frozen-source reference

The following text is the actual module docstring and relevant constants from the frozen observer. Coordinates in fixed-width series are transport slots, not timestamps of decisions or orders. Preserve original points, detect duplicates/missing slots before decoding; never infer zero for absent data. Anchor = configured start_date, falling back to construction UtcTime; fallback is not independently established for cloud reconstruction. Summary anchor = actual emit UtcTime, not inferred from first surviving point. Date offsets use the final session in census. Validate exact coordinate round-trip against raw JSON, including epoch and time-zone semantics. For missing native tickets, status -1 disambiguates numeric fill sentinel from a real signed -1 fill. Controller and native status differ legitimately if final controller cache is stale; retain and explain discrepancy. F77–80 = cash, pending commitments, required funds, available funds respectively; F76 = outcome code (0 missing). F31 is aggregation, not proof of lossless chronology; OR presence loses multiplicity, retained in F42–61. No claim of cloud retention yet.

## Source docstring (verbatim)

```text
Catalyst 300 R4 observation-only evidence collector (3D-3A-2D-R4).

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

```

## Source constants and status mapping

```python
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


```
