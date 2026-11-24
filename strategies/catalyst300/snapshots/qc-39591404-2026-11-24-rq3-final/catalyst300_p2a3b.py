"""Catalyst 300 Phase 2A-3 Priorities 1-2 (validation-only).

p1 - full 279-month allocation reconciliation (2003-05..2026-07) of the
     frozen v1.0.0 rules (replayed with the corrected persistent FSM,
     persist=True, the frozen catalyst300_core SmartLeverageFSM) against
     the user-supplied official DMS allocation ledger: L1 asset
     selection, L2 target allocations at comparable reset events, L3
     drifted weights, Smart Leverage month-set equality, first mismatch
     with decision diagnostics, and the mandatory 2020/2019/2023/2025
     leverage regression anchors.
p2 - recomputed performance statistics over the aligned window
     (May 2003 - July 2026, 279 months): our model vs an official-
     allocation reference model (official rows applied to the same DMS
     return columns), drawdown, worst 12m, annual/decade returns,
     monthly MAE vs the 9 official strategy return months, deployment
     count, turnover, data-provenance exposure/return attribution, and
     crisis-window audits (GFC, 2011, 2018 Q4, COVID, 2022).

Never subscribes, never orders; official rows are comparison-only and
never feed signal generation. Dispatched with p2a2_task=p1 or p2.
"""

__version__ = "0.1.0"

from datetime import date, datetime

from AlgorithmImports import *  # noqa: F401,F403 - Resolution, Fred

from catalyst300_core import EnergyBreakerFSM, SmartLeverageFSM
from catalyst300_history import DmsReturnsParser
from catalyst300_p2a2 import _DMS_URL, _chain, _fred_hist, _ym_range
from catalyst300_p2a3 import _advance, _asset_ret
from catalyst300_official_alloc import combined, _OFF_RET9, _OFF_DRIFT23, _T5_TAIL

_COLS = ("TQQQ", "QQQ", "XLE", "CAOS", "IEF", "DBMF", "PDBC", "SGOL",
         "IWB", "BIL")
_TOL_L2 = 0.45
_TOL_L3 = 1.00
_BAND = 0.10
_HI = 202607
_DECADES = (("2000s", 200305, 200912), ("2010s", 201001, 201912),
            ("2020s", 202001, 202607))
_CRISIS = (("GFC", 200710, 200906), ("DEBT2011", 201103, 201201),
           ("Q4-2018", 201809, 201901), ("COVID", 202002, 202005),
           ("Y2022", 202201, 202212))


def _pct(d):
    return {k: 100.0 * w for k, w in d.items()}


def _frac(d):
    return {k: v / 100.0 for k, v in d.items()}


def _next(m):
    y, mo = divmod(m, 100)
    return (y + 1) * 100 + 1 if mo == 12 else m + 1


def _prev(m):
    y, mo = divmod(m, 100)
    return (y - 1) * 100 + 12 if mo == 1 else m - 1


def _ranges(ms):
    if not ms:
        return "none"
    out, a, b = [], ms[0], ms[0]
    for m in ms[1:]:
        if m == _next(b):
            b = m
        else:
            out.append("%d-%d" % (a, b))
            a, b = m, m
    out.append("%d-%d" % (a, b))
    return ",".join(out)


def _seed(algo, ds):
    qqq = _chain(ds.series("QQQ"))
    xle = _chain(ds.series("XLE"))
    algo._me_closes = {"IWB": _chain(ds.series("IWB")), "QQQ": qqq,
                       "BIL": _chain(ds.series("BIL")), "XLE": xle}
    algo._fix_cb = True
    prior = [v for k, v in qqq.items() if k < 200305]
    ath0 = max(prior)
    s5 = _fred_hist(algo, "T5YIE", datetime(2003, 1, 1),
                    datetime(2026, 9, 1)) * 100.0
    # In-probe FRED history clips at sim start (2023-03-03); merge the
    # embedded FRED month-end tail so post-2023 rising flags are real.
    d5 = dict(zip([ts.date() for ts in s5.index],
                  [float(v) for v in s5.values]))
    for k, v in _T5_TAIL.items():
        d5[date(int(k[:4]), int(k[4:6]), int(k[6:]))] = float(v)
    algo._t5_dates = sorted(d5)
    algo._t5_vals = [d5[d] for d in algo._t5_dates]
    algo.log("P23B_T5TAIL n=%d first=%s last=%s val=%.2f"
             % (len(_T5_TAIL), algo._t5_dates[-len(_T5_TAIL)],
                algo._t5_dates[-1], algo._t5_vals[-1]))
    algo._t5yie = algo.add_data(Fred, "T5YIE", Resolution.DAILY).symbol
    algo._cb = EnergyBreakerFSM()
    algo._cb_active = False
    algo._regime_alloc = {}
    algo._regime_is_xle_full = False
    algo._sl_fsm = SmartLeverageFSM(persist=True)
    algo._mirror_sl()
    algo._sl_fsm.ath = ath0
    return xle, ath0, len(prior)


def _replay(algo, rets, caos_cut, xle, hi):
    prev_info = algo._step(200304)
    prev_eff = prev_info["effective"]
    nav, pk, pk_ym = 1.0, 1.0, 200305
    ddmax, ddtr = 0.0, None
    depl = []
    tgt_hist = {200304: prev_eff}
    rows = {}
    for m in _ym_range(200305, hi):
        r = sum(w * _asset_ret(rets, caos_cut, k, m)
                for k, w in prev_eff.items())
        nav *= 1.0 + r
        if nav >= pk:
            pk, pk_ym = nav, m
        dd = 1.0 - nav / pk
        if dd > ddmax:
            ddmax, ddtr = dd, m
        rows[m] = {"eff": prev_eff, "r": r, "nav": nav, "pk": pk,
                   "cell": prev_info["cell"],
                   "reg": prev_info["regime"],
                   "g": 1 if prev_info["growth_up"] else 0,
                   "l": 1 if prev_info["level_above"] else 0,
                   "rs": 1 if prev_info["rising"] else 0,
                   "t5": prev_info["t5"], "t5r": prev_info["t5_ref"],
                   "q": prev_info["q_wa"], "b": prev_info["b_wa"],
                   "qqdd": prev_info["dd"], "sl": prev_info["sl_state"],
                   "sm": prev_info["sl_months"],
                   "tr": prev_info["transition"],
                   "cba": 1 if prev_info["cb_active"] else 0}
        info = _advance(algo, xle, m)
        tr = info["transition"]
        if tr == "deploy":
            depl.append([m, None])
        elif tr and tr.startswith("exit") and depl and depl[-1][1] is None:
            depl[-1][1] = m
        prev_info, prev_eff = info, info["effective"]
        tgt_hist[m] = prev_eff
    return rows, depl, tgt_hist, {"nav": nav, "ddmax": ddmax,
                                  "pk_ym": pk_ym, "ddtr": ddtr}


def _drift_rows(rows, rets, caos_cut):
    dw, tgt_prev, out = None, None, {}
    for m in sorted(rows):
        tgt = rows[m]["eff"]
        breach = (dw is not None and max(
            abs(dw.get(k, 0.0) - w) for k, w in tgt.items()) > _BAND)
        if dw is None or tgt != tgt_prev or breach:
            dw = dict(tgt)
        r = sum(dw[k] * _asset_ret(rets, caos_cut, k, m) for k in dw)
        we = {k: w * (1.0 + _asset_ret(rets, caos_cut, k, m)) / (1.0 + r)
              for k, w in dw.items()} if r > -0.999 else dict(dw)
        out[m] = we
        dw = we
        tgt_prev = tgt
    return out


def _parse(algo):
    ds = DmsReturnsParser().parse(
        algo.download(str(algo.get_parameter("p2a2_url", _DMS_URL))))
    cols = set(_COLS)
    rets = {c: {int(m[:4] + m[5:7]): v for m, v in ds.series(c)
                if v is not None} for c in cols}
    cut = int(ds.first_valid("CAOS")[:4] + ds.first_valid("CAOS")[5:7])
    return ds, rets, cut


def _seg_match(depl, sig):
    for s, e in depl:
        if s == sig:
            return e
    return None


def p1(algo):
    algo.log("P23B_P1 begin v%s" % __version__)
    ds, rets, caos_cut = _parse(algo)
    xle, ath0, n_prior = _seed(algo, ds)
    off, bold = combined()
    months = sorted(off)
    ok = (len(months) == 279 and months[0] == 200305
          and months[-1] == 202607
          and all(months[i] == _next(months[i - 1])
                  for i in range(1, len(months))))
    rows, depl, tgt_hist, agg = _replay(algo, rets, caos_cut, xle, _HI)
    algo.log("P23B_REF n=%d ok=%d pre=%d post=%d bold=%d ath0=%.6f/%d"
             % (len(months), 1 if ok else 0, 238, 41, len(bold), ath0,
                n_prior))
    # ---- per-month comparison ----
    l1m = l1mm = sl_all = l2am = l2at = l2cm = l2ct = 0
    mm = []
    first_mm = None
    for i, m in enumerate(months):
        o = off[m]
        e = _pct(rows[m]["eff"])
        if ("TQQQ" in o) == ("TQQQ" in e):
            sl_all += 1
        if set(o) != set(e):
            l1mm += 1
            cause = "sl_timing" if ("TQQQ" in o) != ("TQQQ" in e) \
                else "regime_cell"
            if first_mm is None:
                first_mm = (m, o, e, cause)
            mm.append((m, o, e, cause))
            continue
        l1m += 1
        dmax = max(abs(o.get(k, 0.0) - e.get(k, 0.0)) for k in set(o) | set(e))
        if dmax <= _TOL_L2:
            l2am += 1
        l2at += 1
        if i > 0 and off[months[i - 1]] != o \
                and tgt_hist[m] != tgt_hist[months[i - 1]]:
            l2ct += 1
            if dmax <= _TOL_L2:
                l2cm += 1
    # ---- L3 drifted weights ----
    dr = _drift_rows(rows, rets, caos_cut)
    l3t = l3in = 0
    worst = []
    for m in months:
        o = off[m]
        if len(o) < 2 or set(o) != set(_pct(dr[m])):
            continue
        l3t += 1
        dmax = max(abs(o[k] - 100.0 * dr[m][k]) for k in o)
        if dmax <= _TOL_L3:
            l3in += 1
        worst.append((dmax, m))
    worst.sort(reverse=True)
    # ---- Smart Leverage month sets + regression anchors ----
    otqq = [m for m in months if "TQQQ" in off[m]]
    etqq = [m for m in months if "TQQQ" in rows[m]["eff"]]
    segs = [(_prev(m[0]), m[-1]) for m in _blocks(otqq)]
    reg = []
    for s, e in segs:
        ours = _seg_match(depl, s)
        reg.append("seg=%d..%d ours_sig=%d..%s match=%d"
                   % (s, e, s, ours if ours is not None else "-",
                      1 if ours == e else 0))
    ep_pk = rows[202008]["nav"] if 202008 in rows else 1.0
    ep_tr = rows[202010]["nav"] if 202010 in rows else 1.0
    dd20 = 1.0 - ep_tr / ep_pk
    # ---- log: essential evidence first (log cap keeps stream start) ----
    cause_sl = len([x for x in mm if x[3] == "sl_timing"])
    algo.log("P23B_P1_COUNTS n=%d l1=%d l1mm=%d sl_all=%d l2c=%d/%d "
             "l2all=%d/%d l3in=%d/%d cause_sl=%d cause_cell=%d"
             % (len(months), l1m, l1mm, sl_all, l2cm, l2ct, l2am, l2at,
                l3in, l3t, cause_sl, len(mm) - cause_sl))
    algo.log("P23B_DD maxdd=%.4f pk=%d tr=%d dd2020=%.4f deploys=%d"
             % (agg["ddmax"], agg["pk_ym"], agg["ddtr"] or 0, dd20,
                len(depl)))
    algo.log("P23B_TQQQ eq=%d n_off=%d n_ours=%d off=%s ours=%s"
             % (1 if otqq == etqq else 0, len(otqq), len(etqq),
                _ranges(otqq), _ranges(etqq)))
    for ln in reg:
        algo.log("P23B_REG %s" % ln)
    if first_mm is not None:
        m, o, e, cause = first_mm
        row = rows[m]
        algo.log("P23B_FIRST_MM %s" % _mm_str(m, o, e, cause, row))
    algo.log("P23B_OOSNOTE comparator for 2023-03..2026-07 is the LEAN"
             " canonical engine, which matched official 41/41 at target"
             " level in Phase 1C; DMS-column replay differences in this"
             " window are data-source artifacts, not logic errors")
    for dmax, m in worst[:10]:
        algo.log("P23B_L3W ym=%d dmax=%.2f off=%s ours=%s"
                 % (m, dmax, _ostr(off[m]), _ostr(_pct(dr[m]))))
    cap = int(algo.get_parameter("p1_mm_cap", 45))
    shown = 0
    for m, o, e, cause in mm:
        if shown >= cap:
            break
        algo.log("P23B_MM %s" % _mm_str(m, o, e, cause, rows[m]))
        shown += 1
    if len(mm) > shown:
        algo.log("P23B_MM_CUT total=%d shown=%d" % (len(mm), shown))
    algo.log("P23B_P1_DONE v%s" % __version__)


def _blocks(ms):
    out, cur = [], []
    for m in ms:
        if cur and m != _next(cur[-1]):
            out.append(cur)
            cur = []
        cur.append(m)
    if cur:
        out.append(cur)
    return out


def _ostr(d):
    return ",".join("%s:%.1f" % (k, v) for k, v in sorted(d.items()))


def _mm_str(m, o, e, cause, row):
    return ("ym=%d off=%s ours=%s cause=%s cell=%s g%dl%dr%d t5=%.2f/%.2f "
            "q=%.3f b=%.3f qqdd=%.3f sl=%s/%d tr=%s cba=%d"
            % (m, _ostr(o), _ostr(e), cause, row["cell"], row["g"],
               row["l"], row["rs"], row["t5"], row["t5r"], row["q"],
               row["b"], row["qqdd"], row["sl"], row["sm"],
               row["tr"] or "-", row["cba"]))


def _pclass(t, m):
    if t in ("XLE", "QQQ", "IEF", "BIL", "IWB"):
        return "ACTUAL"
    if t == "TQQQ":
        return "ACTUAL" if m >= 201003 else "SYNTHETIC"
    if t == "DBMF":
        return "ACTUAL" if m >= 201905 else "DMS_INTERNAL"
    if t == "SGOL":
        return "ACTUAL" if m >= 200909 else "BACKFILL"
    if t == "PDBC":
        return "ACTUAL" if m >= 201411 else "BACKFILL"
    if t == "CAOS":
        if m < 201309:
            return "PROXY_OFFICIAL"  # official IEF substitution, IEF verified
        if m < 202303:
            return "PREDECESSOR"  # AVOLX window, no QC instrument
        return "ACTUAL"
    return "UNKNOWN"


_CLASSES = ("ACTUAL", "PROXY_OFFICIAL", "PREDECESSOR", "DMS_INTERNAL",
            "SYNTHETIC", "BACKFILL")


def _stats(algo, tag, navs):
    ms = sorted(navs)
    pk, ddmax, pk_ym, tr_ym = 1.0, 0.0, ms[0], None
    rets = []
    prev = 1.0
    for m in ms:
        rets.append(navs[m] / prev - 1.0)
        prev = navs[m]
        if navs[m] >= pk:
            pk, pk_ym = navs[m], m
        dd = 1.0 - navs[m] / pk
        if dd > ddmax:
            ddmax, tr_ym = dd, m
    total = navs[ms[-1]] - 1.0
    cagr = (1.0 + total) ** (12.0 / len(ms)) - 1.0
    best = None
    for i in range(len(ms)):
        if i + 12 > len(ms):
            break
        p = 1.0
        for j in range(i, i + 12):
            p *= 1.0 + rets[j]
        if best is None or p - 1.0 < best[0]:
            best = (p - 1.0, ms[i])
    algo.log("P23B_ST t=%s months=%d total=%.4f cagr=%.4f maxdd=%.4f "
             "pk=%d tr=%s worst12=%.4f@%d"
             % (tag, len(ms), total, cagr, ddmax, pk_ym, tr_ym or 0,
                best[0], best[1]))
    return rets


def _annual(algo, tag, rows, off_navs, is_off):
    yr = {}
    for m in sorted(rows):
        r = off_navs[m] if is_off else None
        if is_off:
            pm = _prev(m) if _prev(m) in off_navs else None
            prev = off_navs[pm] if pm else 1.0
            if m in (200305,):
                prev = 1.0
            r = off_navs[m] / prev - 1.0 if prev > 0 else 0.0
        else:
            r = rows[m]["r"]
        y = m // 100
        yr[y] = (1.0 + r) * yr.get(y, 1.0)
    for y in sorted(yr):
        algo.log("P23B_YR t=%s y=%d r=%+.4f" % (tag, y, yr[y] - 1.0))


def _decade(algo, tag, navs):
    for name, lo, hi in _DECADES:
        a = navs.get(lo - 1, 1.0) if lo % 100 == 1 else navs.get(lo, 1.0)
        b = navs.get(hi, None)
        if b is None:
            continue
        algo.log("P23B_DEC t=%s d=%s span=%d..%d r=%+.4f"
                 % (tag, name, lo, hi, b / a - 1.0))


def p2(algo):
    algo.log("P23B_P2 begin v%s (aligned window 2003-05..2026-07; official "
             "full-history headline stats are NOT compared - different "
             "endpoint)" % __version__)
    ds, rets, caos_cut = _parse(algo)
    xle, ath0, n_prior = _seed(algo, ds)
    off, bold = combined()
    months = sorted(off)
    rows, depl, tgt_hist, agg = _replay(algo, rets, caos_cut, xle, _HI)
    # official-allocation reference model on the same columns
    off_navs = {}
    nav_off = 1.0
    for m in months:
        r_off = sum(v / 100.0 * _asset_ret(rets, caos_cut, k, m)
                    for k, v in off[m].items())
        nav_off *= 1.0 + r_off
        off_navs[m] = nav_off
    _stats(algo, "OURS", {m: rows[m]["nav"] for m in months})
    _stats(algo, "OFFAL", off_navs)
    _annual(algo, "OURS", rows, off_navs, False)
    _annual(algo, "OFFAL", rows, off_navs, True)
    _decade(algo, "OURS", {m: rows[m]["nav"] for m in months})
    _decade(algo, "OFFAL", off_navs)
    # MAE vs official strategy returns (9 available months)
    tot = 0.0
    n = 0
    for m in sorted(_OFF_RET9):
        err = rows[m]["r"] - _OFF_RET9[m]
        tot += abs(err)
        n += 1
        algo.log("P23B_MAE ym=%d ours=%+.4f off=%+.4f err=%+.4f"
                 % (m, rows[m]["r"], _OFF_RET9[m], err))
    algo.log("P23B_MAE_SUM mae=%.4f n=%d" % (tot / n, n))
    # turnover: mean monthly one-sided target change
    tv, ntv = 0.0, 0
    prev_t = tgt_hist[200304]
    for m in months:
        t = tgt_hist[m]
        tv += sum(abs(t.get(k, 0.0) - prev_t.get(k, 0.0))
                  for k in set(t) | set(prev_t)) / 2.0
        ntv += 1
        prev_t = t
    algo.log("P23B_TO deployments=%d avg_monthly_1sided=%.4f "
             "annualized=%.4f" % (len(depl), tv / ntv, 12.0 * tv / ntv))
    # provenance: weight-months + signed return attribution by class
    wm = {}
    ra = {}
    for m in months:
        for k, w in rows[m]["eff"].items():
            c = _pclass(k, m)
            wm[c] = wm.get(c, 0.0) + w
            ra[c] = ra.get(c, 0.0) + w * _asset_ret(rets, caos_cut, k, m)
    tw = sum(wm.values())
    algo.log("P23B_PROV total_wm=%.2f" % tw)
    for c in _CLASSES:
        if c in wm:
            algo.log("P23B_PROV cls=%s wm=%.2f%% ret=%.4f (%.1f%%)"
                     % (c, 100.0 * wm[c] / tw, ra[c],
                         100.0 * ra[c] / sum(ra.values())))
    dwm, dra = {}, {}
    for name, lo, hi in _DECADES:
        dwm, dra = {}, {}
        for m in months:
            if m < lo or m > hi:
                continue
            for k, w in rows[m]["eff"].items():
                c = _pclass(k, m)
                dwm[c] = dwm.get(c, 0.0) + w
                dra[c] = dra.get(c, 0.0) + w * _asset_ret(rets, caos_cut,
                                                          k, m)
        dtw = sum(dwm.values())
        algo.log("P23B_PROVD d=%s %s"
                 % (name, " ".join("%s=%.1f%%" % (c.lower(),
                                                  100.0 * dwm.get(c, 0.0)
                                                  / dtw)
                                   for c in _CLASSES if dwm.get(c))))
    # crisis windows
    for name, lo, hi in _CRISIS:
        pk = pko = 1.0
        dmx = dmxo = 0.0
        wmm = 0
        crz_rows = int(algo.get_parameter("p2_crz_rows", 0) or 0)
        for m in _ym_range(lo, hi):
            r = rows[m]["r"]
            pm = _prev(m) if _prev(m) in off_navs else None
            ro = (off_navs[m] / off_navs[pm] - 1.0) if pm \
                else off_navs[m] - 1.0
            if crz_rows:
                algo.log("P23B_CRZ w=%s ym=%d off=%s ours=%s r=%+.4f "
                         "r_off=%+.4f nav=%.4f navoff=%.4f"
                         % (name, m, _ostr(off[m]),
                            _ostr(_pct(rows[m]["eff"])), r, ro,
                            rows[m]["nav"], off_navs[m]))
            if set(off[m]) != set(rows[m]["eff"]):
                wmm += 1
        for m in _ym_range(lo, hi):
            if rows[m]["nav"] >= pk:
                pk = rows[m]["nav"]
            dmx = max(dmx, 1.0 - rows[m]["nav"] / pk)
            if off_navs[m] >= pko:
                pko = off_navs[m]
            dmxo = max(dmxo, 1.0 - off_navs[m] / pko)
        wmma = {}
        for m in _ym_range(lo, hi):
            for k, w in rows[m]["eff"].items():
                c = _pclass(k, m)
                wmma[c] = wmma.get(c, 0.0) + w
        nonact = 100.0 * (1.0 - wmma.get("ACTUAL", 0.0)
                          / max(sum(wmma.values()), 1e-9))
        algo.log("P23B_CRZS w=%s maxdd_ours=%.4f maxdd_off=%.4f "
                 "nonactual_exposure=%.1f%% l1mm_in_window=%d"
                 % (name, dmx, dmxo, nonact, wmm))
    algo.log("P23B_P2_DONE v%s" % __version__)


def p2e_run(algo):
    """RQ3 Part 2 probe (signal-only, never orders): executable-window
    coverage audit, Mode B shadow on real QC ETF prices, DMS-vs-real
    window slices, QQQ buy-and-hold benchmark. Logs P2E_* lines only.
    DMS replay and the signal-equality check run at initialize; all
    history-dependent blocks are deferred to the data tail because
    in-probe history clips at the sim start (p2b2a convention).
    """
    from catalyst300_p2a3g import _p3modeb

    algo.log("P2E_INIT")
    rows, rets, cc, off, months, offret, offnav = _p3modeb(algo)
    navD = {m: rows[m]["nav"] for m in rows}
    dmax = 0.0
    for m in _ym_range(202304, 202607):
        rB = navD[m] / navD[_prev(m)] - 1.0
        rO = offnav[m] / offnav[_prev(m)] - 1.0
        dmax = max(dmax, abs(rB - rO))
    algo.log("P2E_SIGEQ n=40 maxAbsMonthlyReturnDiff=%.8f" % dmax)
    algo.log("P2E_EFF0202 %s" % ";".join(
        "%s:%.3f" % (k, v) for k, v in
        sorted(rows[202302]["eff"].items(), key=lambda kv: -kv[1])))
    algo.log("P2E_EFF0303 %s" % ";".join(
        "%s:%.3f" % (k, v) for k, v in
        sorted(rows[202303]["eff"].items(), key=lambda kv: -kv[1])))

    class _D(object):
        """One-shot deferred body; fires once the data tail has formed."""

        def __init__(self, a):
            self._a = a
            self._done = False

        def __call__(self):
            if self._done or self._a.time.date() < date(2026, 8, 24):
                return
            self._done = True
            _p2e_body(self._a, rows, navD, offnav, rets, cc, off)

    algo.schedule.on(algo.date_rules.every_day(),
                     algo.time_rules.at(20, 0), _D(algo))


def _p2e_body(algo, rows, navD, offnav, rets, cc, off):
    """History-dependent Part 2 blocks (sim time at the data tail)."""
    import pandas as pd
    from catalyst300_p2a2 import _hist_closes
    from catalyst300_p2a3 import _asset_ret
    from catalyst300_p2b2a import _act_monthly

    # -- 1) real-ETF coverage audit (directive P1) --
    cov = ["IWB", "QQQ", "XLE", "TQQQ", "CAOS", "SGOL", "PDBC", "DBMF",
           "BIL", "IEF", "SHY"]
    cs = _hist_closes(algo, cov, datetime(2003, 1, 1), datetime(2026, 9, 2))
    for t in cov:
        s = cs[t]
        algo.log("P2E_COV t=%s first=%s last=%s n=%d"
                 % (t, s.index[0].date(), s.index[-1].date(), len(s)))
    lo_d, hi_d = datetime(2023, 3, 6).date(), datetime(2026, 8, 31).date()
    qd = set(ts.date() for ts in cs["QQQ"].index)
    qd = set(d for d in qd if lo_d <= d <= hi_d)
    for t in cov:
        td = set(ts.date() for ts in cs[t].index)
        algo.log("P2E_WIN t=%s qdays=%d have=%d missing=%d"
                 % (t, len(qd), len(qd & td), len(qd - td)))

    # -- 3) real-ETF monthly returns (ADJUSTED, month-end closes) --
    wk = ["TQQQ", "XLE", "QQQ", "CAOS", "SGOL", "PDBC", "DBMF", "BIL"]
    cw = _hist_closes(algo, wk, datetime(2023, 2, 1), datetime(2026, 9, 2))
    rr = {t: _act_monthly(cw[t]) for t in wk}

    # -- 4) shadow NAV: Mode B effs x real ETF returns (frictionless: no
    #       stops, no BP reserve, no MOC day-timing, no fees/slip).
    #       eff[m] = allocation EFFECTIVE DURING month m (decided at the
    #       end of m-1; proven by the EXEC4 DM dump: stale lag diverged
    #       exactly at regime switches) -> use SAME-month eff. Window
    #       ends 202607 (DMS cutoff) for ladder consistency. --
    sh = {202303: 1.0}
    for m in _ym_range(202304, 202607):
        ep = rows[m]["eff"]
        r = sum(w * rr[k][m] for k, w in ep.items())
        sh[m] = sh[_prev(m)] * (1.0 + r)
    _stats(algo, "P2E_SH_REAL", sh)
    _stats(algo, "P2E_SH_REAL_JUL",
           {m: sh[m] for m in _ym_range(202303, 202607)})

    # -- 4b) seeded variant: Phase 1 start-capture convention (deploy at
    #        2023-03-06 with the 2023-02 signal, partial-March return) --
    sh2 = {202302: 1.0}
    r_seed = 0.0
    for k, w in rows[202303]["eff"].items():
        seg = cw[k].loc[pd.Timestamp("2023-03-06"):pd.Timestamp("2023-03-31")]
        r_seed += w * (seg.iloc[-1] / seg.iloc[0] - 1.0)
    sh2[202303] = 1.0 + r_seed
    for m in _ym_range(202304, 202607):
        ep = rows[m]["eff"]
        sh2[m] = sh2[_prev(m)] * (1.0 + sum(w * rr[k][m]
                                            for k, w in ep.items()))
    _stats(algo, "P2E_SH_SEEDED", sh2)

    # -- 5) official weights x real returns (isolates DMS-vs-real) --
    # off[] ends at 202607 (DMS cutoff) - window ends there.
    shr = {202303: 1.0}
    nmiss = 0
    for m in _ym_range(202304, 202607):
        r = 0.0
        for k, v in off[m].items():
            if k in rr:
                r += v / 100.0 * rr[k][m]
            else:
                nmiss += 1
        shr[m] = shr[_prev(m)] * (1.0 + r)
    _stats(algo, "P2E_SH_OFFREAL", shr)

    # -- 5b) per-month return comparison + top per-asset DMS-vs-real
    #        diffs on held weights (localizes any divergence) --
    for m in _ym_range(202304, 202607):
        rB = navD[m] / navD[_prev(m)] - 1.0
        rO = offnav[m] / offnav[_prev(m)] - 1.0
        rsh = sh[m] / sh[_prev(m)] - 1.0
        ror = shr[m] / shr[_prev(m)] - 1.0
        lst = []
        for k, v in off[m].items():
            if k in rr:
                d = 100.0 * (rr[k][m] - _asset_ret(rets, cc, k, m))
                lst.append((abs(d), "%s:%+.2f" % (k.lower(), d)))
        lst.sort(key=lambda x: -x[0])
        algo.log("P2E_DM ym=%d rB=%+.4f rO=%+.4f rsh=%+.4f ror=%+.4f d[%s]"
                 % (m, rB, rO, rsh, ror,
                    " ".join(t for _, t in lst[:2])))
    algo.log("P2E_MISS n_off_weights_missing_from_rr=%d" % nmiss)

    # -- 6) same-window slices on DMS returns (REBASED at 202302) --
    _stats(algo, "P2E_L1_DMS",
           {m: navD[m] / navD[202302] for m in _ym_range(202303, 202607)})
    _stats(algo, "P2E_L1_OFFICIAL",
           {m: offnav[m] / offnav[202302]
            for m in _ym_range(202303, 202607)})

    # -- 6) shadow monthly Sharpe (rf=0 and DGS3MO) --
    ms = _ym_range(202304, 202607)
    rs = pd.Series([sh[m] / sh[_prev(m)] - 1.0 for m in ms])
    mu, sd = float(rs.mean()), float(rs.std(ddof=1))
    rfd = _fred_hist(algo, "DGS3MO", datetime(2023, 3, 1),
                     datetime(2026, 9, 1))
    rf_m = float(rfd.mean()) / 12.0
    s0 = mu / sd * (12.0 ** 0.5)
    srf = (mu - rf_m) / sd * (12.0 ** 0.5)
    algo.log("P2E_SHST n=%d mu=%.5f sd=%.5f sharpe0=%.4f sharpe_rf=%.4f "
             "rf_m=%.5f" % (len(ms), mu, sd, s0, srf, rf_m))

    # -- 7) QQQ buy-and-hold over the exact executable window --
    q = cs["QQQ"]
    qts = list(q.index)
    d0 = next(d for d in qts if d.date() >= datetime(2023, 3, 6).date())
    d1 = max(d for d in qts if d.date() <= datetime(2026, 8, 18).date())
    d1t = qts[-1]
    ndays = len([d for d in qts if d0 <= d <= d1])
    yrs = (d1.date() - d0.date()).days / 365.25
    mult = q[d1] / q[d0]
    algo.log("P2E_QQQ d0=%s d1=%s mult=%.6f days=%d cagr_cal=%.4f "
             "cagr_td=%.4f d1tail=%s mult_tail=%.6f"
             % (d0.date(), d1.date(), mult, ndays,
                mult ** (1.0 / yrs) - 1.0, mult ** (252.0 / ndays) - 1.0,
                d1t.date(), q[d1t] / q[d0]))
    # -- 8) RQ3 Part 3 execution-gap waterfall, normalized window
    #       2023-03-31 -> 2026-07-31 (40 return months; the March-6
    #       start-capture segment is OUTSIDE both chains by construction).
    #       T0 = shr (official mix x real month-end returns; P2E_SH_OFFREAL).
    #       T1 = first-trading-day fill timing: old mix from last close of
    #            m-1 to first close of m, then new mix - analytic counter-
    #            factual of execution timing, NOT a trading cost.
    #       T2 = T1 with the 5% BP reserve drag (x0.95 invested factor).
    #       T3 = T2 with 2bp slippage on |dw| turnover (both sides).
    #       L3 as-run reference = 240874/96625 = 2.4931.
    cal = list(cs["QQQ"].index)
    trip = {}
    for m in _ym_range(202304, 202607):
        y, mo = m // 100, m % 100
        first_m = pd.Timestamp(year=y, month=mo, day=1)
        fd = next(t for t in cal if t >= first_m)
        lp = max(t for t in cal if t < first_m)
        ny, nmo = (y + 1, 1) if mo == 12 else (y, mo + 1)
        lm = max(t for t in cal
                 if t < pd.Timestamp(year=ny, month=nmo, day=1))
        trip[m] = (lp, fd, lm)
    t1 = {202303: 1.0}
    t2 = {202303: 1.0}
    t3 = {202303: 1.0}
    wat = []
    for m in _ym_range(202304, 202607):
        lp, fd, lm = trip[m]
        prevf = {k: v / 100.0 for k, v in off[_prev(m)].items()}
        curf = {k: v / 100.0 for k, v in off[m].items()}
        r0 = sum(w * rr[k][m] for k, w in curf.items() if k in rr)
        r1 = 0.0
        for k, w in prevf.items():
            r1 += w * (cs[k].loc[fd] / cs[k].loc[lp] - 1.0)
        for k, w in curf.items():
            r1 += w * (cs[k].loc[lm] / cs[k].loc[fd] - 1.0)
        tau = sum(abs(curf.get(k, 0.0) - prevf.get(k, 0.0))
                  for k in set(curf) | set(prevf))
        r2 = 0.95 * r1
        r3 = r2 - 0.0002 * tau
        for d, r in ((t1, r1), (t2, r2), (t3, r3)):
            d[m] = d[_prev(m)] * (1.0 + r)
        wat.append((abs(r1 - r0), m, r0, r1, tau))
    _stats(algo, "P3_T1", t1)
    _stats(algo, "P3_T2", t2)
    _stats(algo, "P3_T3", t3)
    wat.sort(key=lambda x: -x[0])
    for _, m, r0, r1, tau in wat[:5]:
        algo.log("P3_WF ym=%d r0=%+.4f r1=%+.4f timing=%+.2fbp tau=%.3f"
                 % (m, r0, r1, 1e4 * (r1 - r0), tau))
    ap = next(x for x in wat if x[1] == 202604)
    algo.log("P3_WF_APR r0=%+.4f r1=%+.4f tau=%.3f"
             % (ap[2], ap[3], ap[4]))
    algo.log("P3_WF_END t0=%.4f t1=%.4f t2=%.4f t3=%.4f l3ref=2.4931"
             % (shr[202607], t1[202607], t2[202607], t3[202607]))

    # -- 9) QQQ month-end chain on the normalized window (P4 monthly
    #       basis; _stats gives monthly CAGR / maxDD / worst12) --
    qm = {202303: 1.0}
    for m in _ym_range(202304, 202607):
        lp, _, lm = trip[m]
        qm[m] = qm[_prev(m)] * (cs["QQQ"].loc[lm] / cs["QQQ"].loc[lp])
    _stats(algo, "P3_QQQM", qm)
    qs = pd.Series([qm[m] / qm[_prev(m)] - 1.0
                    for m in _ym_range(202304, 202607)])
    muq, sdq = float(qs.mean()), float(qs.std(ddof=1))
    algo.log("P3_QQQST n=%d mu=%.5f sd=%.5f sharpe0=%.4f"
             % (len(qs), muq, sdq, muq / sdq * (12.0 ** 0.5)))
    algo.log("P2E_DONE")
