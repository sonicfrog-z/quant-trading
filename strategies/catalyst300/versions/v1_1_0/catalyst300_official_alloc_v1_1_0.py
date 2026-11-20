"""Catalyst 300 official DMS allocation reference (validation-only).

User-supplied official DMS Catalyst 300 monthly allocation history,
May 2003 - February 2023 (238 displayed monthly rows) plus the 41
canonical rows 2023-03..2026-07 previously supplied and reconciled in
Phase 1C (recovered from the R-P1D CAT300_RECON_A log and the banked
phase1c/phase1d recon evidence). Compressed range format:

  START..END | TICKER=WEIGHT;TICKER=WEIGHT     (ranges inclusive)
  YYYY-MM | TICKER=WEIGHT                      (single month)

Weights are percentages at the official one-decimal display precision;
sums of 99.9 or 100.1 are source rounding - never normalized. Rows are
the official DISPLAYED monthly holdings (drift included), not
necessarily fresh target allocations. The bold metadata below preserves
the original site highlights and is stored separately.

VALIDATION DATA ONLY - never an input to the trading engine or to
historical signal generation (official rows are compared against the
independently generated strategy output, never fed into it).
"""

__version__ = "1.0.0"

_OFF_PRE = """
2003-05 | QQQ=100
2003-06..2003-10 | TQQQ=100
2003-11..2004-07 | XLE=100
2004-08 | DBMF=33.3;PDBC=33.3;SGOL=33.3
2004-09 | CAOS=50;DBMF=16.7;PDBC=16.7;SGOL=16.7
2004-10 | CAOS=49.2;DBMF=16.4;PDBC=17.9;SGOL=16.5
2004-11..2005-04 | XLE=100
2005-05 | DBMF=33.3;PDBC=33.3;SGOL=33.3
2005-06 | XLE=50;TQQQ=50
2005-07 | XLE=50;QQQ=50
2005-08 | XLE=49.9;QQQ=50.1
2005-09 | XLE=51.8;TQQQ=48.2
2005-10..2005-11 | XLE=100
2005-12..2006-02 | XLE=50;TQQQ=50
2006-03..2006-05 | XLE=100
2006-06 | XLE=50;QQQ=50
2006-07 | XLE=100
2006-08 | CAOS=50;DBMF=16.7;PDBC=16.7;SGOL=16.7
2006-09 | XLE=50;QQQ=50
2006-10 | XLE=47.9;QQQ=52.1
2006-11 | XLE=47.8;TQQQ=52.2
2006-12 | XLE=50;TQQQ=50
2007-01..2007-05 | XLE=100
2007-06..2007-08 | XLE=50;TQQQ=50
2007-09 | TQQQ=100
2007-10 | XLE=50;TQQQ=50
2007-11 | XLE=100
2007-12 | DBMF=33.3;PDBC=33.3;SGOL=33.3
2008-01 | DBMF=32.1;PDBC=33.9;SGOL=33.9
2008-02 | CAOS=50;DBMF=16.7;PDBC=16.7;SGOL=16.7
2008-03 | DBMF=33.3;PDBC=33.3;SGOL=33.3
2008-04 | CAOS=50;DBMF=16.7;PDBC=16.7;SGOL=16.7
2008-05 | DBMF=33.3;PDBC=33.3;SGOL=33.3
2008-06 | XLE=100
2008-07 | DBMF=33.3;PDBC=33.3;SGOL=33.3
2008-08 | CAOS=50;DBMF=16.7;PDBC=16.7;SGOL=16.7
2008-09..2009-05 | CAOS=100
2009-06..2009-12 | TQQQ=100
2010-01 | XLE=100
2010-02 | QQQ=100
2010-03..2010-04 | TQQQ=100
2010-05 | XLE=100
2010-06..2010-09 | CAOS=100
2010-10..2011-02 | TQQQ=100
2011-03..2011-05 | XLE=100
2011-06 | TQQQ=100
2011-07 | XLE=50;TQQQ=50
2011-08 | CAOS=50;DBMF=16.7;PDBC=16.7;SGOL=16.7
2011-09..2011-12 | CAOS=100
2012-01..2012-03 | TQQQ=100
2012-04..2012-05 | XLE=100
2012-06 | CAOS=100
2012-07..2012-09 | TQQQ=100
2012-10..2012-12 | XLE=100
2013-01 | XLE=50;QQQ=50
2013-02..2013-04 | XLE=100
2013-05 | XLE=50;TQQQ=50
2013-06..2014-05 | TQQQ=100
2014-06..2015-08 | QQQ=100
2015-09..2015-10 | CAOS=100
2015-11..2015-12 | QQQ=100
2016-01..2016-03 | CAOS=100
2016-04..2018-02 | QQQ=100
2018-03 | XLE=100
2018-04 | QQQ=100
2018-05 | XLE=100
2018-06 | XLE=50;QQQ=50
2018-07 | XLE=100
2018-08..2018-09 | QQQ=100
2018-10 | XLE=50;QQQ=50
2018-11..2019-02 | CAOS=100
2019-03 | QQQ=100
2019-04..2019-05 | TQQQ=100
2019-06..2020-02 | QQQ=100
2020-03..2020-05 | CAOS=100
2020-06..2021-01 | TQQQ=100
2021-02..2021-06 | XLE=100
2021-07 | XLE=50;QQQ=50
2021-08 | XLE=47.1;QQQ=52.9
2021-09 | XLE=45.6;QQQ=54.4
2021-10..2022-01 | XLE=100
2022-02 | CAOS=50;DBMF=16.7;PDBC=16.7;SGOL=16.7
2022-03 | DBMF=33.3;PDBC=33.3;SGOL=33.3
2022-04 | DBMF=33.7;PDBC=34.3;SGOL=31.9
2022-05 | DBMF=35.6;PDBC=34.6;SGOL=29.8
2022-06 | CAOS=50;DBMF=16.7;PDBC=16.7;SGOL=16.7
2022-07 | CAOS=48.2;DBMF=18.2;PDBC=16.3;SGOL=17.3
2022-08 | CAOS=50.6;DBMF=17.2;PDBC=15.6;SGOL=16.6
2022-09 | CAOS=50.2;DBMF=17.9;PDBC=15.6;SGOL=16.3
2022-10 | CAOS=48.3;DBMF=19.9;PDBC=15.2;SGOL=16.6
2022-11 | CAOS=49.5;DBMF=19.4;PDBC=15.4;SGOL=15.7
2022-12 | XLE=50;QQQ=50
2023-01 | DBMF=33.3;PDBC=33.3;SGOL=33.3
2023-02 | XLE=50;TQQQ=50
"""

# 2023-03..2026-07 canonical official rows (41). Targets at reset
# events; displayed one-decimal values (33.3/16.7) reconstructed from
# the R-P1D CAT300_RECON_A log (which prints integer-rounded targets)
# and the banked phase1c/phase1d recon evidence.
_OFF_POST = """
2023-03..2023-04 | XLE=100
2023-05..2023-07 | TQQQ=50;XLE=50
2023-08..2023-10 | XLE=100
2023-11 | DBMF=33.3;PDBC=33.3;SGOL=33.3
2023-12..2024-02 | TQQQ=50;XLE=50
2024-03..2024-05 | XLE=100
2024-06..2024-10 | QQQ=50;XLE=50
2024-11..2025-03 | XLE=100
2025-04 | DBMF=33.3;PDBC=33.3;SGOL=33.3
2025-05 | CAOS=50;DBMF=16.7;PDBC=16.7;SGOL=16.7
2025-06..2025-07 | TQQQ=50;XLE=50
2025-08..2025-10 | XLE=100
2025-11..2026-01 | QQQ=50;XLE=50
2026-02..2026-03 | XLE=100
2026-04 | DBMF=33.3;PDBC=33.3;SGOL=33.3
2026-05..2026-06 | XLE=100
2026-07 | QQQ=50;XLE=50
"""

# Original site bold highlights, 2003-2023 (preserved separately;
# indicative of trading/rebalancing events, not order records).
_BOLD = """
2003: 06=TQQQ, 11=XLE
2004: 08=DBMF+PDBC+SGOL, 09=CAOS+DBMF+PDBC+SGOL, 11=XLE
2005: 05=DBMF+PDBC+SGOL, 06=XLE+TQQQ, 07=XLE+QQQ, 09=TQQQ, 10=XLE, 12=XLE+TQQQ
2006: 01=XLE+TQQQ, 02=XLE+TQQQ, 03=XLE, 06=XLE+QQQ, 07=XLE, 08=CAOS+DBMF+PDBC+SGOL, 09=XLE+QQQ, 11=TQQQ, 12=XLE+TQQQ
2007: 01=XLE, 06=XLE+TQQQ, 08=XLE+TQQQ, 09=TQQQ, 10=XLE+TQQQ, 11=XLE, 12=DBMF+PDBC+SGOL
2008: 02=CAOS+DBMF+PDBC+SGOL, 03=DBMF+PDBC+SGOL, 04=CAOS+DBMF+PDBC+SGOL, 05=DBMF+PDBC+SGOL, 06=XLE, 07=DBMF+PDBC+SGOL, 08=CAOS+DBMF+PDBC+SGOL, 09=CAOS
2009: 06=TQQQ
2010: 01=XLE, 02=QQQ, 03=TQQQ, 05=XLE, 06=CAOS, 10=TQQQ
2011: 03=XLE, 06=TQQQ, 07=XLE+TQQQ, 08=CAOS+DBMF+PDBC+SGOL, 09=CAOS
2012: 01=TQQQ, 04=XLE, 06=CAOS, 07=TQQQ, 10=XLE
2013: 01=XLE+QQQ, 02=XLE, 05=XLE+TQQQ, 06=TQQQ
2014: 06=QQQ
2015: 09=CAOS, 11=QQQ
2016: 01=CAOS, 04=QQQ
2018: 03=XLE, 04=QQQ, 05=XLE, 06=XLE+QQQ, 07=XLE, 08=QQQ, 10=XLE+QQQ, 11=CAOS
2019: 03=QQQ, 04=TQQQ, 06=QQQ
2020: 03=CAOS, 06=TQQQ
2021: 02=XLE, 07=XLE+QQQ, 10=XLE
2022: 02=CAOS+DBMF+PDBC+SGOL, 03=DBMF+PDBC+SGOL, 06=CAOS+DBMF+PDBC+SGOL, 12=XLE+QQQ
2023: 01=DBMF+PDBC+SGOL, 02=XLE+TQQQ
"""

# Official DMS strategy monthly returns for the 9 months with official
# return data available on this platform (2025-11..2026-07, Phase 1D).
_OFF_RET9 = {
    202511: 0.0052, 202512: -0.0048, 202601: 0.0785, 202602: 0.0952,
    202603: 0.1026, 202604: 0.0220, 202605: -0.0570, 202606: -0.0498,
    202607: 0.0276,
}

# Banked official displayed drifted weights, 2023+ (sparse; L3 use).
_OFF_DRIFT23 = {
    202410: {"QQQ": 46.8, "XLE": 53.2},
    202512: {"QQQ": 51.0, "XLE": 49.0},
    202601: {"QQQ": 48.9, "XLE": 51.1},
}

# FRED T5YIE month-end tail: last non-empty observation on/before each
# calendar month-end, percent units. Source: fred.stlouisfed.org
# fredgraph.csv?id=T5YIE (cosd/coed slices), fetched 2026-11-17.
# Validation harness only (catalyst300_p2a3b._seed merge); the in-probe
# FRED history clips at sim start 2023-03-03, so post-2023 values must
# be supplied out-of-band. Key = YYYYMMDD of the observation date.
_T5_TAIL = {
    "20230131": 2.27, "20230228": 2.58, "20230331": 2.40,
    "20230428": 2.20, "20230531": 2.07, "20230630": 2.18,
    "20230731": 2.27, "20230831": 2.15, "20230929": 2.22,
    "20231031": 2.40, "20231130": 2.15, "20231229": 2.12,
    "20240131": 2.24, "20240229": 2.40, "20240328": 2.38,
    "20240430": 2.43, "20240531": 2.34, "20240628": 2.24,
    "20240731": 2.13, "20240830": 2.01, "20240930": 2.07,
    "20241031": 2.38, "20241129": 2.33, "20241231": 2.38,
    "20250131": 2.54, "20250228": 2.58, "20250331": 2.61,
    "20250430": 2.29, "20250530": 2.39, "20250630": 2.31,
    "20250731": 2.46, "20250829": 2.47, "20250930": 2.42,
    "20251031": 2.40, "20251128": 2.29, "20251231": 2.26,
    "20260130": 2.53, "20260227": 2.40, "20260331": 2.54,
    "20260430": 2.67, "20260529": 2.52, "20260630": 2.26,
    "20260731": 2.26, "20260831": 2.31, "20260930": 2.36,
}


def _ym(text):
    return int(text[:4] + text[5:7])


def _expand(text):
    from catalyst300_p2a2 import _ym_range
    out = {}
    for line in text.strip().splitlines():
        line = line.strip()
        if not line:
            continue
        rng, body = [p.strip() for p in line.split("|", 1)]
        if ".." in rng:
            a, b = rng.split("..", 1)
            months = list(_ym_range(_ym(a), _ym(b)))
        else:
            months = [_ym(rng)]
        weights = {}
        for part in body.split(";"):
            ticker, value = part.split("=")
            weights[ticker.strip()] = float(value)
        for m in months:
            if m in out:
                raise ValueError("duplicate month %d" % m)
            out[m] = weights
    return out


def load():
    """Returns (pre2003 dict, post2023 dict, bold_lines list)."""
    pre = _expand(_OFF_PRE)
    post = _expand(_OFF_POST)
    bold = [ln.strip() for ln in _BOLD.strip().splitlines()]
    return pre, post, bold


def combined():
    pre, post, bold = load()
    both = dict(pre)
    both.update(post)
    return both, bold
