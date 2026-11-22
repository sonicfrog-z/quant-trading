"""Catalyst 300 - Phase 2B RQ2B: defensive CAOS proxy robustness.

Preregistered per object-store spec catalyst300/phase2b_rq2b_p0_spec.txt
(2026-11-17), BEFORE any portfolio result. Dispatched from
catalyst300_p2b2a._deferred with p2b2a_phase=rq2b; run param rq2b_phase
in {prov, scen}. Only the defensive return column may change: the engine
consumes the IEF column pre-2013-09 (via _asset_ret's CAOS->IEF routing)
and the DMS CAOS column post-cut, so overrides target IEF for Period A
(200305-201308) and CAOS for Period B (201309-202302). Period C
(202303+) is actual CAOS, never overridden. Signal inputs are the
(v2 2026-11-17 errata E7: the engine's caos_cut is the CAOS column's
first_valid month 197901, so the CAOS->IEF routing never fires; the
engine consumes the CAOS column for ALL months - CAOS equals IEF
exactly pre-2013-09 - and _scen_rets v2 lands the Period-A override
on the CAOS column). Signal inputs are the
chained month-end closes of IWB/QQQ/BIL (+XLE for the breaker) - the
overridden columns are pure allocation legs, so no cross-signal touch
is possible. Eff allocations stay frozen (T5 structural).

Scenarios (S4 protective-put = UNAVAILABLE per prereg: PUTW lists
2015-12, no full-coverage verifiable source; S6 AVOLX = UNAVAILABLE):
S1 cash 200305-201308; S2 SHY 200305-201308; S3 TLT 200305-201308
(ILLUSTRATIVE_STRESS: duration, not convexity); S5 cash 200305-202302
(Period-B conservative bound). Cash per C4: BIL month-end TR where both
month-end closes exist, else DGS3MO PRIOR month-end spot accrual
(1+y)^(1/12)-1 (prior month-end = point-in-time, no in-month look-ahead).
Thresholds: T1 |dCAGR|<=1.00pp; T2 dDD<=3.00pp deeper; T3 dW12<=2.00pp
worse; T4 GFC 200809-200905 cumulative within 5.00pp of S0 AND sign
preserved; T5 allocation invariance. Verdict per preregistered mapping.
"""

from datetime import datetime

from AlgorithmImports import *  # noqa: F401,F403

from catalyst300_p2a2 import _fred_hist, _hist_closes
from catalyst300_p2a3b import _prev, _ym_range
from catalyst300_p2b2a import (_C_HI, _CRISIS, _LO, _act_monthly, _cmp_series,
                               _path, _stats, _wret)

_A_LO, _A_HI = 200305, 201308      # Period A: IEF-for-CAOS backfill era
_B2_LO, _B2_HI = 201309, 202302    # Period B: unverified DMS source
_C2_LO = 202303                    # Period C: actual CAOS
_CUT = 201309                      # engine CAOS->IEF routing cut
_S4W = (200809, 200905)            # preregistered GFC ledger window


def _month_end(cs):
    """{ym: last close in the month} from a daily close Series."""
    me = {}
    for ts, v in cs.items():
        me[ts.year * 100 + ts.month] = float(v)
    return me


def _spot(dgs):
    """{ym: month-end spot yield (decimal)} - last obs per month wins."""
    sp = {}
    for ts, y in dgs.items():
        sp[ts.year * 100 + ts.month] = float(y)
    return sp


def _cash(me_bil, dgs):
    """C4 cash accrual over the full window: BIL month-end TR where both
    month-end closes exist, else DGS3MO PRIOR month-end spot accrual."""
    out, n_dgs, n_bil = {}, 0, 0
    for m in range(_LO, _B2_HI + 1):
        pm = _prev(m)
        if m in me_bil and pm in me_bil:
            out[m] = me_bil[m] / me_bil[pm] - 1.0
            n_bil += 1
        elif pm in dgs:
            out[m] = (1.0 + dgs[pm]) ** (1.0 / 12.0) - 1.0
            n_dgs += 1
    return out, n_dgs, n_bil


def _dgs_acc(dgs):
    """{ym: DGS3MO prior month-end spot accrual} - standalone cash leg."""
    out = {}
    for m in range(_LO, _B2_HI + 1):
        pm = _prev(m)
        if pm in dgs:
            out[m] = (1.0 + dgs[pm]) ** (1.0 / 12.0) - 1.0
    return out


def _scen_rets(rets, ov_ief, ov_caos):
    """Copy rets and override the defensive leg columns. Never mutates
    the stash. v2 fix (2026-11-17, SCEN-v1 no-op errata E7): the Mode B
    engine's caos_cut is the DMS CAOS column's first_valid month
    (197901), so _asset_ret's CAOS->IEF routing never fires and the
    engine consumes the CAOS column for ALL months. The pre-2013-09
    CAOS values equal the IEF values exactly (Phase 2A-2
    eq_through=2013-08), so the Period-A override (all months <=
    201308) must land on the CAOS column to take effect. The IEF write
    is retained for contract documentation; it is never read."""
    sr = {c: dict(d) for c, d in rets.items()}
    sr["IEF"] = dict(rets["IEF"])
    sr["IEF"].update(ov_ief)
    sr["CAOS"] = dict(rets["CAOS"])
    sr["CAOS"].update(ov_caos)
    sr["CAOS"].update(ov_ief)
    return sr


def _ov(series, lo, hi):
    """Override fragment: months in span with a value present."""
    return {m: series[m] for m in _ym_range(lo, hi) if m in series}


def _wdd(navs_by_m, s, e):
    """Running-peak max DD within s..e, peak anchored at navs[prev(s)]
    (P3G_CRZD convention)."""
    pk = navs_by_m[_prev(s)]
    dd = 0.0
    for m in _ym_range(s, e):
        v = navs_by_m.get(m)
        if v is None:
            continue
        if v > pk:
            pk = v
        d = 1.0 - v / pk
        if d > dd:
            dd = d
    return dd


def _identity(algo, rows, rets, cc):
    """P4 identity tests: empty overrides must reproduce the frozen
    engine path exactly, and post-factum compounding must hold."""
    ms = sorted(rows)
    sr0 = _scen_rets(rets, {}, {})
    nmv, rs, navs = _path(rows, ms, sr0, cc)
    dnav = max(abs(nmv[m] - rows[m]["nav"]) for m in ms)
    prod = 1.0
    for r in rs:
        prod *= 1.0 + r
    dpf = abs(prod - navs[-1])
    algo.log("P2B2B_S0ID end=%.6f n=%d" % (navs[-1], len(ms)))
    algo.log("P2B2B_NAVID maxd=%.3e %s"
             % (dnav, "PASS" if dnav < 1e-9 else "FAIL"))
    algo.log("P2B2B_POSTFACT diff=%.3e %s"
             % (dpf, "PASS" if dpf < 1e-9 else "FAIL"))
    wm = mh = n_ie = n_ie_post = 0
    for m in ms:
        w = rows[m]["eff"]
        wslot = w.get("CAOS", 0.0) + w.get("IEF", 0.0)
        wm += wslot
        if wslot > 1e-12:
            mh += 1
        if w.get("IEF", 0.0) > 1e-12:
            n_ie += 1
            if m >= _CUT:
                n_ie_post += 1
    algo.log("P2B2B_WM slot_months=%d slot_weightmonths=%.3f ief_n=%d "
             "ief_n_post=%d" % (mh, wm, n_ie, n_ie_post))
    algo.log("P2B2B_NOXS signal_cols=IWB,QQQ,BIL(+XLE breaker) "
             "IEF/CAOS=pure_allocation_legs cross_signal=NONE")


def _data(algo):
    """Pull QC actuals + FRED; return (act, me_bil, dgs, hq). act[t] =
    monthly TR dict; me_bil = {ym: month-end BIL close} for the C4 TR."""
    h = _hist_closes(algo, ("SHY", "IEF", "TLT", "BIL", "CAOS"),
                     datetime(2002, 12, 1), datetime(2026, 9, 1))
    act = {}
    for t in sorted(h):
        cs = h[t]
        act[t] = _act_monthly(cs)
        k = sorted(cs.index)
        algo.log("P2B2B_DATA %s first=%s last=%s days=%d months=%d"
                 % (t, k[0].date(), k[-1].date(), len(cs), len(act[t])))
    me_bil = _month_end(h["BIL"])
    hq = _hist_closes(algo, ("PUTW", "QYLD"),
                      datetime(2013, 6, 1), datetime(2023, 4, 1))
    for t in sorted(hq):
        cs = hq[t]
        k = sorted(cs.index)
        nm = len([m for m in _act_monthly(cs) if _B2_LO <= m <= _B2_HI])
        algo.log("P2B2B_FEAS %s first=%s last=%s winmonths=%d"
                 % (t, k[0].date(), k[-1].date(), nm))
    dgs = _fred_hist(algo, "DGS3MO", datetime(2003, 1, 1),
                     datetime(2026, 9, 1))
    algo.log("P2B2B_DATA DGS3MO first=%s last=%s n=%d"
             % (dgs.index[0].date(), dgs.index[-1].date(), len(dgs)))
    return act, me_bil, _spot(dgs), hq


def _prov(algo, rows, rets, cc):
    """P1 provenance + P2 feasibility + P4 identity."""
    log = algo.log
    log("P2B2B_PROV phases=P1,P2,P4 windows A=%d-%d B=%d-%d C=%d-%d"
        % (_A_LO, _A_HI, _B2_LO, _B2_HI, _C2_LO, _C_HI))
    _identity(algo, rows, rets, cc)
    act, me_bil, dgs, _ = _data(algo)
    dacc = _dgs_acc(dgs)
    st = _cmp_series(act["IEF"], rets["IEF"], _A_LO, _A_HI)
    log("P2B2B_P1_ANCHOR proxy=QC_IEF vs=DMS_IEF win=A n=%d corr=%.4f "
        "te_bp=%.1f maxd_bp=%.1f"
        % (st["n"], st["corr"], st["te"], st["mx"]))
    for nm, ser in (("SHY", act["SHY"]), ("IEF", act["IEF"]),
                    ("TLT", act["TLT"]), ("BIL", act["BIL"]),
                    ("DGS3MO_ACC", dacc)):
        st = _cmp_series(ser, rets["CAOS"], _B2_LO, _B2_HI)
        log("P2B2B_P1B proxy=%s win=B n=%d corr=%.4f te_bp=%.1f "
            "maxd_bp=%.1f" % (nm, st["n"], st["corr"], st["te"], st["mx"]))
    st = _cmp_series(act["CAOS"], rets["CAOS"], _C2_LO, _C_HI)
    log("P2B2B_P1C proxy=QC_CAOS win=C n=%d corr=%.4f te_bp=%.1f "
        "maxd_bp=%.1f" % (st["n"], st["corr"], st["te"], st["mx"]))
    cash, n_dgs, n_bil = _cash(me_bil, dgs)
    log("P2B2B_CASH n=%d bil=%d dgs_pre=%d missing=%d first_bil=%s"
        % (len(cash), n_bil, n_dgs,
           sum(1 for m in _ym_range(_A_LO, _B2_HI) if m not in cash),
           min(m for m in _ym_range(_A_LO, _B2_HI) if m in me_bil)))
    algo.log("P2B2B_S4 verdict=UNAVAILABLE PUTW_lists_2015-12 "
             "no_full_coverage_source QYLD_rejected_income_put")
    algo.log("P2B2B_S6 verdict=UNAVAILABLE AVOLX never_delivered_on_QC")
    algo.log("P2B2B_PROV_DONE")


def _scen(algo, rows, rets, cc, act, cash):
    """P3 scenario matrix + P5 GFC ledger + P6 crises + P7 sensitivity
    + P8 QQQ + P9 verdict."""
    log = algo.log
    ms = sorted(rows)
    sr0 = _scen_rets(rets, {}, {})
    nmv0, rs0, navs0 = _path(rows, ms, sr0, cc)
    st0 = _stats(ms, rs0, navs0)
    log("P2B2B_S0 end=%.4f cagr=%.4f dd=%.4f w12=%.4f vol=%.4f"
         % (st0["end"], st0["cagr"], st0["dd"], st0["w12"], st0["vol"]))
    rs0_by = dict(zip(ms, rs0))
    g0 = _wret(rows, sr0, cc, _S4W[0], _S4W[1])
    log("P2B2B_GFC_S0 cum=%+.4f dd=%.4f" % (g0, _wdd(nmv0, *_S4W)))
    defs = {
        "S1": (_ov(cash, _A_LO, _A_HI), {}),
        "S2": (_ov(act["SHY"], _A_LO, _A_HI), {}),
        "S3": (_ov(act["TLT"], _A_LO, _A_HI), {}),
        "S5": (_ov(cash, _A_LO, _A_HI), _ov(cash, _B2_LO, _B2_HI)),
    }
    nmv_by, rs_by, st_by, miss_by, g_by = {}, {}, {}, {}, {}
    for nm, (ova, ovb) in defs.items():
        ma = [m for m in _ym_range(_A_LO, _A_HI) if m not in ova]
        mb = [m for m in _ym_range(_B2_LO, _B2_HI) if m not in ovb]
        miss_by[nm] = (ma, mb)
        sr = _scen_rets(rets, ova, ovb)
        nmv, rs, navs = _path(rows, ms, sr, cc)
        nmv_by[nm], rs_by[nm] = nmv, dict(zip(ms, rs))
        st_by[nm] = _stats(ms, rs, navs)
        st = st_by[nm]
        log("P2B2B_SC %s nA=%d missA=%d nB=%d missB=%d end=%.4f "
            "cagr=%.4f dd=%.4f w12=%.4f vol=%.4f"
            % (nm, len(ova), len(ma), len(ovb), len(mb), st["end"],
               st["cagr"], st["dd"], st["w12"], st["vol"]))
    # P5 GFC month-by-month ledger (9 months, S0 + 4 scenarios)
    for m in _ym_range(*_S4W):
        w = rows[m]["eff"].get("CAOS", 0.0) + rows[m]["eff"].get("IEF", 0.0)
        log("P2B2B_GFCM m=%d w=%.3f r0=%+.4f rS1=%+.4f rS2=%+.4f "
            "rS3=%+.4f rS5=%+.4f"
            % (m, w, rs0_by[m], rs_by["S1"][m], rs_by["S2"][m],
               rs_by["S3"][m], rs_by["S5"][m]))
    pk0 = nmv0[_prev(_S4W[0])]
    for nm in defs:
        g = _wret(rows, _scen_rets(rets, *defs[nm]), cc, _S4W[0], _S4W[1])
        g_by[nm] = g
        dg = g - g0
        sp = (g < 0.0) == (g0 < 0.0)
        t4 = sp and abs(dg) <= 0.0500
        st = st_by[nm]
        dc = st["cagr"] - st0["cagr"]
        dd = st["dd"] - st0["dd"]
        dw = st["w12"] - st0["w12"]
        cy8 = 1.0
        cy9 = 1.0
        for m in _ym_range(200801, 200812):
            cy8 *= 1.0 + rs_by[nm][m]
        for m in _ym_range(200901, 200912):
            cy9 *= 1.0 + rs_by[nm][m]
        rec = next((m for m in ms
                    if m > _S4W[1] and nmv_by[nm][m] >= pk0), None)
        log("P2B2B_TH %s dCAGR=%+.3fpp dDD=%+.3fpp dW12=%+.3fpp "
            "T1=%d T2=%d T3=%d gfc_cum=%+.4f gfc_d=%+.4f sign=%d T4=%d "
            "CY08=%+.4f CY09=%+.4f recov=%s"
            % (nm, dc * 100.0, dd * 100.0, dw * 100.0,
               1 if abs(dc) <= 0.0100 else 0,
               1 if dd <= 0.0300 else 0,
               1 if dw <= 0.0200 else 0, g, dg, 1 if sp else 0,
               1 if t4 else 0, cy8 - 1.0, cy9 - 1.0, rec))
    for nm in ("S0", "S1", "S2", "S3", "S5"):
        sr = sr0 if nm == "S0" else _scen_rets(rets, *defs[nm])
        nv = nmv0 if nm == "S0" else nmv_by[nm]
        for cn, s, e in _CRISIS:
            w = _wret(rows, sr, cc, s, e)
            log("P2B2B_CZ %s %s cum=%+.4f dd=%.4f"
                % (nm, cn, w, _wdd(nv, s, e)))
    qm = 1.0
    for m in ms:
        qm *= 1.0 + rets["QQQ"].get(m, 0.0)
    log("P2B2B_QQQ mult=%.4f" % qm)
    log("P2B2B_QQQ_RATIO " + " ".join(
        "%s=%.4f" % (nm, st_by[nm]["end"] / qm) for nm in defs))
    br = [nm for nm in defs
          if abs(st_by[nm]["cagr"] - st0["cagr"]) > 0.0100
          or st_by[nm]["dd"] - st0["dd"] > 0.0300
          or st_by[nm]["w12"] - st0["w12"] < -0.0200]
    t4f = [nm for nm in defs
           if not (((g_by[nm] < 0.0) == (g0 < 0.0))
                   and abs(g_by[nm] - g0) <= 0.0500)]
    if t4f or len(br) >= 2:
        vd = "FRAGILE"
    elif br:
        vd = "CONDITIONALLY_ROBUST"
    else:
        vd = "ROBUST"
    log("P2B2B_VERDICT breaches_T1T3=%s t4_fail=%s missB=%s verdict=%s"
         % (br or "-", t4f or "-", miss_by["S5"][1] or "-", vd))
    algo.log("P2B2B_DONE")


def _rq2b_block(algo, rows, rets, cc):
    """RQ2B entry point; phase from run param rq2b_phase."""
    phase = str(algo.get_parameter("rq2b_phase", "prov"))
    if phase == "avolx":
        _avolx_block(algo, rets)
        return
    if phase == "prov":
        _prov(algo, rows, rets, cc)
    else:
        act, me_bil, dgs, _ = _data(algo)
        cash, _, _ = _cash(me_bil, dgs)
        _scen(algo, rows, rets, cc, act, cash)


# ----------------------------------------------------------------------
# RQ2B-FINAL Part 1: independent AVOLX historical-return validation
# (rq2b_phase=avolx). Zero-order data probe. Fetches the Arin Large Cap
# Theta Fund's DEDICATED N-CSR/N-CSRS shareholder reports from SEC
# EDGAR (CIK 1464413, URL pattern sec.gov/Archives/edgar/data/1464413/
# <adsh-nodashes>/<doc>), parses the Institutional Class Financial
# Highlights tables, and compares SEC-filed period returns against the
# frozen DMS CAOS column (rets["CAOS"]; PREDECESSOR_FUND era). FY ends
# Feb 28/29; semi-annual periods end Aug 31; both are calendar
# month-ends so windows align with DMS months exactly. No orders, no
# portfolio scenarios, no change to the RQ2B FRAGILE verdict.
# ----------------------------------------------------------------------

import re
import numpy as np

_AVOLX_UA = {"User-Agent": "Catalyst 300 validation research on "
             "QuantConnect; contact: user@quantconnect.com"}

_AVOLX_DOCS = (
    # (tag, kind, accession, root doc, institutional TR anchors in %)
    ("S2022A", "semi", "0001464413-22-000231", "ncsrsa0822.htm", ()),
    ("S2022", "semi", "0001464413-22-000211", "ncsrs0822.htm",
     (24.94, 2.55, -7.80)),
    ("FY2023", "annual", "0001464413-23-000031", "ncsr0223.htm",
     (24.94, 2.55, -7.80)),
    ("FY2014", "annual", "0001464413-14-000110", "ncsr0214.htm", ()),
    ("FY2018", "annual", "0001464413-18-000117", "ncsr0218.htm",
     (5.31, 5.50)),
    ("FY2021", "annual", "0001464413-21-000066", "ncsr0221.htm",
     (24.94, 2.55, -7.80, 5.31, 5.50)),
    ("S2018", "semi", "0001464413-18-000297", "ncsrs0818.htm",
     (5.31, 5.50)),
    ("S2020", "semi", "0001464413-20-000193", "ncsrs0820.htm",
     (22.73, 2.55, -7.80, 5.31, 5.50)),
)

# Advisor-class anchors (disambiguation only; hand-extracted).
_AVOLX_ADV = {"FY2021": (24.58,),
              "S2020": (22.57, 2.21, -8.14, 4.82, 5.09)}

# AVOLX4: dump every parsed block for the docs whose fund rows are still
# unresolved (FY2014 fund row cap-cut; S2018/S2022 dates=0 5-col semis;
# FY2023 fallback picked the S&P annualized row). TR-row dumps suppressed
# for the two docs already hand-verified from AVOLX3 (FY2021, S2020).
_AVOLX_DUMP = ("S2022A", "S2022", "FY2023")
_AVOLX_TRSKIP = tuple(t[0] for t in _AVOLX_DOCS)

_AVOLX_MON = {}
for _i, _m in enumerate(("january", "february", "march", "april", "may",
                         "june", "july", "august", "september", "october",
                         "november", "december"), 1):
    _AVOLX_MON[_m] = _i
    _AVOLX_MON[_m[:3]] = _i


def _avolx_rows(html):
    """Split an N-CSR/N-CSRS HTML document into rows of cell texts."""
    txt = re.sub(r"(?is)<(script|style)\b[^>]*>.*?</\1>", " ", html)
    txt = re.sub(r"(?i)<br\s*/?>", " ", txt)
    rows = []
    for t in re.split(r"(?i)</tr>", txt):
        cells = []
        for c in re.split(r"(?i)<t[dh][^>]*>", t)[1:]:
            s = re.sub(r"<[^>]+>", "", c)
            for a, b in (("&nbsp;", " "), ("&#160;", " "), ("&amp;", "&"),
                         ("&#39;", "'"), ("&#8217;", "'"),
                         ("&#8220;", '"'), ("&#8221;", '"'),
                         ("&#8211;", "-")):
                s = s.replace(a, b)
            cells.append(" ".join(s.split()))
        if cells:
            rows.append(cells)
    return rows


def _avolx_dates(txt):
    """Month-end dates as ym ints, e.g. 'February 28, 2021' -> 202102."""
    out = []
    for mt in re.finditer(r"(?i)([a-z]{3,9})\.?\s+(\d{1,2}),?\s+(\d{4})",
                          txt):
        mo = _AVOLX_MON.get(mt.group(1).lower())
        if mo:
            out.append(int(mt.group(3)) * 100 + mo)
    return out


def _avolx_pct(txt):
    """Percent numbers in document order; (x)% reads negative."""
    t = txt.replace(",", "")
    out = []
    for mt in re.finditer(r"\((\d+\.\d+)\)\s*%|(\d+\.\d+)\s*%", t):
        v = float(mt.group(1) or mt.group(2))
        out.append(-v if mt.group(1) else v)
    return out


def _avolx_nav(txt):
    """2-decimal NAV numbers in document order."""
    t = txt.replace(",", "")
    return [float(x) for x in
            re.findall(r"(?<![\d.])(\d+\.\d{2})(?![\d.])", t)]


def _avolx_blocks(rows):
    """Candidate highlights blocks: (i_tr, dates, navb, nave, tr)."""
    out = []
    for i, r in enumerate(rows):
        t = " ".join(r)
        tr = _avolx_pct(t)
        if "total return" not in t.lower() or not tr:
            continue
        dates = navb = nave = []
        for j in range(max(0, i - 15), i):
            u = " ".join(rows[j])
            ul = u.lower()
            if len(u) < 300 and _avolx_dates(u):
                dates = _avolx_dates(u)
            if "beginning of period" in ul:
                navb = _avolx_nav(u)
            if "end of period" in ul:
                nave = _avolx_nav(u)
        if not nave:
            for j in range(i + 1, min(len(rows), i + 8)):
                u = " ".join(rows[j])
                if "end of period" in u.lower():
                    nave = _avolx_nav(u)
                    break
        # 1-column annual-highlight tables (first full FY) carry a single
        # total-return percent; keep them when NAV/date context exists.
        if len(tr) < 3 and not (dates or (navb and nave)):
            continue
        out.append((i, dates, navb, nave, tr))
    return out


def _avolx_anchor(tr, anchors):
    """True when every anchor value appears in tr (tolerance 0.005pp)."""
    if not anchors:
        return False
    return all(any(abs(v - a) < 0.005 for v in tr) for a in anchors)


def _avolx_dms_win(caos, lo, hi):
    """DMS CAOS compounded return over lo..hi; (None, missing) on gap."""
    ms = _ym_range(lo, hi)
    miss = [m for m in ms if m not in caos]
    if miss:
        return None, miss
    p = 1.0
    for m in ms:
        p *= 1.0 + caos[m]
    return p - 1.0, []


def _avolx_block(algo, rets):
    """Part 1 probe: SEC N-CSR extraction + DMS CAOS comparison."""
    log = algo.log
    log("P2B2B_AVOLX_INIT docs=%d task=RQ2B_FINAL_PART1 "
        "probe=0_order_data_extraction" % len(_AVOLX_DOCS))
    caos = {int(k): float(v) for k, v in rets["CAOS"].items()}
    log("P2B2B_AVOLX_DMS n=%d span=%d..%d"
        % (len(caos), min(caos), max(caos)))
    # DMS side of every window of interest, regardless of parse success.
    for name, lo, hi in (("FY2014", 201309, 201402), ("FY2015", 201403, 201502),
                         ("FY2016", 201503, 201602), ("FY2017", 201603, 201702),
                         ("FY2018", 201703, 201802), ("FY2019", 201803, 201902),
                         ("FY2020", 201903, 202002), ("FY2021", 202003, 202102),
                         ("FY2022", 202103, 202202), ("FY2023", 202203, 202302),
                         ("S2018", 201803, 201808), ("S2019", 201903, 201908),
                         ("S2020", 202003, 202008), ("S2021", 202103, 202108),
                         ("S2022", 202203, 202208),
                         ("CY2018", 201801, 201812), ("CY2019", 201901, 201912),
                         ("CY2020", 202001, 202012), ("CY2021", 202101, 202112),
                         ("CY2022", 202201, 202212)):
        dr, miss = _avolx_dms_win(caos, lo, hi)
        log("P2B2B_AVOLX_DW %s %d..%d dms=%s%s"
            % (name, lo, hi, ("%.4f" % dr) if dr is not None else "NA",
               (" MISS=%d" % len(miss)) if miss else ""))
    lines = ["AVOLX N-CSR raw extract (RQ2B-FINAL Part 1, 0-order probe)",
             "anchors hand-extracted 2026-11-17: 0820 semi INST "
             "22.73/2.55/-7.80/5.31/5.50, FY2021 annual INST 24.94", ""]
    chosen = []
    obs = {}
    for tag, kind, adsh, doc, anchors in _AVOLX_DOCS:
        url = ("https://www.sec.gov/Archives/edgar/data/1464413/%s/%s"
               % (adsh.replace("-", ""), doc))
        html = algo.download(url, _AVOLX_UA)
        log("P2B2B_AVOLX_DL %s len=%d" % (tag, len(html)))
        rows = _avolx_rows(html)
        blocks = _avolx_blocks(rows)
        if tag in _AVOLX_DUMP:
            for bi, (i, dates, navb, nave, tr) in enumerate(blocks):
                log("P2B2B_AVOLX_BLK %s b=%d i=%d dates=%s navb=%s"
                    " nave=%s tr=%s"
                    % (tag, bi, i, dates, navb, nave, tr))
            if blocks:
                hi = max(blocks, key=lambda b: len(b[4]))[0]
            else:
                hi = next((j for j, r in enumerate(rows)
                           if "total return" in " ".join(r).lower()), 0)
            n_hl = 0
            for j in range(max(0, hi - 40), min(len(rows), hi + 41)):
                rt = " ".join(rows[j]).lower()
                if ("net asset value" in rt or "total return" in rt
                        or "distribut" in rt or "class" in rt
                        or "net change" in rt or "expenses" in rt
                        or "net investment" in rt or "net assets" in rt):
                    if n_hl < 16:
                        log("P2B2B_AVOLX_HL %s i=%d %s"
                            % (tag, j, " ".join(rows[j])[:110]))
                        n_hl += 1
            if tag == "S2022A":
                n_amd = 0
                for j, r in enumerate(rows):
                    rt = " ".join(r).lower()
                    if n_amd < 6 and ("amend" in rt or "restat" in rt
                                      or "restate" in rt):
                        log("P2B2B_AVOLX_AMD i=%d %s" % (j, rt[:120]))
                        n_amd += 1
        # Diagnostic: total-return table rows (short label rows = tables,
        # narrative sentences skipped) with the 3 rows above for the
        # column-header/date context. Budget-capped.
        n_tab = n_oth = 0
        for i, r in enumerate(rows):
            rt = " ".join(r)
            if "total return" not in rt.lower() or tag in _AVOLX_TRSKIP:
                continue
            if len(rt) < 60:
                n_tab += 1
                if n_tab <= 4:
                    above = " || ".join(" ".join(x)
                                        for x in rows[max(0, i - 3):i])[:110]
                    log("P2B2B_AVOLX_TR %s i=%d trs=%d cells=%s above=%s"
                        % (tag, i, len(_avolx_pct(rt)), rt[:110], above))
            else:
                n_oth += 1
        log("P2B2B_AVOLX_TRCNT %s table_rows=%d other_rows=%d"
            % (tag, n_tab, n_oth))
        lines.append("==== %s %s %s" % (tag, kind, url))
        for bi, (i, dates, navb, nave, tr) in enumerate(blocks):
            lbl = ("INST" if _avolx_anchor(tr, anchors)
                   else "ADV" if _avolx_anchor(
                       tr, _AVOLX_ADV.get(tag, ()))
                   else "?")
            lines.append("block%d %s i=%d dates=%s" % (bi, lbl, i, dates))
            lines.append("  navb=%s" % (navb,))
            lines.append("  nave=%s" % (nave,))
            lines.append("  tr=%s" % (tr,))
        inst = None
        for bi, (i, dates, navb, nave, tr) in enumerate(blocks):
            if len(dates) >= 3 and _avolx_anchor(tr, anchors):
                inst = (dates, tr)
                break
        n_adv = sum(1 for b in blocks
                    if _avolx_anchor(b[4], _AVOLX_ADV.get(tag, ())))
        if inst is None and n_adv:
            log("P2B2B_AVOLX_NOINST %s adv_blocks=%d skipped" % (tag, n_adv))
        elif inst is None and blocks:
            inst = (blocks[0][1], blocks[0][4])
            log("P2B2B_AVOLX_FALLBACK %s first_block_no_anchor "
                "verify=MANUAL" % tag)
        log("P2B2B_AVOLX_PICK %s inst=%s blocks=%d"
            % (tag, bool(inst), len(blocks)))
        if not inst:
            lines.append("NO INST BLOCK")
            continue
        dates, tr = inst
        lines.append("CHOSEN n_dates=%d n_tr=%d" % (len(dates), len(tr)))
        chosen.append("%s %s %s" % (tag, kind, " ".join(
            "%d:%.4f" % (ym, v) for ym, v in zip(dates, tr))))
        if len(dates) != len(tr):
            log("P2B2B_AVOLX_LENMM %s dates=%d tr=%d"
                % (tag, len(dates), len(tr)))
        for ym, v in zip(dates, tr):
            lines.append("col end=%d tr=%.4f" % (ym, v))
            obs.setdefault(ym, []).append((v, tag))
    conflict = []
    wins = {}
    for ym, lst in sorted(obs.items()):
        mo = ym % 100
        if mo == 2:
            w = ((ym // 100 - 1) * 100 + 3, ym)
        elif mo == 8:
            w = ((ym // 100) * 100 + 3, ym)
        else:
            log("P2B2B_AVOLX_SKIPCOL end=%d unexpected_month" % ym)
            continue
        vals = [v for v, _ in lst]
        if max(vals) - min(vals) > 0.01:
            conflict.append("%d:%s" % (ym, ",".join(
                "%.2f@%s" % (v, t) for v, t in lst)))
        wins[w] = ((max(vals) + min(vals)) / 2.0, ym, len(lst))
    if conflict:
        log("P2B2B_AVOLX_CONFLICT %s" % ("; ".join(conflict),))
    fy = sorted(w for w in wins if w[1] % 100 == 2
                and w != (201303, 201402))
    semi = sorted(w for w in wins if w[1] % 100 == 8)
    out = ["AVOLX vs DMS CAOS comparison (RQ2B-FINAL Part 1)", ""]
    for name, ws in (("FY", fy), ("SEMI", semi)):
        sec, dms = [], []
        for w in ws:
            s = wins[w][0] / 100.0
            dr, miss = _avolx_dms_win(caos, w[0], w[1])
            extra = (" MISS=%s" % ",".join(str(m) for m in miss)) if miss \
                else ""
            msg = ("P2B2B_AVOLX_W %s %s sec=%.4f dms=%s diff=%+.4f%s"
                   % (name, w, s, ("%.4f" % dr) if dr is not None
                      else "NA", (s - dr) if dr is not None else 0.0,
                      extra))
            log(msg)
            out.append(msg)
            if dr is not None:
                sec.append(s)
                dms.append(dr)
        if len(sec) >= 3:
            a = np.array(sec)
            b = np.array(dms)
            d = a - b
            msg = ("P2B2B_AVOLX_MET %s n=%d corr=%.4f mae_bp=%.2f "
                   "rmse_bp=%.2f maxabs_bp=%.2f bias_bp=%+.2f"
                   % (name, len(sec), float(np.corrcoef(a, b)[0, 1]),
                      float(abs(d).mean()) * 1e4,
                      float(np.sqrt((d * d).mean())) * 1e4,
                      float(abs(d).max()) * 1e4, float(d.mean()) * 1e4))
            log(msg)
            out.append(msg)
    if (201303, 201402) in wins:
        s = wins[(201303, 201402)][0] / 100.0
        dr, miss = _avolx_dms_win(caos, 201309, 201402)
        msg = ("P2B2B_AVOLX_STUB sec=%.4f inception=2013-08-14 "
               "partial_aug_included dms=%s%s"
               % (s, ("%.4f" % dr) if dr is not None else "NA",
                  (" MISS=%d" % len(miss)) if miss else ""))
        log(msg)
        out.append(msg)
    p_s = 1.0
    for w in fy:
        p_s *= 1.0 + wins[w][0] / 100.0
    p_d = 1.0
    n_miss = 0
    for m in _ym_range(201403, 202302):
        if m in caos:
            p_d *= 1.0 + caos[m]
        else:
            n_miss += 1
    msg = ("P2B2B_AVOLX_CUM sec=%.4f dms=%.4f ratio=%.4f fy_windows=%d "
           "dms_miss=%d" % (p_s, p_d, p_s / p_d, len(fy), n_miss))
    log(msg)
    out.append(msg)
    q1 = [caos[m] for m in (202001, 202002, 202003) if m in caos]
    pq = 1.0
    for v in q1:
        pq *= 1.0 + v
    msg = ("P2B2B_AVOLX_Q1 months=%s compound=%.4f claim=0.2899"
           % (",".join("%.4f" % v for v in q1), pq - 1.0))
    log(msg)
    out.append(msg)
    # Units fix (AVOLX2 finding): the 5Y and SI references are
    # ANNUALIZED; compare against the annualized DMS compound.
    for lbl, lo, hi, ref, nmo in (("FY2021_1Y", 202003, 202102, 24.94, 12),
                                  ("FY2021_5Y", 201603, 202102, 5.60, 60),
                                  ("SI_APPROX", 201309, 202302, 4.89, 114),
                                  ("MAR_AUG_2020", 202003, 202008, 22.73, 6)):
        dr, miss = _avolx_dms_win(caos, lo, hi)
        d = dr if dr is not None else 0.0
        ann = ((1.0 + d) ** (12.0 / nmo) - 1.0) * 100.0
        msg = ("P2B2B_AVOLX_AA %s dms_ann=%.4f dms_cum=%.4f ref=%.2fpp "
               "diff=%+.2fpp%s"
               % (lbl, ann, d, ref, ann - ref,
                  (" MISS=%d" % len(miss)) if miss else ""))
        log(msg)
        out.append(msg)
    # Free-plan organization: in-backtest Object Store writes are
    # blocked (R-P2B2B-AVOLX1 079a24fa runtime error); evidence is
    # reconstructed post-run from these logs via the MCP tool.
    log("P2B2B_AVOLX_NOTE extract+compare banked via MCP from logs")
    for cl in chosen:
        log("P2B2B_AVOLX_RAWDOC " + cl)
    log("P2B2B_AVOLX_DONE")
