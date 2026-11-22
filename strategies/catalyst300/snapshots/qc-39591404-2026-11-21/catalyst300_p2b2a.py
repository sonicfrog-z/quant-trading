"""Catalyst 300 - Phase 2B RQ2A: managed-futures proxy robustness
(DBMF/HFMF). Preregistered per object-store spec
catalyst300/phase2b_rq2a_spec.txt v1.0 (2026-11-17). Dispatched from
catalyst300_p2b1.b1_run with p2b1_task=p2b2a; run param p2b2a_phase in
{p1, p3, fc}. Initialize replays the frozen Mode B reference (DBMF never
enters signals); a one-shot deferred event near the backtest end fetches
actual ETF histories (in-probe history clips at the sim start). Only the
DBMF return column is ever overridden; eff allocations stay frozen."""

from datetime import datetime, date

from AlgorithmImports import *  # noqa: F401,F403 - DataNormalizationMode

import pandas as pd

from catalyst300_p2a3 import _asset_ret
from catalyst300_p2a3g import _p3modeb
from catalyst300_p2a2 import _DMS_URL, _hist_closes, _monthly
from catalyst300_p2a3b import _ym_range, _prev

_DEFER_DAY = date(2026, 8, 14)
_ETFS = ("DBMF", "FMF", "WTMF", "KMLM", "AHLT", "HFMF")
_B_LO, _B_HI, _C_HI = 201905, 202507, 202607
_LO = 200305
_PRE_HI = 201904
_CRISIS = (("GFC", 200710, 200906), ("DEBT2011", 201103, 201201),
           ("Q4-2018", 201809, 201901), ("COVID", 202002, 202005),
           ("Y2022", 202201, 202212))
_S2W, _S3W = (201309, 201904), (201102, 201904)


class _Deferred(object):
    """One-shot deferred analysis; fires after _DEFER_DAY."""

    def __init__(self, algo):
        self._a = algo
        self._done = False

    def __call__(self):
        if self._done or self._a.time.date() < _DEFER_DAY:
            return
        self._done = True
        _deferred(self._a)


def _act_monthly(cs):
    """{ym:int: monthly return} from daily ADJUSTED closes."""
    r = cs.pct_change().dropna()
    return {int(k[:4] + k[5:7]): float(v) for k, v in _monthly(r)}


def _cmp_series(act, dms, lo, hi, drop=None):
    """Window comparison of two monthly dicts: n, corr, te/bias/max in
    bp, vr, cumulative multiples, top-5 signed diffs. None if none."""
    msv = [m for m in _ym_range(lo, hi)
           if m in act and m in dms and (drop is None or m not in drop)]
    if not msv:
        return None
    a = pd.Series([act[m] for m in msv], index=msv)
    d = pd.Series([dms[m] for m in msv], index=msv)
    df = a - d
    return {"n": len(msv), "corr": float(a.corr(d)),
            "te": float(df.std()) * 1e4, "bias": float(df.mean()) * 1e4,
            "vr": float(a.std() / d.std()) if float(d.std()) > 0 else None,
            "mx": float(df.abs().max()) * 1e4,
            "ma": float((1.0 + a).prod()), "md": float((1.0 + d).prod()),
            "sgn": [(m, float(df[m]) * 1e4) for m, _ in
                    df.abs().nlargest(5).items()]}


def _p1_block(algo, act, dms):
    """Period B/C actual-DBMF-vs-DMS-column stats + integrity gate."""
    for tag, lo, hi in (("B", _B_LO, _B_HI), ("C", 202508, _C_HI)):
        st = _cmp_series(act["DBMF"], dms, lo, hi)
        if st is None:
            algo.log("P2B2A_P1 %s n=0 INTEGRITY_FAIL" % tag)
            continue
        algo.log("P2B2A_P1 %s n=%d corr=%.4f te_bp=%.1f bias_bp=%+.1f "
                 "vr=%.3f maxd_bp=%.1f mult_act=%.4f mult_dms=%.4f"
                 % (tag, st["n"], st["corr"], st["te"], st["bias"],
                    st["vr"], st["mx"], st["ma"], st["md"]))
        for m, d in st["sgn"]:
            algo.log("P2B2A_P1W %s %d diff_bp=%+.1f" % (tag, m, d))
    ok = False
    stb = _cmp_series(act["DBMF"], dms, _B_LO, _B_HI)
    if stb and stb["corr"] >= 0.99 and stb["te"] <= 100.0:
        ok = True
    algo.log("P2B2A_P1_INTEGRITY %s (gate corr>=0.99 te<=100bp)"
             % ("PASS" if ok else "FAIL"))
    algo._b2a_p1_ok = ok
    if stb:
        stx = _cmp_series(act["DBMF"], dms, _B_LO, _B_HI,
                          set(m for m, _ in stb["sgn"][:3]))
        if stx:
            algo.log("P2B2A_P1X B_ex_worst3 n=%d corr=%.4f te_bp=%.1f"
                     " maxd_bp=%.1f" % (stx["n"], stx["corr"],
                                        stx["te"], stx["mx"]))


_FC_DISTS = ((201912, 2.2895, date(2019, 12, 27)),
             (202212, 2.2470, date(2022, 12, 28)))
# Declared DBMF distributions: 2019-12-27 ex $2.2895/sh (0.0360 ordinary
# + 0.9015 ST gains + 1.3520 LT gains) and 2022-12-28 ex $2.2470/sh,
# per sponsor (iMGP) distribution history echoed by mutualfunds.com,
# ycharts, algovestiq and businessquant (4 independent sources).


def _f(v):
    return "NA" if v is None else "%+.4f" % v


def _fc_mret(cs, ym):
    """Month ym close / prior-month-end close - 1 from a daily series."""
    prev_end = cur_end = None
    for ts, v in cs.items():
        k = ts.year * 100 + ts.month
        if k < ym:
            prev_end = float(v)
        elif k == ym:
            cur_end = float(v)
    if prev_end is None or cur_end is None:
        return None
    return cur_end / prev_end - 1.0


def _fc_block(algo, h, act, rets, rows, cc):
    """Stage A RQ2A-FINAL-CHECK: A1 DBMF December-distribution audit,
    A2 canonical QQQ buy-and-hold, A3 S0 multiple-vs-return labels."""
    d = h["DBMF"]
    dr = _hist_closes(algo, ("DBMF",), datetime(2011, 1, 1),
                      datetime(2026, 9, 1),
                      DataNormalizationMode.RAW)["DBMF"]
    # ---- A1: declared distributions vs QC ADJUSTED capture ----
    corr_fix = {}
    for ym, dist, ex in _FC_DISTS:
        raw = _fc_mret(dr, ym)
        adj = act["DBMF"].get(ym)
        yqc = ((1.0 + adj) / (1.0 + raw) - 1.0
               if raw is not None and adj is not None else None)
        pre = dr[dr.index < pd.Timestamp(ex)]
        pex = float(pre.iloc[-1]) if len(pre) else None
        exr = dr[dr.index == pd.Timestamp(ex)]
        cx = float(exr.iloc[0]) if len(exr) else None
        adjx = d[d.index == pd.Timestamp(ex)]
        ax = float(adjx.iloc[0]) if len(adjx) else None
        ydec = dist / cx if cx else None
        tru = ((1.0 + raw) * (1.0 + ydec) - 1.0
               if raw is not None and ydec is not None else None)
        dm = rets["DBMF"].get(ym)
        dtd = tru - dm if tru is not None and dm is not None else None
        if tru is not None:
            corr_fix[ym] = tru
        algo.log("P2B2A_FC1 %d raw=%s adj=%s yqc=%s ydec=%s tru=%s "
                 "dms=%s d_tru_dms=%s" % (ym, _f(raw), _f(adj), _f(yqc),
                                          _f(ydec), _f(tru), _f(dm),
                                          _f(dtd)))
        algo.log("P2B2A_FC2 %d ex=%s raw_prev_ex=%.4f raw_ex=%s "
                 "adj_ex=%s dist_declared=%.4f"
                 % (ym, ex, pex or 0.0, _f(cx), _f(ax), dist))
    # ---- A1b: May 2019 partial-inception month ----
    may = dr[(dr.index >= pd.Timestamp(2019, 5, 1))
             & (dr.index <= pd.Timestamp(2019, 5, 31))]
    act5, dm5 = act["DBMF"].get(201905), rets["DBMF"].get(201905)
    fbc = float(may.iloc[0]) if len(may) else None
    l5c = float(may.iloc[-1]) if len(may) else None
    anch = l5c / (1.0 + dm5) if dm5 is not None and l5c else None
    algo.log("P2B2A_FC3 raw_first_close=%s raw_last5_close=%s "
             "implied_raw_dms_anchor=%s act=%s dms=%s d_bp=%+.1f"
             % (_f(fbc), _f(l5c), _f(anch), _f(act5), _f(dm5),
                (act5 - dm5) * 1e4 if act5 is not None and dm5 is not None
                else 0.0))
    # ---- A2: canonical QQQ buy-and-hold ----
    q = rets["QQQ"]
    mq = [m for m in sorted(q) if _LO <= m <= _C_HI]
    nav, pk, dd = 1.0, 1.0, 0.0
    pk_m = tr_m = ddp_m = mq[0]
    for m in mq:
        nav *= 1.0 + q[m]
        if nav > pk:
            pk, pk_m = nav, m
        if 1.0 - nav / pk > dd:
            dd, tr_m, ddp_m = 1.0 - nav / pk, m, pk_m
    algo.log("P2B2A_FC4 qqq_dms n=%d first=%d last=%d mult=%.4f "
             "mult_minus_1=%.4f cagr=%.4f maxdd_me=%.4f dd_peak=%s "
             "dd_trough=%s"
             % (len(mq), mq[0], mq[-1], nav, nav - 1.0,
                nav ** (12.0 / len(mq)) - 1.0, dd, ddp_m, tr_m))
    hq = _hist_closes(algo, ("QQQ",), datetime(2003, 2, 1),
                      datetime(2026, 9, 1))["QQQ"]
    qm = _act_monthly(hq)
    diffs = sorted(((abs(r - q[m]), m, r, q[m]) for m, r in qm.items()
                    if m in q and _LO <= m <= _C_HI), reverse=True)
    mult_q = 1.0
    for _, m, rq, _ in diffs:
        mult_q *= 1.0 + rq
    w3 = " ".join("%d qc=%+.4f dms=%+.4f" % (m, rq, qd)
                  for _, m, rq, qd in diffs[:3])
    algo.log("P2B2A_FC5 qqq_qc n=%d mult=%.4f cagr=%.4f maxdiff_bp=%.1f "
             "worst[%s]" % (len(diffs), mult_q,
                            mult_q ** (12.0 / len(diffs)) - 1.0,
                            diffs[0][0] * 1e4 if diffs else 0.0, w3))
    ys = " ".join("%d:%.4f" % (ym, (1.0 + act["DBMF"][ym])
                               / (1.0 + _fc_mret(dr, ym)) - 1.0)
                  for ym in (202012, 202112, 202312, 202412, 202512)
                  if ym in act["DBMF"] and _fc_mret(dr, ym) is not None)
    algo.log("P2B2A_FC8 other_dec_yields %s (declared 2020 0.202 "
             "2021 2.677 2023 0.7496 2024 0.8409 2025 1.17)" % ys)

    # ---- A1c: corrected P1 Period-B integrity (QC dividend gaps fixed) ----
    ca = dict(act["DBMF"])
    for ym, t in corr_fix.items():
        ca[ym] = t
    stb = _cmp_series(ca, rets["DBMF"], _B_LO, _B_HI)
    gate = ("PASS" if stb["corr"] >= 0.99 and stb["te"] <= 100.0 else "FAIL")
    algo.log("P2B2A_FC9 corr_actual n=%d corr=%.4f te_bp=%.1f maxd_bp=%.1f "
             "GATE=%s" % (stb["n"], stb["corr"], stb["te"], stb["mx"], gate))
    top3 = set(m for m, _ in stb["sgn"][:3])
    stx = _cmp_series(ca, rets["DBMF"], _B_LO, _B_HI, top3)
    algo.log("P2B2A_FC10 corr_actual_ex3 n=%d corr=%.4f te_bp=%.1f "
             "maxd_bp=%.1f" % (stx["n"], stx["corr"], stx["te"], stx["mx"]))
    # ---- A3: frozen Mode-B S0 - multiple vs return labeling ----
    ms = sorted(rows)
    _, rs0, navs0 = _path(rows, ms, rets, cc)
    st0 = _stats(ms, rs0, navs0)
    algo.log("P2B2A_FC6 s0 n=%d first=%d last=%d mult=%.4f "
             "mult_minus_1=%.4f cagr=%.4f dd=%.4f (mult=canonical)"
             % (len(ms), ms[0], ms[-1], st0["end"], st0["end"] - 1.0,
                st0["cagr"], st0["dd"]))
    algo.log("P2B2A_FC7 convention: canonical figures are terminal NAV "
             "multiples (200305=1.0); RQ1 report quoted mult-1 as x")


def _deferred(algo):
    rows, rets, cc = (algo._b2a_rows, algo._b2a_rets, algo._b2a_cc)
    phase = algo._b2a_phase
    if phase == "rq2b":
        from catalyst300_p2b2b import _rq2b_block
        _rq2b_block(algo, rows, rets, cc)
        return
    s = algo.download(str(algo.get_parameter("p2a2_url", _DMS_URL)))
    lines = s.strip().split("\n")
    algo.log("P2B2A_G5 len=%d cols=%d months=%d"
             % (len(s), lines[0].count(",") + 1, len(lines) - 1))
    hdr = lines[0].split(",")
    hf_raw = {}
    if "HFMF" in hdr:
        i_hf = hdr.index("HFMF")
        for ln in lines[1:]:
            fs = ln.split(",")
            if len(fs) <= i_hf or len(fs[0]) < 7 or fs[0][4] != "-":
                continue
            tok = fs[i_hf].strip()
            if not tok or tok in ("null", "NaN", "nan", "NA"):
                continue
            hf_raw[int(fs[0][:4] + fs[0][5:7])] = float(tok)
        algo.log("P2B2A_HF raw_n=%d" % len(hf_raw))
    else:
        algo.log("P2B2A_HF column absent from CSV")
    db = rets["DBMF"]
    eq, fd = 0, None
    for m in sorted(db):
        if m in hf_raw and abs(db[m] - hf_raw[m]) <= 1e-12:
            eq += 1
        elif fd is None:
            fd = m
    algo.log("P2B2A_EQ dbmf_eq_hfmf=%d dbmf_n=%d hfmf_n=%d first_diff=%s"
             % (eq, len(db), len(hf_raw), fd))
    h = _hist_closes(algo, _ETFS, datetime(2011, 1, 1),
                     datetime(2026, 9, 1))
    act = {}
    for t in _ETFS:
        cs = h[t]
        m = _act_monthly(cs)
        act[t] = m
        algo.log("P2B2A_ETF %s first=%s last=%s n=%d mfirst=%d mlast=%d"
                 % (t, cs.index[0].date(), cs.index[-1].date(), len(cs),
                    min(m), max(m)))
    dms = rets["DBMF"]
    fdb = h["DBMF"].index[0].date()
    ldb = h["DBMF"].index[-1].date()
    ok4 = (fdb <= date(2019, 5, 31)
           and ldb >= date(2026, 7, 31))
    algo.log("P2B2A_G4 dbmf_first=%s dbmf_last=%s %s"
             % (fdb, ldb, "PASS" if ok4 else "FAIL"))
    algo._b2a_g4_ok = ok4
    if phase == "fc":
        _fc_block(algo, h, act, rets, rows, cc)
        algo.log("P2B2A_DONE phase=fc")
        return
    _p1_block(algo, act, dms)
    for t, lo in (("FMF", 201309), ("WTMF", 201102), ("KMLM", 202012),
                  ("AHLT", 202308), ("HFMF", 202507)):
        st = _cmp_series(act[t], dms, lo, _C_HI)
        if st:
            algo.log("P2B2A_ALT %s n=%d corr=%.4f te_bp=%.1f "
                     "bias_bp=%+.1f" % (t, st["n"], st["corr"],
                                        st["te"], st["bias"]))
    if phase != "p3":
        algo.log("P2B2A_DONE phase=p1")
        return
    _p3_block(algo, rows, rets, cc, act, dms)
    algo.log("P2B2A_DONE phase=p3")


def _stats(ms, rs, navs):
    """Full-window stats from monthly returns + nav list."""
    n = len(ms)
    cagr = navs[-1] ** (12.0 / n) - 1.0
    pk, ddmax = 1.0, 0.0
    for v in navs:
        pk = max(pk, v)
        ddmax = max(ddmax, 1.0 - v / pk)
    cum, w12 = [1.0], 1.0
    cur = 1.0
    for r in rs:
        cur *= 1.0 + r
        cum.append(cur)
    for i in range(12, n + 1):
        w12 = min(w12, cum[i] / cum[i - 12])
    vol = float(pd.Series(rs).std()) * (12.0 ** 0.5)
    return {"end": navs[-1], "cagr": cagr, "dd": ddmax, "w12": w12 - 1.0,
            "vol": vol}


def _wret(rows, rets, cc, lo, hi):
    x = 1.0
    for m in _ym_range(lo, hi):
        if m not in rows:
            continue
        r = sum(w * _asset_ret(rets, cc, k, m)
                for k, w in rows[m]["eff"].items())
        x *= 1.0 + r
    return x - 1.0


def _crisis(rows, rets, cc, navs_by_m):
    out = []
    for nm, s, e in _CRISIS:
        pk = navs_by_m[_prev(s)]
        v, dd = pk, 0.0
        for m in _ym_range(s, e):
            if m not in navs_by_m:
                continue
            v = max(v, navs_by_m[m])
            dd = max(dd, 1.0 - navs_by_m[m] / v)
        out.append((nm, _wret(rows, rets, cc, s, e), dd))
    return out


def _path(rows, ms, rets, cc):
    nav, navs, rs = 1.0, [], []
    for m in ms:
        r = sum(w * _asset_ret(rets, cc, k, m)
                for k, w in rows[m]["eff"].items())
        nav *= 1.0 + r
        navs.append(nav)
        rs.append(r)
    return dict((m, navs[i]) for i, m in enumerate(ms)), rs, navs


def _p3_block(algo, rows, rets, cc, act, dms):
    ms = sorted(rows)
    g1 = 0.0
    for m in ms:
        r = sum(w * _asset_ret(rets, cc, k, m)
                for k, w in rows[m]["eff"].items())
        g1 = max(g1, abs(r - rows[m]["r"]))
    algo.log("P2B2A_G1 max_abs_r_diff=%.3e %s"
             % (g1, "PASS" if g1 <= 1e-9 else "FAIL"))
    nmv0, rs0, navs0 = _path(rows, ms, rets, cc)
    st0 = _stats(ms, rs0, navs0)
    algo.log("P2B2A_S0 end=%.4f cagr=%.4f dd=%.4f w12=%.4f vol=%.4f"
             % (st0["end"], st0["cagr"], st0["dd"], st0["w12"],
                st0["vol"]))
    pre = [m for m in _ym_range(_LO, _PRE_HI) if m in dms]
    msb = [m for m in _ym_range(_B_LO, _B_HI) if m in dms]
    bdec = sum(act["DBMF"][m] - dms[m] for m in msb
               if m in act["DBMF"]) / max(1, len(msb))
    ovs = {
        "S1": dict((m, act["DBMF"][m]) for m in msb if m in act["DBMF"]),
        "S1c": dict((m, act["DBMF"][m]) for m in _ym_range(_B_LO, _C_HI)
                    if m in act["DBMF"]),
        "S2": dict((m, act["FMF"][m]) for m in _ym_range(_S2W[0],
                                                         _S2W[1])
                   if m in act["FMF"]),
        "S3": dict((m, act["WTMF"][m]) for m in _ym_range(_S3W[0],
                                                          _S3W[1])
                   if m in act["WTMF"]),
        "S4": dict((m, dms[m] - 0.008333) for m in pre),
        "S4b": dict((m, dms[m] - bdec) for m in pre),
        "S5": dict((m, rets["BIL"][m]) for m in rets["BIL"]),
        "S5a": dict((m, rets["BIL"][m]) for m in pre
                    if m in rets["BIL"])}
    wins = {"S1": (_B_LO, _B_HI), "S1c": (_B_LO, _C_HI), "S2": _S2W,
            "S3": _S3W, "S4": (_LO, _PRE_HI), "S4b": (_LO, _PRE_HI),
            "S5": (_LO, _C_HI), "S5a": (_LO, _PRE_HI)}
    res = {}
    for nm in ("S1", "S1c", "S2", "S3", "S4", "S4b", "S5", "S5a"):
        ov = ovs[nm]
        lo, hi = wins[nm]
        span = [m for m in _ym_range(lo, hi) if m in dms]
        miss = [m for m in span if m not in ov]
        sr = dict(rets)
        sr["DBMF"] = dict(dms)
        sr["DBMF"].update(ov)
        nmv, rs, navs = _path(rows, ms, sr, cc)
        st = _stats(ms, rs, navs)
        contrib = sum(rows[m]["eff"].get("DBMF", 0.0) * sr["DBMF"][m]
                      for m in ms if m in sr["DBMF"])
        res[nm] = {"st": st, "miss": miss, "sr": sr, "nmv": nmv}
        algo.log("P2B2A_SC %s nchg=%d miss=%d end=%.4f cagr=%.4f dd=%.4f "
                 "w12=%.4f vol=%.4f contrib=%.4f"
                 % (nm, len(ov), len(miss), st["end"], st["cagr"],
                    st["dd"], st["w12"], st["vol"], contrib))
    for nm in ("S1", "S1c", "S2", "S3", "S4", "S4b", "S5", "S5a"):
        st = res[nm]["st"]
        algo.log("P2B2A_D %s dCAGR_pp=%+.3f dDD_pp=%+.3f"
                 % (nm, (st["cagr"] - st0["cagr"]) * 100.0,
                    (st["dd"] - st0["dd"]) * 100.0))
    cz0 = _crisis(rows, rets, cc, nmv0)
    for nm2, r, dd in cz0:
        algo.log("P2B2A_CZ0 %s ret=%.4f dd=%.4f" % (nm2, r, dd))
    for nm in ("S1", "S1c", "S2", "S3", "S4", "S4b", "S5", "S5a"):
        for nm2, r, dd in _crisis(rows, res[nm]["sr"], cc,
                                  res[nm]["nmv"]):
            algo.log("P2B2A_CZ %s %s ret=%.4f dd=%.4f" % (nm, nm2, r, dd))
    q = 1.0
    for m in ms:
        q *= 1.0 + rets["QQQ"][m]
    algo.log("P2B2A_QQQ qbh_mult=%.4f qbh_cagr=%.4f"
             % (q, q ** (12.0 / len(ms)) - 1.0))
    d_c = dict((nm2, r) for nm2, r, _ in cz0)
    v1 = True
    for x in ("S1", "S1c"):
        st = res[x]["st"]
        if (abs(st["cagr"] - st0["cagr"]) >= 0.01
                or abs(st["dd"] - st0["dd"]) >= 0.02):
            v1 = False
        for nm2, r, _ in _crisis(rows, res[x]["sr"], cc, res[x]["nmv"]):
            if abs(r - d_c[nm2]) >= 0.02:
                v1 = False
    v2 = [abs(res[x]["st"]["cagr"] - st0["cagr"]) for x in
          ("S4", "S4b", "S5a")]
    any_v2a = any(d >= 0.02 for d in v2)
    hi_v2a = any(0.01 <= d < 0.02 for d in v2)
    if algo._b2a_p1_ok is False or algo._b2a_g4_ok is False:
        vd = "INCONCLUSIVE"
    elif not v1 or any_v2a:
        vd = "FRAGILE"
    elif hi_v2a:
        vd = "CONDITIONALLY_ROBUST"
    else:
        vd = "ROBUST"
    algo.log("P2B2A_VERDICT p1_ok=%s g4_ok=%s v1=%s v2a_deltas_pp=%s verdict=%s"
             % (algo._b2a_p1_ok, algo._b2a_g4_ok, v1,
                ",".join("%+.3f" % (d * 100.0) for d in v2), vd))


def b2a_run(algo):
    rows, rets, cc, off, months, offret, offnav = _p3modeb(algo)
    algo._b2a_rows = rows
    algo._b2a_rets = rets
    algo._b2a_cc = cc
    algo._b2a_off = off
    algo._b2a_months = months
    algo._b2a_offret = offret
    algo._b2a_offnav = offnav
    algo._b2a_phase = str(algo.get_parameter("p2b2a_phase", "p1"))
    algo._b2a_p1_ok = None
    algo._b2a_g4_ok = None
    algo.log("P2B2A_INIT rows=%d phase=%s"
             % (len(rows), algo._b2a_phase))
    algo.schedule.on(algo.date_rules.every_day(),
                     algo.time_rules.at(20, 0), _Deferred(algo))
