"""Catalyst 300 Phase 2A-2: historical data ingestion and provenance layer.

Strict parser for the DMS monthly returns CSV, a provenance ledger for
historical segments, an explicit splice builder, and the Phase 2A-1
pre-declared proxy acceptance thresholds. Pure Python: no QuantConnect
dependencies, unit-testable outside LEAN.

Parsing contract (DMS returns CSV, /dual-momentum-calculator?data=returns):
- First header field is the literal "Month"; remaining fields are ticker
  column names (73 observed: ALLW..XLU).
- Each data line starts with "YYYY-MM" in strictly chronological order.
- Missing values are empty fields (often consecutive) and MUST be preserved
  as None: never zero, never forward-filled.
- Field count per row must equal the header field count exactly.
- Numeric values are plain decimal total-return fractions, e.g. 0.0123.
- Raw text is preserved alongside parsed values.
"""

__version__ = "1.0.0"

import csv
import io


class SourceClass:
    """Classification of a historical data segment (Phase 2A-1 scheme)."""

    REAL_ETF = "REAL_ETF"
    PREDECESSOR_FUND = "PREDECESSOR_FUND"
    DMS_CONFIRMED_PROXY = "DMS_CONFIRMED_PROXY"
    INDEPENDENT_PROXY = "INDEPENDENT_PROXY"
    SYNTHETIC_LEVERAGED = "SYNTHETIC_LEVERAGED"
    UNAVAILABLE = "UNAVAILABLE"


class ParseError(Exception):
    """Raised on any violation of the parsing or splice contract."""


def parse_month(text):
    """Validate and return a 'YYYY-MM' month label."""
    if not isinstance(text, str):
        raise ParseError("month must be a string, got %r" % (text,))
    t = text.strip()
    if not (len(t) == 7 and t[4] == "-" and t[:4].isdigit()
            and t[5:7].isdigit() and 1 <= int(t[5:7]) <= 12):
        raise ParseError("invalid month label %r" % (text,))
    return t


def month_index(month):
    """Sortable integer key for a 'YYYY-MM' label."""
    return int(month[:4]) * 12 + int(month[5:7])


def next_month(month):
    """The month label immediately after the given one."""
    y, m = int(month[:4]), int(month[5:7])
    if m == 12:
        return "%04d-01" % (y + 1)
    return "%04d-%02d" % (y, m + 1)


def max_drawdown(returns):
    """Max drawdown fraction of a return sequence (negative or zero)."""
    nav, peak, dd = 1.0, 1.0, 0.0
    for r in returns:
        nav *= 1.0 + r
        if nav > peak:
            peak = nav
        d = nav / peak - 1.0
        if d < dd:
            dd = d
    return dd


class ProvenanceRecord:
    """One contiguous segment of one Catalyst asset's reconstructed history."""

    __slots__ = ("asset", "actual_source", "source_class", "start", "end",
                 "frequency", "provider", "price_basis", "total_return",
                 "fees_financing", "methodology_version", "confidence",
                 "references", "limitations")

    def __init__(self, asset, actual_source, source_class, start, end,
                 frequency="M", provider="", price_basis="",
                 total_return="", fees_financing="", methodology_version="",
                 confidence="", references=(), limitations=""):
        self.asset = asset
        self.actual_source = actual_source
        self.source_class = source_class
        self.start = parse_month(start)
        self.end = parse_month(end)
        self.frequency = frequency
        self.provider = provider
        self.price_basis = price_basis
        self.total_return = total_return
        self.fees_financing = fees_financing
        self.methodology_version = methodology_version
        self.confidence = confidence
        self.references = tuple(references)
        self.limitations = limitations

    def contains(self, month):
        return self.start <= month <= self.end

    def describe(self):
        return "%s|%s|%s|%s..%s|%s|%s" % (
            self.asset, self.actual_source, self.source_class,
            self.start, self.end, self.provider, self.confidence)


class ProvenanceLedger:
    """Date-specific source map. Transitions must be explicit."""

    def __init__(self):
        self._records = []

    def add(self, record):
        if not isinstance(record, ProvenanceRecord):
            raise ParseError("ledger accepts ProvenanceRecord only")
        self._records.append(record)
        return self

    def segments(self, asset):
        return sorted((r for r in self._records if r.asset == asset),
                      key=lambda r: r.start)

    def segments_for(self, asset, month):
        return [r for r in self.segments(asset) if r.contains(month)]

    def transitions(self, asset):
        recs = self.segments(asset)
        return [(recs[i].end, recs[i].source_class, recs[i + 1].source_class)
                for i in range(len(recs) - 1)]

    def coverage_report(self, asset):
        recs = self.segments(asset)
        gaps, overlaps = [], []
        for i in range(len(recs) - 1):
            nxt = next_month(recs[i].end)
            if recs[i + 1].start > nxt:
                gaps.append((recs[i].end, recs[i + 1].start))
            elif recs[i + 1].start < nxt:
                overlaps.append((recs[i + 1].start, recs[i].end))
        return {"segments": len(recs), "gaps": gaps, "overlaps": overlaps}

    def validate_coverage(self, asset, start, end):
        """Raise if any month in [start, end] is uncovered or ambiguous."""
        month, last = parse_month(start), parse_month(end)
        while month <= last:
            hits = self.segments_for(asset, month)
            if not hits:
                raise ParseError("uncovered month %s for asset %s"
                                 % (month, asset))
            if len(hits) > 1:
                raise ParseError("ambiguous month %s for asset %s: %d segments"
                                 % (month, asset, len(hits)))
            month = next_month(month)


class DmsReturnsDataset:
    """Parsed DMS monthly returns. Missing values stay None, never zero."""

    def __init__(self, columns, months, raw_rows):
        self.columns = list(columns)
        self.months = list(months)
        self._raw = raw_rows
        self._index = {c: i for i, c in enumerate(self.columns)}
        self._cache = [dict() for _ in range(len(self.months))]

    def column_index(self, column):
        if column not in self._index:
            raise ParseError("unknown column %r (%d columns known)"
                             % (column, len(self.columns)))
        return self._index[column]

    def _month_row(self, month):
        try:
            return self.months.index(month)
        except ValueError:
            raise ParseError("month %s not in dataset" % (month,))

    def raw(self, column, month):
        """Raw stripped text, or None for a blank cell."""
        return self._raw[self._month_row(month)][self.column_index(column)]

    def value(self, column, month):
        """Parsed float or None. Malformed or non-finite text raises."""
        i, j = self._month_row(month), self.column_index(column)
        if j in self._cache[i]:
            return self._cache[i][j]
        text = self._raw[i][j]
        out = None
        if text is not None:
            try:
                out = float(text)
            except ValueError:
                raise ParseError("malformed value %r for %s %s"
                                 % (text, column, month))
            if out != out or out in (float("inf"), float("-inf")):
                raise ParseError("non-finite value %r for %s %s"
                                 % (text, column, month))
        self._cache[i][j] = out
        return out

    def series(self, column):
        """All months as (month, value_or_None) in file order."""
        return [(m, self.value(column, m)) for m in self.months]

    def valid_series(self, column):
        return [(m, v) for m, v in self.series(column) if v is not None]

    def first_valid(self, column):
        for m, v in self.series(column):
            if v is not None:
                return m
        return None

    def n_valid(self, column):
        return sum(1 for _, v in self.series(column) if v is not None)


class DmsReturnsParser:
    """Strict parser for the DMS returns CSV contract."""

    HEADER_MONTH = "Month"

    def parse(self, text):
        if not isinstance(text, str):
            raise ParseError("input must be text, got %r" % type(text))
        reader = csv.reader(io.StringIO(text))
        try:
            header = next(reader)
        except StopIteration:
            raise ParseError("empty input: no header row")
        if not header or header[0].strip() != self.HEADER_MONTH:
            raise ParseError("header must start with %r, got %r"
                             % (self.HEADER_MONTH, header[:1]))
        columns = [c.strip() for c in header[1:]]
        if not columns:
            raise ParseError("no value columns in header")
        seen = set()
        for c in columns:
            if c in seen:
                raise ParseError("duplicate column %r" % c)
            seen.add(c)
        n_fields = len(header)
        months, raw_rows, prev = [], [], None
        for lineno, row in enumerate(reader, start=2):
            if not row or all(v.strip() == "" for v in row):
                continue
            if len(row) != n_fields:
                raise ParseError("line %d: expected %d fields, got %d"
                                 % (lineno, n_fields, len(row)))
            month = parse_month(row[0])
            if prev is not None and month_index(month) <= month_index(prev):
                if month == prev:
                    raise ParseError("duplicate month %s at line %d"
                                     % (month, lineno))
                raise ParseError("non-chronological month %s after %s "
                                 "at line %d" % (month, prev, lineno))
            prev = month
            months.append(month)
            raw_rows.append(
                [None if v.strip() == "" else v.strip() for v in row[1:]])
        if not months:
            raise ParseError("no data rows")
        return DmsReturnsDataset(columns, months, raw_rows)


class HistoricalSpliceBuilder:
    """Builds an asset series from explicit segments. No silent splicing."""

    def __init__(self, ledger, asset):
        self.ledger = ledger
        self.asset = asset
        self._segments = []  # (ProvenanceRecord, {month: value})

    def add_segment(self, record, values):
        if record.asset != self.asset:
            raise ParseError("record asset %s != builder asset %s"
                             % (record.asset, self.asset))
        if record.source_class == SourceClass.UNAVAILABLE:
            raise ParseError("cannot add an UNAVAILABLE segment to a splice")
        for m in values:
            if not record.contains(m):
                raise ParseError("value month %s outside segment %s..%s"
                                 % (m, record.start, record.end))
        self._segments.append((record, dict(values)))
        return self

    def build(self, start, end, allow_missing=False):
        self.ledger.validate_coverage(self.asset, start, end)
        out = []
        month, last = parse_month(start), parse_month(end)
        while month <= last:
            hits = [(r, vals) for r, vals in self._segments
                    if r.contains(month)]
            if len(hits) > 1:
                raise ParseError("ambiguous month %s for %s"
                                 % (month, self.asset))
            if not hits:
                if not allow_missing:
                    raise ParseError("missing month %s for %s"
                                     % (month, self.asset))
                out.append((month, None))
            else:
                record, vals = hits[0]
                if month not in vals and not allow_missing:
                    raise ParseError("segment %s has no value for %s"
                                     % (record.actual_source, month))
                out.append((month, vals.get(month)))
            month = next_month(month)
        return out


class ProxyValidator:
    """Phase 2A-1 pre-declared acceptance thresholds. Not tunable per call.

    replication_class=True applies the weaker hedge-fund-replication
    thresholds (DBMF/AVOLX class); the default applies the high-fidelity
    class. Thresholds are class constants on purpose.
    """

    CORR_HIGH = 0.95
    CORR_REPLICATION = 0.85
    TE_BP_HIGH = 25.0
    TE_BP_REPLICATION = 60.0
    RMS_FACTOR = 2.0
    VOL_RATIO_MIN, VOL_RATIO_MAX = 0.90, 1.10
    MAXDD_DIFF_PP = 5.0
    CRISIS_MONTH_DIFF = 0.02

    def __init__(self, replication_class=False):
        self.replication_class = replication_class
        self.corr_min = (self.CORR_REPLICATION if replication_class
                         else self.CORR_HIGH)
        self.te_bp_max = (self.TE_BP_REPLICATION if replication_class
                          else self.TE_BP_HIGH)

    def validate(self, proxy, target):
        """proxy/target: aligned [(month, value)] with no missing values.

        Returns (passed, failure_reasons, metrics_dict).
        """
        if [m for m, _ in proxy] != [m for m, _ in target]:
            raise ParseError("misaligned month series")
        p = [v for _, v in proxy]
        t = [v for _, v in target]
        if len(p) < 2 or any(v is None for v in p + t):
            raise ParseError("need >=2 aligned non-null values")
        n = len(p)
        mp, mt = sum(p) / n, sum(t) / n
        cov = sum((p[i] - mp) * (t[i] - mt) for i in range(n))
        vp = sum((x - mp) ** 2 for x in p)
        vt = sum((x - mt) ** 2 for x in t)
        corr = (cov / ((vp * vt) ** 0.5) if vp > 0 and vt > 0
                else (1.0 if vp == vt == 0 else 0.0))
        te_bp = (mp - mt) * 1e4
        rms_bp = (sum((p[i] - t[i]) ** 2 for i in range(n)) / n) ** 0.5 * 1e4
        sd_p, sd_t = (vp / n) ** 0.5, (vt / n) ** 0.5
        vol_ratio = sd_p / sd_t if sd_t > 0 else float("inf")
        dd_p, dd_t = max_drawdown(p), max_drawdown(t)
        reasons = []
        if corr < self.corr_min:
            reasons.append("corr %.4f < %.2f" % (corr, self.corr_min))
        if abs(te_bp) > self.te_bp_max:
            reasons.append("te %.1fbp > %.0f" % (te_bp, self.te_bp_max))
        if rms_bp > self.te_bp_max * self.RMS_FACTOR:
            reasons.append("rms %.1fbp > %.0f"
                           % (rms_bp, self.te_bp_max * self.RMS_FACTOR))
        if not (self.VOL_RATIO_MIN <= vol_ratio <= self.VOL_RATIO_MAX):
            reasons.append("vol_ratio %.3f outside [%.2f, %.2f]"
                           % (vol_ratio, self.VOL_RATIO_MIN,
                              self.VOL_RATIO_MAX))
        if abs(dd_p - dd_t) > self.MAXDD_DIFF_PP:
            reasons.append("maxdd diff %.2fpp > %.1f"
                           % (abs(dd_p - dd_t), self.MAXDD_DIFF_PP))
        metrics = {"corr": corr, "te_bp": te_bp, "rms_bp": rms_bp,
                   "vol_ratio": vol_ratio, "maxdd_proxy": dd_p,
                   "maxdd_target": dd_t}
        return (not reasons), reasons, metrics

    def crisis_check(self, proxy, target):
        """Sign agreement and |diff| <= CRISIS_MONTH_DIFF per month."""
        bad = []
        for (m, pv), (_, tv) in zip(proxy, target):
            if pv * tv < 0 or abs(pv - tv) > self.CRISIS_MONTH_DIFF:
                bad.append("%s:%+.4f/%+.4f" % (m, pv, tv))
        return (not bad), bad
