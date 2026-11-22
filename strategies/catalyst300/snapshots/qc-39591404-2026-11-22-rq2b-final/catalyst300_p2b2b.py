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
    if phase == "p2part2":
        _p2part2_block(algo, rows, rets, cc)
        return
    if phase == "p2part3":
        _p2part3_block(algo, rows, rets, cc)
        return
    if phase == "prov":
        _prov(algo, rows, rets, cc)
    else:
        act, me_bil, dgs, _ = _data(algo)
        cash, _, _ = _cash(me_bil, dgs)
        _scen(algo, rows, rets, cc, act, cash)


# ----------------------------------------------------------------------
# RQ2B-FINAL Part 2: IEF vs AVOLX historical performance attribution
# (rq2b_phase=p2part2). Four-cell counterfactual on the frozen Mode B
# engine path. Period A = 200305..201308 (IEF proxy era), Period B =
# 201309..202302 (unverified DMS-predecessor era). Cells: A0B0 =
# original (S0), A1B0 = cash Period A (S1), A0B1 = original A + cash B
# (the deliverable), A1B1 = cash in both (S5). Baselines are reproduced
# first and gated against the canonical SCEN2 run R-P2B2B-SCEN2
# f016a7ae94d18090122dcf7792bb2334; A0B1 is computed only when every
# gate passes. Interpretation guard: cash replacement quantifies how
# much the replication's headline return leans on the unverifiable DMS
# CAOS-predecessor column; it is NOT proof that the AVOLX returns were
# invalid. Zero orders; the RQ2B FRAGILE verdict is untouched - this
# block never calls _scen and never rewrites its defs.
# ----------------------------------------------------------------------

import math

_P2_S1_END = 2297.0253   # SCEN2 S1 terminal wealth (reproduction gate)
_P2_S5_END = 1775.7420   # SCEN2 S5 terminal wealth (reproduction gate)


def _p2part2_block(algo, rows, rets, cc):
    """Part 2 driver: four-cell IEF/AVOLX attribution, zero orders."""
    log = algo.log
    log("P2P2_INIT cells=A0B0,A1B0,A0B1,A1B1 A=%d-%d B=%d-%d"
        % (_A_LO, _A_HI, _B2_LO, _B2_HI))
    _act, me_bil, dgs, _hq = _data(algo)
    cash, n_dgs, n_bil = _cash(me_bil, dgs)
    log("P2P2_CASH n=%d bil=%d dgs=%d" % (len(cash), n_bil, n_dgs))
    ms = sorted(rows)
    nmv_by, rsr_by, st_by, sr_by = {}, {}, {}, {}
    defs = {
        "A0B0": ({}, {}),
        "A1B0": (_ov(cash, _A_LO, _A_HI), {}),
        "A1B1": (_ov(cash, _A_LO, _A_HI), _ov(cash, _B2_LO, _B2_HI)),
    }

    def _run(cell, ova, ovb):
        ma = [m for m in _ym_range(_A_LO, _A_HI) if m not in ova]
        mb = [m for m in _ym_range(_B2_LO, _B2_HI) if m not in ovb]
        sr = _scen_rets(rets, ova, ovb)
        sr_by[cell] = sr
        nmv, rs, navs = _path(rows, ms, sr, cc)
        nmv_by[cell] = nmv
        rsr_by[cell] = dict(zip(ms, rs))
        st_by[cell] = _stats(ms, rs, navs)
        st = st_by[cell]
        log("P2P2_CELL %s nA=%d missA=%d nB=%d missB=%d end=%.4f "
            "cagr=%.4f dd=%.4f w12=%.4f vol=%.4f"
            % (cell, len(ova), len(ma), len(ovb), len(mb), st["end"],
               st["cagr"], st["dd"], st["w12"], st["vol"]))

    for cell in defs:
        _run(cell, *defs[cell])
    dnav = max(abs(nmv_by["A0B0"][m] - rows[m]["nav"]) for m in ms)
    ok0 = dnav < 1e-9 and len(ms) == 279
    log("P2P2_ID0 dnav=%.3e months=%d %s"
        % (dnav, len(ms), "PASS" if ok0 else "FAIL"))
    ds1 = abs(st_by["A1B0"]["end"] - _P2_S1_END)
    ok1 = ds1 <= 2e-4
    log("P2P2_IDS1 diff=%.6f %s" % (ds1, "PASS" if ok1 else "FAIL"))
    ds5 = abs(st_by["A1B1"]["end"] - _P2_S5_END)
    ok5 = ds5 <= 2e-4
    log("P2P2_IDS5 diff=%.6f %s" % (ds5, "PASS" if ok5 else "FAIL"))
    if not (ok0 and ok1 and ok5):
        log("P2P2_VERDICT gates=FAIL A0B1=NOT_COMPUTED")
        log("P2P2_DONE")
        return
    # Deliverable cell: original Period A + cash Period B; same return
    # sources, weights, drift handling and portfolio accounting as the
    # reproduced baselines.
    ovb1 = _ov(cash, _B2_LO, _B2_HI)
    defs["A0B1"] = ({}, ovb1)
    _run("A0B1", {}, ovb1)
    for cell in defs:
        sr = sr_by[cell]
        nI = sum(1 for m in sr["IEF"]
                 if abs(sr["IEF"][m] - rets["IEF"].get(m, 0.0)) > 1e-12)
        nC = sum(1 for m in sr["CAOS"]
                 if abs(sr["CAOS"][m] - rets["CAOS"].get(m, 0.0)) > 1e-12)
        outI = sum(1 for m in sr["IEF"]
                   if abs(sr["IEF"][m] - rets["IEF"].get(m, 0.0)) > 1e-12
                   and not (_A_LO <= m <= _A_HI))
        outC = sum(1 for m in sr["CAOS"]
                   if abs(sr["CAOS"][m] - rets["CAOS"].get(m, 0.0)) > 1e-12
                   and not (_A_LO <= m <= _B2_HI))
        nO = sum(1 for c in sr if c not in ("IEF", "CAOS")
                 for m in sr[c]
                 if abs(sr[c][m] - rets[c].get(m, 0.0)) > 1e-12)
        log("P2P2_IDCOL %s nI=%d nC=%d outI=%d outC=%d nO=%d"
            % (cell, nI, nC, outI, outC, nO))
    dpost = 0.0
    for cell in ("A1B0", "A0B1", "A1B1"):
        for m in ms:
            if m >= _C2_LO:
                dpost = max(dpost,
                            abs(rsr_by[cell][m] - rsr_by["A0B0"][m]))
    log("P2P2_IDPOST dpost=%.3e %s"
        % (dpost, "PASS" if dpost == 0.0 else "FAIL"))
    e0 = st_by["A0B0"]["end"]
    eA = st_by["A1B0"]["end"]
    eB = st_by["A0B1"]["end"]
    eAB = st_by["A1B1"]["end"]
    c0 = st_by["A0B0"]["cagr"]
    cA = st_by["A1B0"]["cagr"]
    cB = st_by["A0B1"]["cagr"]
    cAB = st_by["A1B1"]["cagr"]
    fx = {
        "A": (cA - c0, math.log(eA) - math.log(e0)),
        "B": (cB - c0, math.log(eB) - math.log(e0)),
        "Bc": (cAB - cA, math.log(eAB) - math.log(eA)),
        "AB": (cAB - c0, math.log(eAB) - math.log(e0)),
        "IX": (cAB - cA - cB + c0,
               math.log(eAB) - math.log(eA) - math.log(eB)
               + math.log(e0)),
    }
    log("P2P2_EFF_CAGR " + " ".join("%s=%+.3fpp" % (k, v[0] * 100.0)
                                    for k, v in fx.items()))
    log("P2P2_EFF_LOGEND " + " ".join("%s=%+.4f" % (k, v[1])
                                      for k, v in fx.items()))
    sxa = 0.5 * (fx["A"][0] + (fx["AB"][0] - fx["B"][0]))
    sxb = 0.5 * (fx["B"][0] + fx["Bc"][0])
    log("P2P2_SHAP metric=CAGR SxA=%.3fpp SxB=%.3fpp closure=%.2epp"
        % (sxa * 100.0, sxb * 100.0,
           abs(sxa + sxb - fx["AB"][0]) * 100.0))
    sxa = 0.5 * (fx["A"][1] + (fx["AB"][1] - fx["B"][1]))
    sxb = 0.5 * (fx["B"][1] + fx["Bc"][1])
    log("P2P2_SHAP metric=LOGEND SxA=%.4f SxB=%.4f closure=%.2e"
        % (sxa, sxb, abs(sxa + sxb - fx["AB"][1])))
    log("P2P2_IXMAX cagr=%.3fpp logend=%.4f"
        % (abs(fx["IX"][0]) * 100.0, abs(fx["IX"][1])))
    qm = 1.0
    for m in ms:
        qm *= 1.0 + rets["QQQ"].get(m, 0.0)
    log("P2P2_QQQ mult=%.4f" % qm)
    order = ("A0B0", "A1B0", "A0B1", "A1B1")
    log("P2P2_QQQ_RATIO " + " ".join(
        "%s=%.4f" % (cell, st_by[cell]["end"] / qm) for cell in order))
    log("P2P2_REL_TO_A0B0 " + " ".join(
        "%s=%.4f" % (cell, st_by[cell]["end"] / e0) for cell in order))
    log("P2P2_VERDICT gates=PASS cells=4 a0b1_end=%.4f" % eB)
    log("P2P2_DONE")


# ----------------------------------------------------------------------
# RQ2B-FINAL Part 3: crisis-window risk audit + 2022 reconciliation
# (rq2b_phase=p2part3). Zero-order reuse of the frozen Mode B engine.
# Six cells: S0/S1/S2/S3/S5/A0B1, gated against the canonical SCEN2 and
# Part 2 runs before any crisis metric is reported. Event-window max
# month-end drawdowns use _wdd (running peak anchored at navs[prev of
# window start]) - NOT comparable to the full-history maxDD, and no
# daily or intraday drawdowns are inferred from monthly data. Crisis
# windows are the banked _CRISIS set plus the narrower GFC ledger
# window _S4W (200809-200905) used by the P5 month-by-month ledger.
# Recovery convention: first month-end strictly after the window whose
# NAV is at or above the event peak (anchor plus in-window high).
# ----------------------------------------------------------------------
_P3_ENDS = {"S1": 2297.0253, "S2": 2390.5719, "S3": 3162.8233,
            "S5": 1775.7420, "A0B1": 2130.1729}


def _p2part3_block(algo, rows, rets, cc):
    log = algo.log
    log("P2P3_INIT")
    act, me_bil, dgs, _ = _data(algo)
    cash, _, _ = _cash(me_bil, dgs)
    ova1 = _ov(cash, _A_LO, _A_HI)
    ovb1 = _ov(cash, _B2_LO, _B2_HI)
    defs = {"S0": ({}, {}), "S1": (ova1, {}),
            "S2": (_ov(act["SHY"], _A_LO, _A_HI), {}),
            "S3": (_ov(act["TLT"], _A_LO, _A_HI), {}),
            "S5": (ova1, ovb1), "A0B1": ({}, ovb1)}
    order = ("S0", "S1", "S2", "S3", "S5", "A0B1")
    ms = sorted(rows)
    nmv, sr, st = {}, {}, {}
    for cell in order:
        s_r = _scen_rets(rets, *defs[cell])
        n, rs, nv = _path(rows, ms, s_r, cc)
        nmv[cell], sr[cell], st[cell] = n, s_r, _stats(ms, rs, nv)
        v = st[cell]
        log("P2P3_CELL %s end=%.4f cagr=%.4f dd=%.4f w12=%.4f vol=%.4f"
            % (cell, v["end"], v["cagr"], v["dd"], v["w12"], v["vol"]))
    dnav = max(abs(nmv["S0"][m] - rows[m]["nav"]) for m in ms)
    g0ok = dnav < 1e-9 and len(ms) == 279
    ok = g0ok
    log("P2P3_GATE S0 dnav=%.1e months=%d %s"
        % (dnav, len(ms), "PASS" if g0ok else "FAIL"))
    for cell in order[1:]:
        d = abs(st[cell]["end"] - _P3_ENDS[cell])
        log("P2P3_GATE %s end=%.4f diff=%.6f %s"
            % (cell, st[cell]["end"], d, "PASS" if d <= 2e-4 else "FAIL"))
        ok = ok and d <= 2e-4
    if not ok:
        log("P2P3_VERDICT gates=FAIL audit=NOT_COMPUTED")
        log("P2P3_DONE")
        return
    wins = list(_CRISIS) + [("GFC_LEDGER_200809_200905", _S4W[0], _S4W[1])]
    for nm, s, e in wins:
        wms = _ym_range(s, e)
        slot = sum(1 for m in wms if rows[m]["eff"].get("CAOS", 0.0)
                   + rows[m]["eff"].get("IEF", 0.0) > 1e-12)
        wm = sum(rows[m]["eff"].get("CAOS", 0.0)
                 + rows[m]["eff"].get("IEF", 0.0) for m in wms)
        sa = sum(1 for m in wms if m <= _A_HI)
        sb = sum(1 for m in wms if _B2_LO <= m <= _B2_HI)
        sc = sum(1 for m in wms if m >= _C2_LO)
        log("P2P3_WIN %s %d_%d months=%d caos_slot_months=%d "
            "caos_weight_months=%.3f srcA_IEF=%d srcB_DMS=%d srcC_CAOS=%d"
            % (nm, s, e, len(wms), slot, wm, sa, sb, sc))
        c0 = _wret(rows, sr["S0"], cc, s, e)
        d0 = _wdd(nmv["S0"], s, e)
        for cell in order:
            cum = _wret(rows, sr[cell], cc, s, e)
            dd = _wdd(nmv[cell], s, e)
            pk = nmv[cell][_prev(s)]
            for m in wms:
                pk = max(pk, nmv[cell][m])
            rec = next((str(m) for m in ms if m > e
                        and nmv[cell][m] >= pk), "NA")
            log("P2P3_CRZ %s %s cum=%+.4f dd=%.4f dcum=%+.4f ddd=%+.4f "
                "rec=%s" % (nm, cell, cum, dd, cum - c0, dd - d0, rec))
    log("P2P3_RECON 2022: banked Y2022 window = 202201_202212 (_CRISIS)")
    for cell in ("S0", "S5", "A0B1"):
        cy = _wret(rows, sr[cell], cc, 202201, 202212)
        evd = _wdd(nmv[cell], 202201, 202212)
        row = " ".join("%d=%+.4f" % (m, _wret(rows, sr[cell], cc, m, m))
                       for m in _ym_range(202201, 202212))
        log("P2P3_M2022 %s %s" % (cell, row))
        log("P2P3_Y22 %s CY2022_202201_202212 cum=%+.4f "
            "EVDD_202201_202212=%.4f" % (cell, cy, evd))
    log("P2P3_VERDICT gates=PASS cells=6")
    log("P2P3_DONE")






