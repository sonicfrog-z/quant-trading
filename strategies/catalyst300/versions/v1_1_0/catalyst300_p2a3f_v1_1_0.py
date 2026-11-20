"""Catalyst 300 Phase 2A-3F: seven-month mismatch forensics (validation-only).

p3f - verifies the P1b 7-month mismatch inventory against the freshly
replayed P1b ledger, then for each mismatch month dumps the complete
decision-path diagnostics (decision month, official implied regime cell,
T5YIE observation values/dates under five sampling conventions, weighted
momentum components, IWB vs SMA8, QQQ ATH/drawdown, FSM state, drifted
weights), the direct monthly return impact on common DMS columns, and
the Path-B official-allocation counterfactual (official drifted weights
substituted at the seven months only; every other month uses the
strategy's own effective targets under the documented monthly-reset
recon convention; signals are market-data-only so subsequent holdings
are unchanged). Never subscribes, never orders, never touches the
frozen v1.0.0 trading rules. Dispatched with p2a2_task=p3f.
"""

__version__ = "0.1.0"

from bisect import bisect_right
from datetime import date, timedelta

from AlgorithmImports import *  # noqa: F401,F403 - Resolution, Fred

from catalyst300_p2a2 import _ym_range
from catalyst300_p2a3 import _asset_ret
from catalyst300_official_alloc import combined, _OFF_RET9
from catalyst300_p2a3b import (_parse, _seed, _replay, _prev, _frac,
                               _pct, _ostr, _stats, _blocks, _drift_rows,
                               _HI)

_MM7 = (200509, 201106, 201107, 201212, 201407, 201806, 201808)
_CTX = ((200509, 200504, 200512), (201212, 201109, 201302),
        (201106, 201104, 201108), (201407, 201405, 201408),
        (201806, 201805, 201807), (201808, 201807, 201809))


def _back(m, k):
    for _ in range(k):
        m = _prev(m)
    return m


def _t5_ats(algo, y, mo):
    def at(ref):
        i = bisect_right(algo._t5_dates, ref)
        return algo._t5_vals[i - 1], algo._t5_dates[i - 1]
    e = date(y + (mo == 12), 1 if mo == 12 else mo + 1, 1) - timedelta(days=1)
    pe = date(y, mo, 1) - timedelta(days=1)
    obs = [v for dd, v in zip(algo._t5_dates, algo._t5_vals)
           if dd.year == y and dd.month == mo]
    t_end, d_end = at(e)
    t_mid, _ = at(date(y, mo, 15))
    t_str, _ = at(date(y, mo, 1))
    t_pev, _ = at(pe)
    return {"end": (t_end, d_end), "mid": t_mid, "start": t_str,
            "prev": t_pev, "avg": sum(obs) / len(obs) if obs else None}


def _implied_cell(o):
    ks = set(o)
    if ks == {"XLE"}:
        return "up-above-rising"
    if ks in ({"QQQ"}, {"TQQQ"}):
        return "up-below(rising-irrelevant)"
    if ks in ({"XLE", "QQQ"}, {"XLE", "TQQQ"}):
        return "up-above-falling"
    if ks == {"SGOL", "PDBC", "DBMF"}:
        return "down-above-rising"
    if ks == {"SGOL", "PDBC", "DBMF", "CAOS"}:
        return "down-above-falling"
    if ks == {"CAOS"}:
        return "down-below"
    return "other:" + ",".join(sorted(ks))


def f_run(algo):
    algo.log("P23F begin v%s" % __version__)
    ds, rets, caos_cut = _parse(algo)
    xle, ath0, n_prior = _seed(algo, ds)
    off, bold = combined()
    months = sorted(off)
    rows, depl, tgt_hist, agg = _replay(algo, rets, caos_cut, xle, _HI)

    # ---- A. inventory verification vs the P1b ledger ----
    mm = [m for m in months if set(off[m]) != set(rows[m]["eff"])]
    algo.log("F23_INV n_mm=%d list=%s match_P1b=%s"
             % (len(mm), ",".join(map(str, mm)), str(tuple(mm) == _MM7)))
    # corrected deploy-signal census (seg start = _prev(first held month))
    otqq = [m for m in months if "TQQQ" in off[m]]
    sigs = dict((d[0], d[1]) for d in depl)
    nok = 0
    for b in _blocks(otqq):
        s = _prev(b[0])
        ok = s in sigs and (sigs[s] == b[-1]
                            if sigs[s] else False)
        # ours exit sig = sigs[s]; official block ends at last held month;
        # our exit sig equals the last held month of the matching deployment
        nok += 1 if s in sigs else 0
        algo.log("F23_SEG sig=%d held=%d..%d ours_deploy=%s ours_exit=%s"
                 % (s, b[0], b[-1], "yes" if s in sigs else "NO",
                    str(sigs.get(s))))
    algo.log("F23_SEG_SUM blocks=%d sig_matched=%d" % (len(_blocks(otqq)), nok))

    # ---- B/C. decision-path forensics per mismatch month ----
    iwb, qqq, bil = (algo._me_closes["IWB"], algo._me_closes["QQQ"],
                     algo._me_closes["BIL"])
    dr = _drift_rows(rows, rets, caos_cut)
    for m in _MM7:
        d = _prev(m)  # decision month-end that set the m holdings
        row = rows[m]
        y, mo = divmod(d, 100)
        tv = _t5_ats(algo, y, mo)
        ry, rmo = divmod(_back(d, 3), 100)
        tvr = _t5_ats(algo, ry, rmo)
        qw = 0.25 * (qqq[d] / qqq[_back(d, 1)] - 1.0) \
            + 0.25 * (qqq[d] / qqq[_back(d, 3)] - 1.0) \
            + 0.50 * (qqq[d] / qqq[_back(d, 6)] - 1.0)
        bw = 0.25 * (bil[d] / bil[_back(d, 1)] - 1.0) \
            + 0.25 * (bil[d] / bil[_back(d, 3)] - 1.0) \
            + 0.50 * (bil[d] / bil[_back(d, 6)] - 1.0)
        sma8 = sum(iwb[_back(d, k)] for k in range(8)) / 8.0
        ath = max(v for k, v in qqq.items() if k <= d)
        algo.log("F23_M ym=%d dec=%d off=%s ours=%s dr_ours=%s cell=%s "
                 "g%dl%dr%d impl_off=%s q=%.4f b=%.4f marg=%.4f "
                 "iwb=%.3f sma8=%.3f qqq=%.3f ath=%.3f dd_check=%.3f "
                 "sl=%s/%d tr=%s cba=%d"
                 % (m, d, _ostr(off[m]), _ostr(_pct(row["eff"])),
                    _ostr(_pct(dr[m])), row["cell"], row["g"], row["l"],
                    row["rs"], _implied_cell(off[m]), qw, bw, qw - bw,
                    iwb[d], sma8, qqq[d], ath,
                    (ath - qqq[d]) / ath, row["sl"], row["sm"],
                    row["tr"] or "-", row["cba"]))
        algo.log("F23_T5 dec=%d end=%.3f@%s mid=%.3f avg=%.3f start=%.3f "
                 "prev=%.3f | refmo=%d end=%.3f@%s mid=%.3f avg=%.3f "
                 "start=%.3f prev=%.3f"
                 % (d, tv["end"][0], tv["end"][1], tv["mid"], tv["avg"],
                    tv["start"], tv["prev"], _back(d, 3), tvr["end"][0],
                    tvr["end"][1], tvr["mid"], tvr["avg"], tvr["start"],
                    tvr["prev"]))
        r_offc = sum(v / 100.0 * _asset_ret(rets, caos_cut, k, m)
                     for k, v in off[m].items())
        cols = sorted(set(off[m]) | set(rows[m]["eff"]))
        algo.log("F23_IMP ym=%d r_ours=%+.4f r_offc=%+.4f diff=%+.4f "
                 "cols[%s]"
                 % (m, row["r"], r_offc, row["r"] - r_offc,
                    " ".join("%s=%+.4f" % (k, _asset_ret(rets, caos_cut,
                                                          k, m))
                             for k in cols)))

    # ---- FSM / decision context around each cluster (param-gated) ----
    if str(algo.GetParameter("p3f_fsm") or "1") == "1":
        for center, lo, hi in _CTX:
            for m in _ym_range(lo, hi):
                r = rows[m]
                algo.log("F23_FSM ym=%d c=%d off=%s ours=%s g%dl%dr%d "
                         "t5=%.2f/%.2f q=%.3f b=%.3f qqdd=%.3f sl=%s/%d tr=%s"
                         % (m, center, _ostr(off[m]), _ostr(_pct(r["eff"])),
                            r["g"], r["l"], r["rs"], r["t5"], r["t5r"],
                            r["q"], r["b"], r["qqdd"], r["sl"], r["sm"],
                            r["tr"] or "-"))

    # ---- D/E. Path B official-allocation counterfactual ----
    navB = {}
    b = 1.0
    for m in months:
        w = _frac(off[m]) if m in _MM7 else rows[m]["eff"]
        b *= 1.0 + sum(w[k] * _asset_ret(rets, caos_cut, k, m)
                       for k in w)
        navB[m] = b
    _stats(algo, "PATHA", dict((m, rows[m]["nav"]) for m in months))
    _stats(algo, "PATHB", navB)
    algo.log("F23_PATHB endA=%.4f endB=%.4f ratio=%.4f impact_pp=%+.2f "
             "n_sub=%d" % (rows[months[-1]]["nav"], b, b / rows[months[-1]]
                           ["nav"], 100.0 * (b / rows[months[-1]]["nav"]
                                             - 1.0), len(_MM7)))
    tot = sum(abs((navB[m] / navB[_prev(m)] if _prev(m) in navB
                   else navB[m]) - 1.0 - _OFF_RET9[m])
              for m in sorted(_OFF_RET9))
    algo.log("F23_MAE_B mae=%.4f n=%d (no mismatch month in the 9-mo "
             "anchor window)" % (tot / len(_OFF_RET9), len(_OFF_RET9)))
    algo.log("F23_CONV transition: after a substituted month the path "
             "resumes the strategy's own effective target (signals are "
             "market-data-only; monthly-reset recon convention, no band "
             "modeling in the recon book)")
    algo.log("P23F_DONE v%s" % __version__)
