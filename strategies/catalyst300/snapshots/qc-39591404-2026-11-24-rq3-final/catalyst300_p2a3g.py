"""Phase 2A-3G: FRED observation-time alignment audit (validation-only).

Dispatched via p2a2_task=p3g (sub-task p3g_task). The frozen v1.0.0
engine is never imported or modified here; this module replays the recon
seed conventions only.

Conventions established by code reading (main.py, catalyst300_p2a2.py):
- FRED points are dated by bar end_time = observation_date + 1 calendar
  day, both in the engine on_data capture and in the in-probe history
  seed (the history frame index is the bar EndTime).
- Engine _t5_at_obs(month_end) (bisect_right on end_time dates) thereby
  selects the last observation dated <= month_end - 1 day: a
  one-observation lag at month-ends (Mode A, as-run).
- The recon seed merges _T5_TAIL (raw observation dates, 2023+) over the
  shifted in-probe entries: a mixed convention.
Mode B = raw FRED observation dates (one calendar day earlier), the
FRED-native convention. Raw ground truth below was fetched 2026-11-17
from fred.stlouisfed.org/graph/fredgraph.csv (cosd/coed slices).
"""

from bisect import bisect_right
from datetime import datetime, timedelta

import pandas as pd

from catalyst300_p2a2 import _fred_hist
from catalyst300_official_alloc import _T5_TAIL, _OFF_RET9, combined

# Raw FRED T5YIE observation windows, "MMDD:VAL" within the window's
# start year ('.' = no observation that day; MMDD may roll forward).
_RAW = {
    "2005-05": "0524:2.48,0525:2.50,0526:2.47,0527:2.50,0530:.,0531:2.47,"
               "0601:2.44,0602:2.42,0603:2.42",
    "2005-08": "0824:2.42,0825:2.44,0826:2.44,0829:2.45,0830:2.51,"
               "0831:2.44,0901:2.47,0902:2.53",
    "2004-12": "1227:2.71,1228:2.71,1229:2.70,1230:2.67,1231:2.64,"
               "0103:2.62,0104:2.62",
    "2006-11": "1127:2.21,1128:2.22,1129:2.23,1130:2.24,1201:2.27,"
               "1204:2.26,1205:2.27",
    "2011-02": "0224:2.20,0225:2.17,0228:2.15,0301:2.17,0302:2.25,"
               "0303:2.27",
    "2011-03": "0324:2.22,0325:2.19,0328:2.18,0329:2.20,0330:2.19,"
               "0331:2.21,0401:2.25",
    "2011-05": "0524:2.07,0525:2.08,0526:2.06,0527:2.03,0530:.,0531:2.00",
    "2011-06": "0624:1.79,0627:1.80,0628:1.88,0629:2.00,0630:2.03,"
               "0701:2.05",
    "2012-08": "0824:1.94,0827:1.97,0828:1.98,0829:1.95,0830:1.92,"
               "0831:1.95,0903:.",
    "2012-11": "1126:2.04,1127:2.02,1128:1.99,1129:2.00,1130:2.01,"
               "1203:2.04",
    "2014-03": "0324:1.79,0325:1.70,0326:1.75,0327:1.73,0328:1.72,"
               "0331:1.70,0401:1.71,0402:1.72,0403:1.68",
    "2014-06": "0624:2.05,0625:2.03,0626:2.02,0627:2.03,0630:2.00,"
               "0701:2.00,0702:2.01,0703:2.03",
    "2016-12": "1227:1.88,1228:1.85,1229:1.81,1230:1.84,0102:.,"
               "0103:1.86,0104:1.86",
    "2018-02": "0226:2.07,0227:2.09,0228:2.04,0301:2.03,0302:2.03",
    "2018-04": "0424:2.10,0425:2.09,0426:2.10,0427:2.09,0430:2.10,"
               "0501:2.09,0502:2.09,0503:2.09",
    "2018-05": "0524:2.11,0525:2.04,0528:.,0529:1.98,0530:2.00,"
               "0531:2.03,0601:2.06",
    "2018-07": "0724:2.00,0725:2.01,0726:2.00,0727:2.00,0730:2.01,"
               "0731:2.00,0801:2.00,0802:1.99,0803:2.00",
    "2018-11": "1126:1.78,1127:1.73,1128:1.74,1129:1.79,1130:1.77,"
               "1203:1.76,1204:1.74",
    "2019-10": "1025:1.55,1028:1.53,1029:1.51,1030:1.47,1031:1.44,"
               "1101:1.50,1104:1.56",
    "2023-06": "0626:2.13,0627:2.12,0628:2.12,0629:2.15,0630:2.18,"
               "0703:2.21,0704:.,0705:2.20",
    "2025-05": "0523:2.40,0526:.,0527:2.41,0528:2.39,0529:2.38,"
               "0530:2.39,0602:2.38,0603:2.38,0604:2.32",
}

# Decision month-end (ym) -> Mode-A selected (value, seed_date) expected
# from the banked F23_T5 table (Phase 2A-3F) and Mode-B expected raw.
_SEL7 = {
    "200508": ((2.510, "2005-08-31"), (2.440, "2005-08-31")),
    "201105": ((2.030, "2011-05-28"), (2.000, "2011-05-31")),
    "201106": ((2.000, "2011-06-30"), (2.030, "2011-06-30")),
    "201211": ((2.000, "2012-11-30"), (2.010, "2012-11-30")),
    "201406": ((2.030, "2014-06-28"), (2.000, "2014-06-30")),
    "201805": ((2.000, "2018-05-31"), (2.030, "2018-05-31")),
    "201807": ((2.010, "2018-07-31"), (2.000, "2018-07-31")),
}
_SEL7_REF = {
    "200505": ((2.500, "2005-05-28"), (2.470, "2005-05-31")),
    "201102": ((2.170, "2011-02-26"), (2.150, "2011-02-28")),
    "201103": ((2.190, "2011-03-31"), (2.210, "2011-03-31")),
    "201208": ((1.920, "2012-08-31"), (1.950, "2012-08-31")),
    "201403": ((1.720, "2014-03-29"), (1.700, "2014-03-31")),
    "201802": ((2.090, "2018-02-28"), (2.040, "2018-02-28")),
    "201804": ((2.090, "2018-04-28"), (2.100, "2018-04-30")),
}

# Decision ym -> official-implied (level, trend-or-"") from the F23_M
# table (q/b momentum 'up' in all seven; T5 does not enter momentum).
_SIG = {
    "200508": ("above", "falling"),
    "201105": ("below", ""),
    "201106": ("above", "falling"),
    "201211": ("above", "rising"),
    "201406": ("below", ""),
    "201805": ("above", "falling"),
    "201807": ("below", ""),
}


def _parse_raw(key, spec):
    y = int(key[:4])
    out = []
    prev_m = 0
    for tok in spec.split(","):
        mmdd, val = tok.split(":")
        m = int(mmdd[:2])
        if m < prev_m:
            y += 1
        prev_m = m
        d = datetime(y, m, int(mmdd[2:])).date()
        out.append((d, None if val == "." else float(val)))
    return out


def _month_end(ym):
    y, m = divmod(ym, 100)
    if m == 12:
        return datetime(y + 1, 1, 1).date() - timedelta(days=1)
    return datetime(y, m + 1, 1).date() - timedelta(days=1)


def _shift(ym, k):
    y, m = divmod(ym, 100)
    t = y * 12 + (m - 1) + k
    y2, m2 = divmod(t, 12)
    return y2 * 100 + m2 + 1


def _sel(dates, vals, d):
    i = bisect_right(dates, d)
    if i == 0:
        return None, None
    return vals[i - 1], dates[i - 1]


def _cls(now, ref):
    lev = "above" if now > 2.0 else "below"
    trd = "rising" if now > ref else "falling"
    return lev + "/" + trd


def _res(cls, impl_lev, impl_trd):
    lev, trd = cls.split("/")
    if lev != impl_lev:
        return "no"
    if impl_trd and trd != impl_trd:
        return "no"
    return "yes"


def _p0(algo):
    log = algo.log
    s5 = _fred_hist(algo, "T5YIE", datetime(2003, 1, 1),
                    datetime(2026, 9, 1)) * 100.0
    a_dates = [ts.date() for ts in s5.index]
    a_vals = [round(float(v), 4) for v in s5.values]
    ma = dict(zip(a_dates, a_vals))
    b_dates = [d - timedelta(days=1) for d in a_dates]
    b_vals = list(a_vals)
    mb = dict(zip(b_dates, a_vals))
    tail = {datetime.strptime(k, "%Y%m%d").date(): v
            for k, v in _T5_TAIL.items()}
    log("P3G_TAIL n=%d span=%s..%s 202306=%s 202505=%s"
        % (len(tail), min(tail), max(tail), tail.get(
            datetime(2023, 6, 30).date()), tail.get(
            datetime(2025, 5, 30).date())))
    log("P3G_CONV qc_seed_dates=end_time=obs+1day; modeA=as_run_lag; "
        "modeB=raw_fred_obs_dates")
    n_sat = sum(1 for d in a_dates if d.weekday() >= 5)
    b_bad = sum(1 for d in b_dates if d.weekday() >= 5)
    log("P3G_GLOBAL seedA n=%d span=%s..%s weekend_seed_dates=%d "
        "seedB weekend_dates=%d expect0"
        % (len(a_dates), a_dates[0], a_dates[-1], n_sat, b_bad))
    n_ok = n_bad = 0
    for key, spec in sorted(_RAW.items()):
        checked = miss_ok = fails = 0
        for d, v in _parse_raw(key, spec):
            if v is None:
                hit = (d + timedelta(days=1)) in ma if d.year < 2023 \
                    else d in mb
                if not hit:
                    miss_ok += 1
                continue
            if d.year < 2023:
                sd, got = d + timedelta(days=1), ma.get(
                    d + timedelta(days=1))
            elif d in tail:
                sd, got = d, tail[d]
            else:
                continue
            checked += 1
            if got is None or abs(got - v) > 1e-6:
                fails += 1
                log("P3G_RAWFAIL %s obs=%s val=%s seed=%s got=%s"
                    % (key, d, v, sd, got))
        ok = fails == 0
        n_ok += 1 if ok else 0
        n_bad += 0 if ok else 1
        log("P3G_RAWCHK %s obs=%d checked=%d empty_ok=%d %s"
            % (key, len(_parse_raw(key, spec)), checked, miss_ok,
               "PASS" if ok else "FAIL"))
    for ym, (ea, eb) in sorted(list(_SEL7.items())
                               + list(_SEL7_REF.items())):
        d = _month_end(int(ym))
        va, da = _sel(a_dates, a_vals, d)
        vb, db = _sel(b_dates, b_vals, d)
        oka = va is not None and abs(va - ea[0]) < 1e-6 \
            and str(da) == ea[1]
        okb = vb is not None and abs(vb - eb[0]) < 1e-6 \
            and str(db) == eb[1]
        log("P3G_SEL %s A=%.3f@%s exp=%.3f@%s %s | B=%.3f@%s "
            "exp=%.3f@%s %s"
            % (ym, va, da, ea[0], ea[1], "PASS" if oka else "FAIL",
               vb, db, eb[0], eb[1], "PASS" if okb else "FAIL"))
    r_ok = b_ok = 0
    for ym, (lev, trd) in sorted(_SIG.items()):
        d = _month_end(int(ym))
        rd = _month_end(_shift(int(ym), -3))
        va, _ = _sel(a_dates, a_vals, d)
        ra, _ = _sel(a_dates, a_vals, rd)
        vb, _ = _sel(b_dates, b_vals, d)
        rb, _ = _sel(b_dates, b_vals, rd)
        ca = _cls(va, ra)
        cb = _cls(vb, rb)
        ra_ok = _res(ca, lev, trd)
        rb_ok = _res(cb, lev, trd)
        r_ok += 1 if ra_ok == "no" else 0
        b_ok += 1 if rb_ok == "yes" else 0
        log("P3G_CELL %s A=%s B=%s impl=%s/%s resA=%s resB=%s"
            % (ym, ca, cb, lev, trd or "any", ra_ok, rb_ok))
    log("P3G_CELL_SUM n=7 modeA_mismatch=%d modeB_match=%d "
        "rawchk_pass=%d fail=%d" % (r_ok, b_ok, n_ok, n_bad))
    log("P3G_P0_DONE")


_M7 = (200509, 201106, 201107, 201212, 201407, 201806, 201808)


def _w(d):
    return ",".join("%s:%.1f" % (k, v) for k, v in
                    sorted(d.items(), key=lambda kv: -kv[1]))


def _recon(algo, tag, rows, off, months):
    log = algo.log
    from catalyst300_p2a3b import _pct, _prev, _blocks, _stats
    l1m = l1mm = slm = 0
    mm = []
    first = None
    for m in months:
        o = off[m]
        e = _pct(rows[m]["eff"])
        if ("TQQQ" in o) == ("TQQQ" in e):
            slm += 1
        if set(o) != set(e):
            l1mm += 1
            mm.append(m)
            if first is None:
                first = m
        else:
            l1m += 1
    log("P3G_REC t=%s n=%d l1_match=%d l1_mm=%d tqqq_match=%d "
        "first_mm=%s" % (tag, len(months), l1m, l1mm, slm,
                         first if first else 0))
    if mm:
        log("P3G_MM t=%s %s" % (tag, ",".join(str(m) for m in mm)))
    otqq = [m for m in months if "TQQQ" in off[m]]
    etqq = [m for m in months if "TQQQ" in rows[m]["eff"]]
    osegs = [(_prev(m[0]), m[-1]) for m in _blocks(otqq)]
    esegs = [(_prev(m[0]), m[-1]) for m in _blocks(etqq)]
    segmm = sorted(set(osegs) ^ set(esegs))
    log("P3G_SEG t=%s n_off=%d n_ours=%d seg_mm=%s"
        % (tag, len(osegs), len(esegs), segmm if segmm else "none"))
    _stats(algo, tag, {m: rows[m]["nav"] for m in months})
    return set(mm)


def _dual(algo):
    log = algo.log
    from catalyst300_p2a3b import (_parse, _seed, _replay, _pct, _HI,
                                   _prev, _stats, _annual, _decade)
    s5 = _fred_hist(algo, "T5YIE", datetime(2003, 1, 1),
                    datetime(2026, 9, 1)) * 100.0
    tail = {datetime.strptime(k, "%Y%m%d").date(): v
            for k, v in _T5_TAIL.items()}
    db = {ts.date() - timedelta(days=1): float(v)
          for ts, v in zip(s5.index, s5.values)}
    db.update(tail)
    b_dates = sorted(db)
    b_vals = [db[d] for d in b_dates]
    log("P3G_DB n=%d span=%s..%s" % (len(b_dates), b_dates[0],
                                     b_dates[-1]))
    ds, rets, caos_cut = _parse(algo)
    off, bold = combined()
    months = sorted(off)
    xle, ath0, n_prior = _seed(algo, ds)
    rowsA, deplA, _, _ = _replay(algo, rets, caos_cut, xle, _HI)
    _seed(algo, ds)
    algo._t5_dates, algo._t5_vals = b_dates, b_vals
    rowsB, deplB, _, _ = _replay(algo, rets, caos_cut, xle, _HI)
    mmA = _recon(algo, "A", rowsA, off, months)
    mmB = _recon(algo, "B", rowsB, off, months)
    for m in _M7:
        log("P3G_M7 %d off=%s A=%s B=%s"
            % (m, _w(_pct(off[m])), _w(_pct(rowsA[m]["eff"])),
               _w(_pct(rowsB[m]["eff"]))))
    res = sorted(mmA - mmB)
    new = sorted(mmB - mmA)
    log("P3G_DXY resolved=%s new=%s"
        % (",".join(str(m) for m in res) or "none",
           ",".join(str(m) for m in new) or "none"))
    _annual(algo, "A", rowsA, None, False)
    _annual(algo, "B", rowsB, None, False)
    for tag, rows, depl in (("A", rowsA, deplA), ("B", rowsB, deplB)):
        navs = {m: rows[m]["nav"] for m in sorted(rows)}
        _decade(algo, tag, navs)
        nt = sum(1 for m in months if "TQQQ" in rows[m]["eff"])
        wins = (("GFC", 200710, 200906),
                ("DEBT2011", 201103, 201201),
                ("Q4-2018", 201809, 201901),
                ("COVID", 202002, 202005),
                ("Y2022", 202201, 202212))
        crz = []
        dds = []
        for name, s, e in wins:
            crz.append("%s=%.4f" % (name, navs[e] / navs[_prev(s)] - 1.0))
            pk = navs[_prev(s)]
            dd = 0.0
            for m in sorted(rows):
                if s <= m <= e:
                    pk = max(pk, navs[m])
                    dd = max(dd, 1.0 - navs[m] / pk)
            dds.append("%s=%.4f" % (name, dd))
        log("P3G_CRZ t=%s %s tqqq_months=%d depl=%d"
            % (tag, " ".join(crz), nt, len(depl)))
        log("P3G_CRZD t=%s %s" % (tag, " ".join(dds)))
        if tag == "B":
            d2 = []
            for name, lo, hi in (("2000s", 200301, 200912),
                                 ("2010s", 201001, 201912),
                                 ("2020s", 202001, 202607)):
                a = navs.get(_prev(lo), 1.0)
                d2.append("%s=%.4f" % (name, navs[hi] / a - 1.0))
            log("P3G_DEC2 t=%s %s" % (tag, " ".join(d2)))
    for tag, rows in (("A", rowsA), ("B", rowsB)):
        ae = [abs(rows[m]["r"] - v) for m, v in _OFF_RET9.items()]
        log("P3G_MAE t=%s n=%d mae=%.4f"
            % (tag, len(ae), sum(ae) / len(ae)))
    log("P3G_DUAL_DONE")


def g_run(algo):
    task = str(algo.get_parameter("p3g_task", "p0"))
    if task == "p0":
        _p0(algo)
    elif task == "dual":
        _dual(algo)
    elif task == "pit":
        _pit(algo)
    elif task == "final":
        _final(algo)
    else:
        raise ValueError("unknown p3g_task %r" % task)


# ----------------------------------------------------------------------
# Phase 2A-FINAL probes (p3g_task=final, f_task parameter).
# y2022: Section 3 P0 2022 ledger. p3fr: Section 5 P1 279-month path.
# prov: Section 6 P1 provenance classes. hash: Section 7 checksums.
# OFFAL = official weights x DMS CSV asset columns, frictionless,
# prev-month weights applied to month returns - OUR computation at
# official weights, NOT DMS-reported strategy returns (the CSV has 73
# asset columns only; the only explicit official monthly returns are
# the 9 anchors 202511..202607 in _OFF_RET9; do not fabricate others).
# ----------------------------------------------------------------------


def _p3w(d):
    # Values printed as stored: official-allocation dicts are on the
    # percent scale (100 = 100%); pass _pct(eff) for fraction dicts.
    return ";".join("%s:%.1f" % (k, v)
                    for k, v in sorted(d.items(),
                                       key=lambda kv: -kv[1]))


def _p3cls(col, m):
    """Section 6 provenance class for (asset, month)."""
    if col in ("IWB", "QQQ", "XLE", "IEF", "SHY"):
        return "REAL_ETF"
    if col == "TQQQ":
        return "REAL_ETF" if m >= 201003 else "SYNTHETIC_LEVERAGED"
    if col == "SGOL":
        return "REAL_ETF" if m >= 200909 else "DMS_BACKFILLED_UNVERIFIED"
    if col == "PDBC":
        return "REAL_ETF" if m >= 201411 else "DMS_BACKFILLED_UNVERIFIED"
    if col == "BIL":
        return "REAL_ETF" if m >= 200706 else "DMS_BACKFILLED_UNVERIFIED"
    if col == "DBMF":
        # HFMF column <= 2025-07 (column-wide proven agreement);
        # 2025-08+ actual-per-DMS, QC-side identity unverified.
        return "DMS_CONFIRMED_PROXY"
    if col == "CAOS":
        if m < 201309:
            return "DMS_CONFIRMED_PROXY"  # official IEF substitution
        if m < 202303:
            return "PREDECESSOR_FUND"     # AVOLX era via DMS column
        return "REAL_ETF"
    return "UNAVAILABLE"


def _p3modeb(algo):
    """Mode B seed + replay; returns (rows, rets, cc, off, months,
    offret, offnav)."""
    from catalyst300_p2a3 import _asset_ret
    from catalyst300_p2a3b import _parse, _seed, _replay, _HI
    s5 = _fred_hist(algo, "T5YIE", datetime(2003, 1, 1),
                    datetime(2026, 9, 1)) * 100.0
    tail = {datetime.strptime(k, "%Y%m%d").date(): v
            for k, v in _T5_TAIL.items()}
    db = {ts.date() - timedelta(days=1): float(v)
          for ts, v in zip(s5.index, s5.values)}
    db.update(tail)
    b_dates = sorted(db)
    b_vals = [db[d] for d in b_dates]
    ds, rets, caos_cut = _parse(algo)
    off, bold = combined()
    months = sorted(off)
    xle, ath0, n_prior = _seed(algo, ds)
    algo._t5_dates, algo._t5_vals = b_dates, b_vals
    rows, depl, _, _ = _replay(algo, rets, caos_cut, xle, _HI)
    offret = {}
    offnav = {}
    nav_off = 1.0
    for m in months:
        r_off = sum(v / 100.0 * _asset_ret(rets, caos_cut, k, m)
                    for k, v in off[m].items())
        nav_off *= 1.0 + r_off
        offret[m] = r_off
        offnav[m] = nav_off
    return rows, rets, caos_cut, off, months, offret, offnav


def _p3wdd(navs, s, e):
    """Running-peak max drawdown over s..e, peak anchored at
    navs[prev(s)] (P3G_CRZD convention)."""
    from catalyst300_p2a3b import _prev
    pk = navs[_prev(s)]
    dd = 0.0
    tr = s
    for m in range(s, e + 1):
        v = navs[m]
        if v > pk:
            pk = v
        d = 1.0 - v / pk
        if d > dd:
            dd, tr = d, m
    return dd, tr


def _p3y22(algo):
    from catalyst300_p2a3 import _asset_ret
    from catalyst300_p2a3b import _pct, _prev
    log = algo.log
    rows, rets, cc, off, months, offret, offnav = _p3modeb(algo)
    log("P3H_Y22 conv r=prev_eff_x_ret OFFAL=off_weights_x_DMS_cols; "
        "site CY2022 +21.7pct net-of-costs (DMS hard-stretches table)")
    navb = 1.0
    for m in range(202201, 202213):
        ep = rows[_prev(m)]["eff"]
        r = rows[m]["r"]
        ro = offret[m]
        navb *= 1.0 + r
        log("P3H_Y22M m=%d off=%s effprev=%s r=%+.4f roff=%+.4f "
            "navB=%.4f navOFF=%.4f" % (m, _p3w(off[m]),
                                       _p3w(_pct(ep)), r, ro,
                                       navb, offnav[m]))
    rb = navb - 1.0
    ro_all = offnav[202212] / offnav[202112] - 1.0
    log("P3H_Y22_SUM rB=%+.4f rOFFAL=%+.4f site=+0.217 note="
        "9.20=our_2022win_maxDD 9.67=OFFAL_2022win_maxDD (P23B_CRZS) "
        "- NEITHER is an official return" % (rb, ro_all))
    cols = sorted({k for m in range(202201, 202213)
                   for k in list(off[m]) + list(rows[m]["eff"])})
    for col in cols:
        seq = ",".join("%d:%+.4f" % (m % 100,
                                     _asset_ret(rets, cc, col, m))
                       for m in range(202201, 202213))
        log("P3H_Y22A col=%s cls=%s %s"
            % (col, _p3cls(col, 202206), seq))
    db, tb = _p3wdd({m: rows[m]["nav"] for m in months}, 202201, 202212)
    do, to = _p3wdd(offnav, 202201, 202212)
    log("P3H_Y22_DD ourB=%.4f@%d offal=%.4f@%d (CRZS ours 0.0920 off "
        "0.0967)" % (db, tb, do, to))


def _p3fr(algo):
    from catalyst300_p2a3b import _pct, _prev, _stats
    log = algo.log
    rows, rets, cc, off, months, offret, offnav = _p3modeb(algo)
    log("P3H_FR %d rows: m r roff dbp (|dbp|>=0.5bp only)" % len(months))
    nz = 0
    for m in months:
        dbp = (rows[m]["r"] - offret[m]) * 1e4
        if abs(dbp) >= 0.5:
            nz += 1
            log("P3FR %d %+.4f %+.4f %+.0f"
                % (m, rows[m]["r"], offret[m], dbp))
    log("P3H_FRNZ nonzero=%d zero=%d" % (nz, len(months) - nz))
    ds = [rows[m]["r"] - offret[m] for m in months]
    n = len(ds)
    mae = sum(abs(d) for d in ds) / n
    rmse = (sum(d * d for d in ds) / n) ** 0.5
    mx = max(abs(d) for d in ds)
    ms = sum(ds) / n
    mb = sum(rows[m]["r"] for m in months) / n
    mo = sum(offret[m] for m in months) / n
    cov = sum((rows[m]["r"] - mb) * (offret[m] - mo) for m in months)
    vb = sum((rows[m]["r"] - mb) ** 2 for m in months)
    vo = sum((offret[m] - mo) ** 2 for m in months)
    corr = cov / ((vb * vo) ** 0.5) if vb > 0 and vo > 0 else 0.0
    log("P3H_FRST n=%d mae=%.6f rmse=%.6f maxabs=%.6f meansign=%+.6f "
        "corr=%.4f" % (n, mae, rmse, mx, ms, corr))
    ds23 = [rows[m]["r"] - offret[m] for m in months if m >= 202303]
    log("P3H_FRST23 n=%d mae=%.6f maxabs=%.6f"
        % (len(ds23), sum(abs(d) for d in ds23) / len(ds23),
           max(abs(d) for d in ds23)))
    ae = [(m, abs(rows[m]["r"] - _OFF_RET9[m])) for m in sorted(_OFF_RET9)]
    log("P3H_ANCHOR n=9 mae=%.6f maxabs=%.6f"
        % (sum(e for _, e in ae) / 9, max(e for _, e in ae)))
    navB = rows[months[-1]]["nav"]
    log("P3H_FRNAV b=%.4f offal=%.4f ratio=%.4f"
        % (navB, offnav[months[-1]], navB / offnav[months[-1]]))
    _stats(algo, "B", {m: rows[m]["nav"] for m in months})
    _stats(algo, "OFFAL", offnav)
    yb = {}
    yo = {}
    for y in range(2003, 2027):
        ms_y = [m for m in months if m // 100 == y]
        if not ms_y:
            continue
        pm0 = _prev(ms_y[0])
        yb[y] = rows[ms_y[-1]]["nav"] / rows[pm0]["nav"] - 1.0 \
            if pm0 in rows else rows[ms_y[-1]]["nav"] - 1.0
        pm = _prev(ms_y[0])
        yo[y] = offnav[ms_y[-1]] / offnav[pm] - 1.0 if pm in offnav \
            else offnav[ms_y[-1]] - 1.0
        log("P3H_YR y=%d b=%+.4f o=%+.4f d=%+.2f"
            % (y, yb[y], yo[y], (yb[y] - yo[y]) * 100))
    sites = {"2000s": "+45.3", "2010s": "+32.8", "2020s": "+49.0"}
    for lo, hi, tag in ((2000, 2009, "2000s"), (2010, 2019, "2010s"),
                        (2020, 2026, "2020s")):
        nb = no = 1.0
        cnt = 0
        for y in range(lo, hi + 1):
            if y in yb:
                nb *= 1.0 + yb[y]
                no *= 1.0 + yo[y]
                cnt += 1
        log("P3H_DEC %s n=%d b_ann=%.4f o_ann=%.4f siteDMS=%s"
            % (tag, cnt, nb ** (1.0 / cnt) - 1.0,
               no ** (1.0 / cnt) - 1.0, sites[tag]))
    top = sorted(months,
                 key=lambda m: -abs(rows[m]["r"] - offret[m]))[:10]
    for m in top:
        ep = rows[_prev(m)]["eff"]
        d = rows[m]["r"] - offret[m]
        if any(_p3cls(k, m) == "SYNTHETIC_LEVERAGED" for k in ep):
            cause = "TQQQ_synthetic_pre_201003"
        elif any(k == "CAOS" and 201309 <= m < 202303 for k in ep):
            cause = "CAOS_AVOLX_unverified"
        elif any(k == "DBMF" and m <= 202507 for k in ep):
            cause = "DBMF_equals_HFMF"
        else:
            cause = "conv_friction_residual"
        log("P3H_TOP m=%d d=%+.4f eff=%s cause=%s"
            % (m, d, _p3w(_pct(ep)), cause))
    log("P3H_COVER explicit_official_months=9/279 src=_OFF_RET9; "
        "OFFAL=our-computation-at-official-weights-on-DMS-cols; no DMS "
        "monthly strategy-return series exists (CSV 73 asset cols); "
        "official monthly returns NOT fabricated")


def _p3prov(algo):
    from catalyst300_p2a3b import _prev
    log = algo.log
    rows, rets, cc, off, months, offret, offnav = _p3modeb(algo)
    log("P3H_PC conv additive w(prev_eff)_x_ret linear approx; "
        "share-comparison only")
    wm = {}
    rtc = {}
    gross = 0.0
    tot = 0.0
    for m in months:
        pm = _prev(m)
        if pm not in rows:
            continue
        ep = rows[pm]["eff"]
        gross += sum(ep.values())
        for k, w in ep.items():
            cls = _p3cls(k, m)
            wm[cls] = wm.get(cls, 0.0) + w
            c = w * rets.get(k, {}).get(m, 0.0)
            rtc[cls] = rtc.get(cls, 0.0) + c
            tot += c
    for cls in sorted(wm):
        log("P3H_PC cls=%s wm=%.4f ret=%.4f wm_share=%.4f ret_share=%.4f"
            % (cls, wm[cls], rtc[cls], wm[cls] / gross,
               rtc[cls] / tot if tot else 0.0))
    log("P3H_PC_TOT gross_w=%.4f log_tot=%.4f" % (gross, tot))


def _p3hash(algo):
    import hashlib
    import importlib
    import inspect
    log = algo.log
    mods = ["catalyst300_core", "catalyst300_official_alloc",
            "catalyst300_history", "catalyst300_baseline",
            "catalyst300_p2a2", "catalyst300_p2a3", "catalyst300_p2a3b",
            "catalyst300_p2a3f", "catalyst300_p2a3g",
            "catalyst300_p2b1", "catalyst300_p2b2a", "catalyst300_p2b2b"]
    for name in mods:
        try:
            mod = importlib.import_module(name)
        except ImportError:
            log("P3H_HASH module=%s MISSING" % name)
            continue
        src = inspect.getsource(mod)
        log("P3H_HASH module=%s bytes=%d sha256=%s"
            % (name, len(src.encode("utf-8")),
               hashlib.sha256(src.encode("utf-8")).hexdigest()))
    src = inspect.getsource(type(algo))
    log("P3H_HASH main_class=%s bytes=%d sha256=%s"
        % (type(algo).__name__, len(src.encode("utf-8")),
           hashlib.sha256(src.encode("utf-8")).hexdigest()))
    got = None
    for path in ("main.py", "./main.py"):
        try:
            with open(path) as fh:
                got = (path, fh.read())
        except (IOError, OSError):
            pass
    if got:
        log("P3H_HASH main_file path=%s bytes=%d sha256=%s"
            % (got[0], len(got[1].encode("utf-8")),
               hashlib.sha256(got[1].encode("utf-8")).hexdigest()))
    else:
        log("P3H_HASH main_file UNAVAILABLE in-backtest; fallback="
            "file_size+canonical_backtest_ids")


def _final(algo):
    task = str(algo.get_parameter("f_task", "y2022"))
    algo.log("P3H begin task=%s" % task)
    if task == "y2022":
        _p3y22(algo)
    elif task == "p3fr":
        _p3fr(algo)
    elif task == "prov":
        _p3prov(algo)
    elif task == "hash":
        _p3hash(algo)
    else:
        raise ValueError("unknown f_task %r" % task)
    algo.log("P3H_DONE task=%s" % task)


# RQ3 Part 1 (p3g_task=pit): T5YIE PIT timing validation. REF = Mode B
# series. LAGk = feed delayed k business days (both month-end lookups
# shift; lookup months < 2023 only - in-probe daily data ends 2023-03).
# LAG1M = feed delayed 1 month, full window; lookups needing pre-2003
# obs are structurally unresolved (excluded from flip counts). DMS
# column returns: sensitivity diagnostic, NOT executable NAV.


def _pit(algo):
    log = algo.log
    from catalyst300_p2a3b import _parse, _seed, _replay, _pct, _HI, _prev
    s5 = _fred_hist(algo, "T5YIE", datetime(2003, 1, 1),
                    datetime(2026, 9, 1)) * 100.0
    tail = {datetime.strptime(k, "%Y%m%d").date(): v
            for k, v in _T5_TAIL.items()}
    db = {ts.date() - timedelta(days=1): float(v)
          for ts, v in zip(s5.index, s5.values)}
    db.update(tail)
    b_dates = sorted(db)
    b_vals = [db[d] for d in b_dates]
    log("P3P_REF n=%d span=%s..%s" % (len(b_dates), b_dates[0], b_dates[-1]))
    ds, rets, caos_cut = _parse(algo)
    off, bold = combined()
    months = sorted(off)
    xle, ath0, n_prior = _seed(algo, ds)
    algo._t5_dates, algo._t5_vals = b_dates, b_vals
    rowsR, deplR, _, _ = _replay(algo, rets, caos_cut, xle, _HI)
    _recon(algo, "REF", rowsR, off, months)
    sel = {}
    for m in months:
        pm = _prev(m)
        v, od = _sel(b_dates, b_vals, _month_end(pm))
        sel[m] = (pm, v, od)
    n1 = 0
    for m in months:
        od = sel[m][2]
        if (datetime(m // 100, m % 100, 1).date() - od).days <= 1:
            n1 += 1
    log("P3P_PIT slack_ge1d=all slack_le1d=%d/%d rule=H15_415pmET"
        % (n1, len(months)))
    pos = {d: i for i, d in enumerate(b_dates)}
    lms = set()
    for m in months:
        lms.add(sel[m][0])
        lms.add(_shift(sel[m][0], -3))

    def _runv(tag, d2, skip=()):
        _seed(algo, ds)
        dts = sorted(d2)
        algo._t5_dates, algo._t5_vals = dts, [d2[d] for d in dts]
        r, dp, _, _ = _replay(algo, rets, caos_cut, xle, _HI)
        _recon(algo, tag, r, off, months)
        nd = 0
        for m in months:
            if m in skip:
                continue
            if set(_pct(rowsR[m]["eff"])) != set(_pct(r[m]["eff"])):
                nd += 1
                v0, _ = _sel(b_dates, b_vals, _month_end(sel[m][0]))
                v1, _ = _sel(dts, algo._t5_vals, _month_end(sel[m][0]))
                log("P3P_DV t=%s m=%d lvl_ref=%.3f lvl_var=%.3f "
                    "effR=%s effV=%s" % (tag, m, v0, v1,
                                         _p3w(_pct(rowsR[m]["eff"])),
                                         _p3w(_pct(r[m]["eff"]))))
        nt = sum(1 for m in months if "TQQQ" in r[m]["eff"])
        log("P3P_SUM t=%s eff_diff=%d skip=%d tqqq=%d depl=%d end=%.4f"
            % (tag, nd, len(skip), nt, len(dp), r[months[-1]]["nav"]))
        return r
    for tag, k in (("LAG1", 1), ("LAG2", 2)):
        d2 = dict(db)
        for L in lms:
            _, od = _sel(b_dates, b_vals, _month_end(L))
            if od is not None and od.year < 2023:
                d2[od] = b_vals[pos[od] - k]
        _runv(tag, d2)
    dsel = {sel[m][0]: sel[m][1] for m in months}
    odl = {}
    for L in sorted(lms):
        _, od = _sel(b_dates, b_vals, _month_end(L))
        odl[L] = od
    d3 = dict(db)
    subs = set()
    for L in lms:
        v3 = dsel.get(_prev(L))
        if v3 is None:
            v3 = b_vals[0]
            subs.add(odl[L])
        d3[odl[L]] = v3
    skip = [m for m in months if sel[m][2] in subs
            or odl[_shift(sel[m][0], -3)] in subs]
    log("P3P_L1M subs=%d skip=%s" % (len(subs),
                                     ",".join(str(x) for x in skip)))
    _runv("LAG1M", d3, skip)
    log("P3P_DONE")
