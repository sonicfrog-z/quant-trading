"""Unit tests for catalyst300_history (Phase 2A-2 ingestion layer).

Runs inside a LEAN probe backtest; summary() emits compact log lines.
Covers the DMS CSV parsing contract, including consecutive blank cells,
quoted fields, duplicate/out-of-order dates, column-count changes, and
missing-value preservation, plus the provenance ledger, splice builder,
and the pre-declared proxy acceptance thresholds.
"""

__version__ = "1.0.0"

import catalyst300_history as hist


def _expect_parse_error(text, why):
    try:
        hist.DmsReturnsParser().parse(text)
    except hist.ParseError:
        return True, ""
    return False, "expected ParseError (%s)" % why


def _expect_error(fn, why):
    try:
        fn()
    except hist.ParseError:
        return True, ""
    return False, "expected ParseError (%s)" % why


TESTS = []


def _test(name):
    def deco(fn):
        TESTS.append((name, fn))
        return fn
    return deco


@_test("header_rejects_non_month_first_field")
def _t01():
    return _expect_parse_error("A,B\n2008-01,0.01\n", "bad header")


@_test("header_rejects_duplicate_columns")
def _t02():
    return _expect_parse_error("Month,A,A\n2008-01,0.01,0.02\n", "dup col")


@_test("header_rejects_no_value_columns")
def _t03():
    return _expect_parse_error("Month\n2008-01\n", "no columns")


@_test("consecutive_blank_cells_preserved_as_none")
def _t04():
    ds = hist.DmsReturnsParser().parse(
        "Month,A,B,C\n2008-01,0.01,,\n2008-02,,0.02,\n")
    if ds.value("A", "2008-01") != 0.01:
        return False, "A 2008-01"
    if ds.value("B", "2008-01") is not None:
        return False, "B 2008-01 not None"
    if ds.value("C", "2008-01") is not None:
        return False, "C 2008-01 not None"
    if ds.value("A", "2008-02") is not None:
        return False, "A 2008-02 not None"
    if ds.value("B", "2008-02") != 0.02:
        return False, "B 2008-02"
    if ds.n_valid("C") != 0:
        return False, "C n_valid != 0"
    if ds.first_valid("B") != "2008-02":
        return False, "B first_valid"
    return True, ""


@_test("missing_is_none_not_zero")
def _t05():
    ds = hist.DmsReturnsParser().parse("Month,A\n2008-01,\n")
    if ds.value("A", "2008-01") is not None:
        return False, "blank became non-None"
    return True, ""


@_test("quoted_numeric_field_parses")
def _t06():
    ds = hist.DmsReturnsParser().parse('Month,A,B\n2008-01,0.01,"0.02"\n')
    if ds.value("B", "2008-01") != 0.02:
        return False, "quoted value"
    return True, ""


@_test("quoted_field_with_comma_is_single_field")
def _t07():
    ds = hist.DmsReturnsParser().parse(
        'Month,A,B\n2008-01,"0.01,0.02",0.03\n')
    if ds.raw("A", "2008-01") != "0.01,0.02":
        return False, "quoted comma field not single"
    return _expect_error(lambda: ds.value("A", "2008-01"), "malformed")


@_test("duplicate_month_rejected")
def _t08():
    return _expect_parse_error(
        "Month,A\n2008-01,0.01\n2008-01,0.02\n", "dup month")


@_test("non_chronological_rejected")
def _t09():
    return _expect_parse_error(
        "Month,A\n2008-02,0.01\n2008-01,0.02\n", "order")


@_test("invalid_month_label_rejected")
def _t10():
    return _expect_parse_error("Month,A\n2008-13,0.01\n", "bad month")


@_test("column_count_change_rejected")
def _t11():
    return _expect_parse_error(
        "Month,A,B\n2008-01,0.01,0.02\n2008-02,0.01\n", "field count")


@_test("malformed_number_raises_at_value")
def _t12():
    ds = hist.DmsReturnsParser().parse("Month,A\n2008-01,abc\n")
    return _expect_error(lambda: ds.value("A", "2008-01"), "malformed")


@_test("trailing_blank_line_ignored")
def _t13():
    ds = hist.DmsReturnsParser().parse("Month,A\n2008-01,0.01\n\n")
    if ds.n_valid("A") != 1 or len(ds.months) != 1:
        return False, "n_valid/months"
    return True, ""


@_test("raw_preserved_alongside_parsed")
def _t14():
    ds = hist.DmsReturnsParser().parse("Month,A\n2008-01,0.01000\n")
    if ds.raw("A", "2008-01") != "0.01000":
        return False, "raw"
    if ds.value("A", "2008-01") != 0.01:
        return False, "parsed"
    if ds.raw("A", "2008-01") != "0.01000":
        return False, "raw mutated by value()"
    return True, ""


@_test("unknown_column_raises")
def _t15():
    ds = hist.DmsReturnsParser().parse("Month,A\n2008-01,0.01\n")
    return _expect_error(lambda: ds.value("Z", "2008-01"), "unknown col")


def _ledger():
    led = hist.ProvenanceLedger()
    led.add(hist.ProvenanceRecord("CAOS", "IEF",
                                  hist.SourceClass.DMS_CONFIRMED_PROXY,
                                  "2003-05", "2013-08"))
    led.add(hist.ProvenanceRecord("CAOS", "AVOLX",
                                  hist.SourceClass.PREDECESSOR_FUND,
                                  "2013-09", "2023-02"))
    led.add(hist.ProvenanceRecord("CAOS", "CAOS",
                                  hist.SourceClass.REAL_ETF,
                                  "2023-03", "2026-08"))
    return led


@_test("ledger_gap_detected")
def _t16():
    led = hist.ProvenanceLedger()
    led.add(hist.ProvenanceRecord("X", "a", hist.SourceClass.REAL_ETF,
                                  "2003-05", "2004-12"))
    led.add(hist.ProvenanceRecord("X", "b", hist.SourceClass.REAL_ETF,
                                  "2005-02", "2006-08"))
    rep = led.coverage_report("X")
    if len(rep["gaps"]) != 1:
        return False, "expected 1 gap"
    return _expect_error(
        lambda: led.validate_coverage("X", "2003-05", "2006-08"), "gap")


@_test("ledger_overlap_ambiguous")
def _t17():
    led = hist.ProvenanceLedger()
    led.add(hist.ProvenanceRecord("X", "a", hist.SourceClass.REAL_ETF,
                                  "2003-05", "2004-01"))
    led.add(hist.ProvenanceRecord("X", "b", hist.SourceClass.REAL_ETF,
                                  "2003-09", "2004-08"))
    rep = led.coverage_report("X")
    if len(rep["overlaps"]) != 1:
        return False, "expected 1 overlap"
    return _expect_error(
        lambda: led.validate_coverage("X", "2003-05", "2004-08"),
        "ambiguity")


@_test("ledger_transitions_listed")
def _t18():
    tr = _ledger().transitions("CAOS")
    if len(tr) != 2:
        return False, "expected 2 transitions, got %d" % len(tr)
    if (tr[0][0] != "2013-08"
            or tr[0][1] != hist.SourceClass.DMS_CONFIRMED_PROXY
            or tr[0][2] != hist.SourceClass.PREDECESSOR_FUND):
        return False, "first transition %r" % (tr[0],)
    return True, ""


@_test("splice_build_with_explicit_transitions")
def _t19():
    b = hist.HistoricalSpliceBuilder(_ledger(), "CAOS")
    b.add_segment(hist.ProvenanceRecord(
        "CAOS", "IEF", hist.SourceClass.DMS_CONFIRMED_PROXY,
        "2003-05", "2013-08"),
        {"2003-05": 0.01, "2013-08": 0.02})
    b.add_segment(hist.ProvenanceRecord(
        "CAOS", "AVOLX", hist.SourceClass.PREDECESSOR_FUND,
        "2013-09", "2023-02"),
        {"2013-09": 0.03})
    out = b.build("2013-08", "2013-09")
    if out != [("2013-08", 0.02), ("2013-09", 0.03)]:
        return False, "transition %r" % (out,)
    return True, ""


@_test("splice_missing_segment_raises")
def _t20():
    b = hist.HistoricalSpliceBuilder(_ledger(), "CAOS")
    return _expect_error(lambda: b.build("2003-05", "2003-05"), "no segment")


@_test("splice_value_outside_segment_raises")
def _t21():
    b = hist.HistoricalSpliceBuilder(_ledger(), "CAOS")
    return _expect_error(
        lambda: b.add_segment(hist.ProvenanceRecord(
            "CAOS", "IEF", hist.SourceClass.DMS_CONFIRMED_PROXY,
            "2003-05", "2013-08"), {"2013-09": 0.5}), "outside segment")


@_test("splice_unavailable_segment_rejected")
def _t22():
    b = hist.HistoricalSpliceBuilder(_ledger(), "CAOS")
    return _expect_error(
        lambda: b.add_segment(hist.ProvenanceRecord(
            "CAOS", "missing", hist.SourceClass.UNAVAILABLE,
            "2003-05", "2003-05"), {}), "unavailable")


def _series(seed):
    return [("2008-%02d" % i, 0.01 * (-1) ** i) for i in range(1, 13)]


@_test("validator_passes_identical_series")
def _t23():
    s = _series(0)
    ok, reasons, _ = hist.ProxyValidator().validate(s, s)
    if not ok:
        return False, ",".join(reasons)
    return True, ""


@_test("validator_rejects_large_bias")
def _t24():
    t = _series(0)
    p = [(m, x + 0.01) for m, x in t]
    ok, _, _ = hist.ProxyValidator().validate(p, t)
    if ok:
        return False, "biased proxy passed"
    return True, ""


@_test("validator_rejects_vol_ratio_mismatch")
def _t25():
    t = _series(0)
    p = [(m, 2.0 * x) for m, x in t]
    ok, reasons, _ = hist.ProxyValidator().validate(p, t)
    if ok:
        return False, "2x proxy passed"
    if not any(r.startswith("vol_ratio") for r in reasons):
        return False, "vol_ratio not flagged: %r" % (reasons,)
    return True, ""


@_test("validator_replication_class_thresholds_differ")
def _t26():
    t = _series(0)
    p = [(m, x + 0.005) for m, x in t]
    strict_ok, _, _ = hist.ProxyValidator().validate(p, t)
    rep_ok, _, _ = hist.ProxyValidator(True).validate(p, t)
    if strict_ok or not rep_ok:
        return False, "strict=%s rep=%s" % (strict_ok, rep_ok)
    return True, ""


@_test("crisis_check_detects_disagreement")
def _t27():
    t = _series(0)
    p = [(m, -x) for m, x in t]
    ok, bad = hist.ProxyValidator().crisis_check(p, t)
    if ok or not bad:
        return False, "sign-flipped series passed"
    return True, ""


def run_all():
    results = []
    for name, fn in TESTS:
        try:
            ok, detail = fn()
        except Exception as exc:
            ok, detail = False, "exception: %s" % exc
        results.append((name, ok, detail))
    return results


def summary():
    results = run_all()
    passed = sum(1 for _, ok, _ in results if ok)
    lines = ["P2A2_TESTS %d/%d passed" % (passed, len(results))]
    lines.append("P2A2_TESTNAMES " + "|".join(n for n, _, _ in results))
    for name, ok, detail in results:
        if not ok:
            lines.append("P2A2_TESTFAIL %s: %s" % (name, detail))
    return "\n".join(lines)
