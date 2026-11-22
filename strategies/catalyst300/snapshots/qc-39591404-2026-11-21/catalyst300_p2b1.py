"""Catalyst 300 Phase 2B-RQ1: synthetic TQQQ robustness (validation-only).

Dispatched via p2a2_task=p2b1 with p2b1_task in {validate, port,
errata}. Never orders, never modifies the frozen v1.0.0 engine.

  validate - Deliverables B/C: independent daily-reset 3x TQQQ model
             r3x = 3*r_underlying - 2*y_ann/252 - (expense+drag)/252
             (2x daily financing rate for 3x exposure is the documented
             simplification; simple daily accrual matches the validated
             Phase 2A-2 model convention). Underlying = QC QQQ ADJUSTED
             daily closes; financing = DGS3MO + spread, reindexed/ffilled
             from D+1-stamped FRED series (PIT-safe: never uses a rate
             before its publication stamp). Calibration grid spread x
             expense on real TQQQ monthly 2010-03..2015-12; holdout
             2016-01..2023-02 untouched by calibration; 2023-03+
             excluded (Phase 1 OOS protection, enforced by data clip).
             Crisis sub-windows 2011/2018/2020/2022; model-vs-DMS
             pre-2010-03 comparison; per-scenario pre-inception series
             stats; daily floor check (no silent NAV clipping).
  port     - Deliverables D-G: ONE canonical Mode B replay (_p3modeb);
             scenarios replace ONLY the TQQQ return for ym < 201003
             (TQQQ inception 2010-02-11, first full real month 2010-03).
             Signals/allocations/SL/cash/other columns are the frozen
             replay output and identical across scenarios by
             construction (the FSM consumes QQQ/IWB/BIL/T5YIE, never
             TQQQ). S0..S5 + single-factor sensitivities; QQQ
             buy-and-hold comparator (DMS QQQ column); crisis
             diagnostics with actual-holdings verification; attribution
             (signed additive kept strictly separate from compounded
             counterfactuals).

Pre-registered 2026-11-17 BEFORE any scenario result was observed:
grid, scenario table, holdout split, materiality thresholds, provenance
labels. Full spec: object-store catalyst300/phase2b1_spec.txt.
"""

__version__ = "0.1.0"

from datetime import datetime

import numpy as np
import pandas as pd
from AlgorithmImports import *  # noqa: F401,F403 - Resolution, Fred

from catalyst300_history import DmsReturnsParser
from catalyst300_p2a2 import (_DMS_URL, _align, _fred_hist, _hist_closes,
                              _monthly, _validate_log, _ym_range)
from catalyst300_p2a3 import _asset_ret
from catalyst300_p2a3b import _CRISIS, _blocks, _prev, _stats
from catalyst300_p2a3g import _p3modeb

_PRE = 201003            # first month NOT substituted (real TQQQ)
_CAL_LO, _CAL_HI, _HO_HI = 201003, 201512, 202302
_CWIN = ((2011, 201101, 201112), (2018, 201801, 201812),
         (2020, 202001, 202012), (2022, 202201, 202212))
# Pre-registered scenario table (2026-11-17, before any scenario run):
# (name, spread_bp, expense, drag, underlying). S0 = frozen DMS column.
_SCEN = (("S1", 100, 0.0095, 0.0, "QQQ"),
         ("S2", 50, 0.0090, 0.0, "QQQ"),
         ("S3", 150, 0.0100, 0.0025, "QQQ"),
         ("S4", 300, 0.0110, 0.0050, "QQQ"),
         ("S5", 100, 0.0095, 0.0, "DMSQQQ"))
# Single-factor sensitivities around S1 (isolated parameter moves).
_S1X = (("S1sp+50", 150, 0.0095, 0.0, "QQQ"),
        ("S1sp-50", 50, 0.0095, 0.0, "QQQ"),
        ("S1ex+10", 100, 0.0105, 0.0, "QQQ"),
        ("S1ex-10", 100, 0.0085, 0.0, "QQQ"),
        ("S1dr+25", 100, 0.0095, 0.0025, "QQQ"))
_GRID = tuple((s, e) for s in (50, 75, 100, 125, 150)
              for e in (0.0090, 0.0095, 0.0100))


def _mint(ym):
    return int(ym[:4] + ym[5:7])


def _data(algo):
    """QQQ/TQQQ daily ADJUSTED closes + DGS3MO daily decimal series."""
    closes = _hist_closes(algo, ("QQQ", "TQQQ"), datetime(2002, 12, 1),
                          datetime(2026, 9, 1))
    y = _fred_hist(algo, "DGS3MO", datetime(2002, 12, 1),
                   datetime(2026, 9, 1))
    return closes["QQQ"], closes["TQQQ"], y


def _model(q, y_ff, spread_bp, expense, drag):
    """Daily-reset 3x series from daily closes + annual financing rate."""
    r_q = q.pct_change().dropna()
    y = y_ff.reindex(r_q.index).ffill() + spread_bp / 10000.0
    r3 = 3.0 * r_q - 2.0 * y / 252.0 - (expense + drag) / 252.0
    return r3.dropna()


def _me_rates(y_ff):
    """Month-end financing rate {ym_int: annual decimal} (last obs wins)."""
    out = {}
    for ts, v in y_ff.items():
        out[ts.year * 100 + ts.month] = float(v)
    return out


def _model5(dms_qq, y_me, spread_bp, expense, drag):
    """S5: 3x LINEAR monthly model on the DMS QQQ column (index
    back-fill), monthly financing at the month-end rate. Daily reset is
    impossible on monthly data - a disclosed SCENARIO_ASSUMPTION."""
    out = {}
    for ym in sorted(dms_qq):
        if ym >= _PRE:
            continue
        y = y_me.get(ym, 0.0) + spread_bp / 10000.0
        out[ym] = (3.0 * dms_qq[ym] - 2.0 * y / 12.0
                   - (expense + drag) / 12.0)
    return out


def _nav(vals):
    return float(np.prod(1.0 + np.array(vals)))


def _dd(vals):
    nav, pk, dmax = 1.0, 1.0, 0.0
    for r in vals:
        nav *= 1.0 + r
        pk = max(pk, nav)
        dmax = max(dmax, 1.0 - nav / pk)
    return dmax


def _pm(pairs):
    """Monthly pairs metrics (n, corr, te_mo_bp, bias_mo_bp, vol_ratio,
    wealth_ratio)."""
    p = np.array([x[1] for x in pairs])
    t = np.array([x[2] for x in pairs])
    d = p - t
    n = len(p)
    corr = float(np.corrcoef(p, t)[0, 1])
    te = float(np.std(d, ddof=1)) * 1e4
    bias = float(np.mean(d)) * 1e4
    vr = float(np.std(p, ddof=1) / np.std(t, ddof=1))
    wr = float(np.prod(1.0 + p) / np.prod(1.0 + t))
    return n, corr, te, bias, vr, wr


def _wdd(nv, s, e):
    pk, dmax = nv.get(_prev(s), 1.0), 0.0
    for m in sorted(nv):
        if s <= m <= e:
            pk = max(pk, nv[m])
            dmax = max(dmax, 1.0 - nv[m] / pk)
    return dmax


def _validate(algo):
    algo.log("P2B1_VAL begin v%s" % __version__)
    q, t, y = _data(algo)
    ds = DmsReturnsParser().parse(
        algo.download(str(algo.get_parameter("p2a2_url", _DMS_URL))))
    dms_t = {_mint(m): v for m, v in ds.series("TQQQ") if v is not None}
    dms_q = {_mint(m): v for m, v in ds.series("QQQ") if v is not None}
    dts = q.index
    gaps = int(dts.to_series().diff().dt.days.gt(7).sum())
    algo.log("P2B1_COV q_n=%d q_first=%s q_last=%s t_n=%d t_first=%s "
             "gaps_gt7d=%d fin_n=%d fin_first=%s fin_last=%s"
             % (len(q), q.index[0].date(), q.index[-1].date(), len(t),
                t.index[0].date(), gaps, len(y), y.index[0].date(),
                y.index[-1].date()))
    rt_m = _monthly(t.pct_change().dropna())
    have = {_mint(k) for k, _ in _monthly(q.pct_change().dropna())}
    miss = [m for m in _ym_range(200305, 201002) if m not in have]
    algo.log("P2B1_PRECOV expect=%d miss=%s"
             % (len(_ym_range(200305, 201002)),
                ",".join(str(m) for m in miss) if miss else "none"))
    # ---- calibration grid (pre-registered 15 combos) ----
    best = None
    for s_bp, e in _GRID:
        m3 = [p for p in _monthly(_model(q, y, s_bp, e, 0.0))
              if _CAL_LO <= _mint(p[0]) <= _CAL_HI]
        pairs = _align(m3, [p for p in rt_m
                            if _CAL_LO <= _mint(p[0]) <= _CAL_HI])
        d = np.array([x[1] - x[2] for x in pairs])
        rms = float(np.sqrt(np.mean(d ** 2))) * 1e4
        algo.log("P2B1_GRID s=%d e=%.4f n=%d rms_bp=%.1f bias_bp=%+.1f"
                 % (s_bp, e, len(pairs), rms, float(np.mean(d)) * 1e4))
        if best is None or rms < best[0]:
            best = (rms, s_bp, e)
    rms_c, s_c, e_c = best
    algo.log("P2B1_CALBEST s=%d e=%.4f rms_bp=%.1f grid=%d cal=%d..%d "
             "holdout=201601..%d" % (s_c, e_c, rms_c, len(_GRID), _CAL_LO,
                                     _CAL_HI, _HO_HI))
    # ---- full model window 2010-03..2023-02 vs real TQQQ (QC) ----
    m3f = _monthly(_model(q, y, s_c, e_c, 0.0))
    m3w = [p for p in m3f if _CAL_LO <= _mint(p[0]) <= _HO_HI]
    pairs_w = _align(m3w, [p for p in rt_m
                           if _CAL_LO <= _mint(p[0]) <= _HO_HI])
    _validate_log(algo, "P2B1_IND", "model", "tqqq_qc", pairs_w, None,
                  "2016-01")
    n, corr, te, bias, vr, wr = _pm(pairs_w)
    algo.log("P2B1_MET full n=%d corr=%.4f te_mo_bp=%.1f bias_mo_bp=%+.1f "
             "vr=%.3f wr=%.4f drift_ann=%+.4f dd_m=%.3f dd_r=%.3f"
             % (n, corr, te, bias, vr, wr, wr ** (12.0 / n) - 1.0,
                _dd([x[1] for x in pairs_w]),
                _dd([x[2] for x in pairs_w])))
    pairs_o = [p for p in pairs_w if _mint(p[0]) >= 201601]
    n, corr, te, bias, vr, wr = _pm(pairs_o)
    algo.log("P2B1_MET oos n=%d corr=%.4f te_mo_bp=%.1f bias_mo_bp=%+.1f "
             "vr=%.3f wr=%.4f drift_ann=%+.4f dd_m=%.3f dd_r=%.3f"
             % (n, corr, te, bias, vr, wr, wr ** (12.0 / n) - 1.0,
                _dd([x[1] for x in pairs_o]),
                _dd([x[2] for x in pairs_o])))
    # ---- daily metrics (the only reliable daily comparison window) ----
    r3d = _model(q, y, s_c, e_c, 0.0)
    rtd = t.pct_change().dropna()
    common = r3d.index.intersection(rtd.index)
    common = common[common >= pd.Timestamp("2010-03-01")]
    a = r3d.reindex(common)
    b = rtd.reindex(common)
    wrd = float(np.prod(1.0 + a) / np.prod(1.0 + b))
    algo.log("P2B1_DMET n=%d first=%s last=%s corr=%.4f te_d_bp=%.1f "
             "wr=%.4f" % (len(common), common[0].date(), common[-1].date(),
                          float(np.corrcoef(a, b)[0, 1]),
                          float(np.std(a - b, ddof=1)) * 1e4, wrd))
    # ---- crisis sub-windows (monthly, model vs real) ----
    for yl, lo, hi in _CWIN:
        pw = [p for p in pairs_w if lo <= _mint(p[0]) <= hi]
        d = np.array([x[1] - x[2] for x in pw])
        pm = np.array([x[1] for x in pw])
        tr = np.array([x[2] for x in pw])
        algo.log("P2B1_CRIS y=%d n=%d rms_bp=%.1f corr=%.4f dd_m=%.3f "
                 "dd_r=%.3f wr=%.4f"
                 % (yl, len(pw), float(np.sqrt(np.mean(d ** 2))) * 1e4,
                    float(np.corrcoef(pm, tr)[0, 1]), _dd(pm), _dd(tr),
                    float(np.prod(1.0 + pm) / np.prod(1.0 + tr))))
    for ym_s, pv, tv in sorted(pairs_w, key=lambda x: -abs(x[1] - x[2]))[:5]:
        algo.log("P2B1_WORST %s m=%+.4f r=%+.4f d=%+.4f"
                 % (ym_s, pv, tv, pv - tv))
    # ---- pre-2010-03: independent model vs DMS back-fill column ----
    m3p = [p for p in m3f if 200305 <= _mint(p[0]) < _PRE]
    dms_pre = [("%04d-%02d" % (m // 100, m % 100), dms_t[m])
               for m in _ym_range(200305, 201002) if m in dms_t]
    n, corr, te, bias, vr, wr = _pm(_align(m3p, dms_pre))
    algo.log("P2B1_PRE10 n=%d corr=%.4f te_mo_bp=%.1f bias_mo_bp=%+.1f "
             "dms_cum=%.4f mod_cum=%.4f wr=%.4f"
             % (n, corr, te, bias, _nav([v for _, v in dms_pre]),
                _nav([v for _, v in m3p]), wr))
    # ---- per-scenario pre-inception series stats ----
    y_me = _me_rates(y)
    for name, s_bp, e, dr, und in _SCEN:
        if und == "QQQ":
            m3s = [p for p in _monthly(_model(q, y, s_bp, e, dr))
                   if 200305 <= _mint(p[0]) < _PRE]
        else:
            m3s = [("%04d-%02d" % (k // 100, k % 100), v) for k, v in
                   sorted(_model5(dms_q, y_me, s_bp, e, dr).items())
                   if 200305 <= k < _PRE]
        vals = [v for _, v in m3s]
        algo.log("P2B1_SSTAT %s n=%d mean_mo=%+.4f ann_vol=%.3f cum=%.4f "
                 "min=%+.4f max=%+.4f"
                 % (name, len(vals), float(np.mean(vals)),
                    float(np.std(vals, ddof=1)) * np.sqrt(12.0),
                    _nav(vals), min(vals), max(vals)))
    vals0 = [dms_t[m] for m in _ym_range(200305, 201002) if m in dms_t]
    algo.log("P2B1_SSTAT S0 n=%d mean_mo=%+.4f ann_vol=%.3f cum=%.4f "
             "min=%+.4f max=%+.4f"
             % (len(vals0), float(np.mean(vals0)),
                float(np.std(vals0, ddof=1)) * np.sqrt(12.0), _nav(vals0),
                min(vals0), max(vals0)))
    # ---- floor check: no silent clipping ----
    algo.log("P2B1_FLOOR min_1p=%.4f days_below_-30pct=%d"
             % (float((1.0 + r3d).min()), int((r3d < -0.30).sum())))
    algo.log("P2B1_VAL done")


def _dec2(algo, tag, nv):
    for nm, lo, hi in (("2000s", 200305, 200912), ("2010s", 201001, 201912),
                       ("2020s", 202001, 202607)):
        a = nv.get(_prev(lo), 1.0)
        algo.log("P2B1_DEC t=%s d=%s r=%+.4f" % (tag, nm, nv[hi] / a - 1.0))


def _port(algo):
    algo.log("P2B1_PORT begin v%s" % __version__)
    rows, rets, caos_cut, off, months, offret, offnav = _p3modeb(algo)
    q, t, y = _data(algo)
    # ---- signal separation: allocations come from ONE replay ----
    err = max(abs(sum(w * _asset_ret(rets, caos_cut, k, m)
                      for k, w in rows[m]["eff"].items()) - rows[m]["r"])
              for m in months)
    algo.log("P2B1_S0ID maxerr=%.2e n=%d (rows replay identity)"
             % (err, len(months)))
    y_me = _me_rates(y)
    qt = bool(int(algo.get_parameter("p2b1_quiet", 0)))

    def build(s_bp, e, dr, und):
        if und == "QQQ":
            return {_mint(k): v for k, v in _monthly(_model(q, y, s_bp, e,
                                                            dr))
                    if 200305 <= _mint(k) < _PRE}
        return {k: v for k, v in _model5(rets["QQQ"], y_me, s_bp, e,
                                         dr).items() if 200305 <= k < _PRE}

    series = {}
    for name, s_bp, e, dr, und in _SCEN + _S1X:
        series[name] = build(s_bp, e, dr, und)

    def run(syn):
        nav, nv = 1.0, {}
        for m in months:
            r = 0.0
            for k, w in rows[m]["eff"].items():
                a = _asset_ret(rets, caos_cut, k, m)
                if k == "TQQQ" and m < _PRE and syn is not None:
                    a = syn[m]
                r += w * a
            nav *= 1.0 + r
            nv[m] = nav
        return nv

    nv0 = run(None)
    e0 = max(abs(nv0[m] - rows[m]["nav"]) for m in months)
    algo.log("P2B1_NAVID maxerr=%.2e (scenario loop == replay NAV)"
             % e0)
    nav, nvq = 1.0, {}
    for m in months:
        nav *= 1.0 + rets["QQQ"].get(m, 0.0)
        nvq[m] = nav
    nvs = {"S0": nv0, "QQBH": nvq}
    for name in series:
        nvs[name] = run(series[name])
    # ---- headline stats per scenario + comparator ----
    if not qt:
        _stats(algo, "S0", nv0)
        for name in series:
            _stats(algo, name, nvs[name])
        _stats(algo, "QQBH", nvq)
    # ---- mandatory periods ----
    pre_ms = [m for m in months if m < _PRE]
    cagr = {t2: (nvs[t2][months[-1]]) ** (12.0 / len(months)) - 1.0
            for t2 in nvs}
    for name in (["S0", "QQBH"] + list(series)) if not qt else []:
        nv = nvs[name]
        algo.log("P2B1_PER %s preMult=%.4f postFactor=%.6f fullMult=%.4f "
                 "dCAGR_vs_S0=%+.4f dWealth_vs_S0=%+.4f"
                 % (name, nv[pre_ms[-1]], nv[months[-1]] / nv[pre_ms[-1]],
                    nv[months[-1]], cagr[name] - cagr["S0"],
                    nv[months[-1]] / nv0[months[-1]] - 1.0))
    bf = nvs["S0"][months[-1]] / nv0[pre_ms[-1]]
    dev = max(abs(nvs[nm][months[-1]] / nvs[nm][pre_ms[-1]] / bf - 1.0)
              for nm in series)
    algo.log("P2B1_POSTFACT %.2e (post-2010-03 growth identical)"
             % dev)

    def ann(nv):
        ends = []
        for i, m in enumerate(months):
            if i + 1 == len(months) or months[i + 1] // 100 != m // 100:
                ends.append((m // 100, nv[m]))
        out, prev = {}, 1.0
        for yy, v in ends:
            out[yy] = v / prev - 1.0
            prev = v
        return out

    a0 = ann(nv0)
    if not qt:
        for name in series:
            aa = ann(nvs[name])
            big = [(yy, aa[yy] - a0[yy]) for yy in a0
                   if abs(aa[yy] - a0[yy]) >= 0.005]
            for yy, d in big:
                algo.log("P2B1_ANN t=%s y=%d d=%+.4f s0=%+.4f sc=%+.4f"
                         % (name, yy, d, a0[yy], aa[yy]))
            algo.log("P2B1_ANNC t=%s n_big=%d" % (name, len(big)))
        a1 = ann(nvs["S1"])
        for yy in sorted(a1):
            algo.log("P2B1_ANN1 y=%d s1=%+.4f s0=%+.4f"
                     % (yy, a1[yy], a0[yy]))
        for name in ("S0", "S1", "S2", "S3", "S4", "S5"):
            _dec2(algo, name, nvs[name])
    # ---- crisis diagnostics with actual-holdings verification ----
    for nm, s, e in (_CRISIS + (("BULL0307", 200305, 200709),)) if not qt \
            else []:
        w = [(m, rows[m]["eff"].get("TQQQ", 0.0)) for m in months
             if s <= m <= e and rows[m]["eff"].get("TQQQ", 0.0) > 1e-9]
        syn = len([m for m, _ in w if m < _PRE])
        if s < _PRE:
            rs = " ".join("%s=%+.4f" % (t2, nvs[t2][e]
                                        / nvs[t2].get(_prev(s), 1.0) - 1.0)
                          for t2 in ["S0", "S1", "S2", "S3", "S4", "S5"])
        else:
            rs = "identical=%+.4f" % (nvs["S0"][e]
                                      / nvs["S0"].get(_prev(s), 1.0) - 1.0)
        algo.log("P2B1_CRZ %s span=%d-%d tqqq_m=%d synth=%d %s"
                 % (nm, s, e, len(w), syn, rs))
        if w:
            algo.log("P2B1_CH %s %s" % (nm, " ".join(
                "%d:%.2f" % (m, v) for m, v in w)))
        if s < _PRE:
            algo.log("P2B1_CRZDD %s dd_s0=%.3f dd_s1=%.3f dd_s4=%.3f"
                     % (nm, _wdd(nv0, s, e), _wdd(nvs["S1"], s, e),
                        _wdd(nvs["S4"], s, e)))
    # ---- TQQQ holding episodes, independently ----
    eps = [m for m in months if rows[m]["eff"].get("TQQQ", 0.0) > 1e-9]
    for ep in _blocks(eps) if not qt else []:
        s, e = ep[0], ep[-1]
        syn = len([m for m in ep if m < _PRE])
        wavg = np.mean([rows[m]["eff"].get("TQQQ", 0.0) for m in ep])
        f0 = nv0[e] / nv0.get(_prev(s), 1.0)
        f1 = nvs["S1"][e] / nvs["S1"].get(_prev(s), 1.0)
        algo.log("P2B1_EP %d-%d n=%d synth=%d wavg=%.3f f0=%.4f f1=%.4f "
                 "f1_over_f0=%.4f" % (s, e, len(ep), syn, wavg, f0, f1,
                                      f1 / f0))
    # ---- attribution: additive vs compounded, kept separate ----
    for t2 in ("S0", "S1", "S5"):
        add_pre, add_full, wm, ntm = 0.0, 0.0, 0.0, 0
        for m in months:
            w = rows[m]["eff"].get("TQQQ", 0.0)
            if w <= 0:
                continue
            ntm += 1
            wm += w
            r_t = (rets["TQQQ"].get(m, 0.0)
                   if (t2 == "S0" or m >= _PRE) else series[t2][m])
            add_full += w * r_t
            if m < _PRE:
                add_pre += w * r_t
        algo.log("P2B1_ATTR t=%s tqqq_months=%d sum_w=%.3f add_pre=%+.4f "
                 "add_full=%+.4f pre_share=%.3f"
                 % (t2, ntm, wm, add_pre, add_full,
                    add_pre / add_full if add_full else float("nan")))
    # ---- single-factor sensitivities (dCAGR around S1) ----
    algo.log("P2B1_SENS sp+50=%+.4f sp-50=%+.4f ex+10=%+.4f ex-10=%+.4f "
             "dr+25=%+.4f"
             % (cagr["S1sp+50"] - cagr["S1"], cagr["S1sp-50"] - cagr["S1"],
                cagr["S1ex+10"] - cagr["S1"], cagr["S1ex-10"] - cagr["S1"],
                cagr["S1dr+25"] - cagr["S1"]))
    algo.log("P2B1_SENS S2-S1=%+.4f S3-S1=%+.4f S4-S1=%+.4f S5-S1=%+.4f"
             % (cagr["S2"] - cagr["S1"], cagr["S3"] - cagr["S1"],
                cagr["S4"] - cagr["S1"], cagr["S5"] - cagr["S1"]))
    # ---- QQQ buy-and-hold comparator ----
    qm = nvq[months[-1]]
    for name in ["S0"] + list(series):
        if name.startswith("S1") and name != "S1":
            continue
        algo.log("P2B1_VSQ t=%s mult=%.4f qbh=%.4f ratio=%.4f pre_ratio="
                 "%.4f %s" % (name, nvs[name][months[-1]], qm,
                              nvs[name][months[-1]] / qm,
                              nvs[name][pre_ms[-1]] / nvq[pre_ms[-1]],
                              "above" if nvs[name][months[-1]] > qm
                              else "below"))
    algo.log("P2B1_PORT done")


def _errata(algo):
    """RQ1-FINAL-ERRATA (2026-11-17): (1) full TQQQ episode inventory +
    per-scenario substitution census vs the 279-month ledger; (2) 2020-03
    daily decomposition of the 2.17pp model residual; (3) PRE10 config +
    sign under both model configurations. Reporting-only; frozen engine
    and scenario results untouched."""
    algo.log("P2B1_ERR begin v%s" % __version__)
    # ---- item 1: full episode inventory from the validated ledger ----
    rows, rets, caos_cut, off, months, offret, offnav = _p3modeb(algo)
    eps = [m for m in months if rows[m]["eff"].get("TQQQ", 0.0) > 1e-9]
    blocks = _blocks(eps)
    pre_eps = [b for b in blocks if b[0] < _PRE]
    pre_ms = [m for b in pre_eps for m in b]
    post_ms = [m for m in eps if m >= _PRE]
    algo.log("P2B1_EPX total_eps=%d total_months=%d total_wm=%.3f"
             % (len(blocks), len(eps),
                sum(rows[m]["eff"]["TQQQ"] for m in eps)))
    algo.log("P2B1_EPX pre_eps=%d pre_months=%d pre_wm=%.3f "
             "post_eps=%d post_months=%d post_wm=%.3f"
             % (len(pre_eps), len(pre_ms),
                sum(rows[m]["eff"]["TQQQ"] for m in pre_ms),
                len(blocks) - len(pre_eps), len(post_ms),
                sum(rows[m]["eff"]["TQQQ"] for m in post_ms)))
    for b in pre_eps:
        ws = " ".join("%d:%.2f" % (m, rows[m]["eff"]["TQQQ"]) for m in b)
        algo.log("P2B1_EPL %d-%d n=%d wm=%.2f w=%s"
                 % (b[0], b[-1], len(b),
                    sum(rows[m]["eff"]["TQQQ"] for m in b), ws))
    # substitution census: every scenario covers/changes every pre month
    q, t, y = _data(algo)
    y_me = _me_rates(y)
    for name, s_bp, e, dr, und in _SCEN:
        if und == "QQQ":
            syn = {_mint(k): v for k, v in
                   _monthly(_model(q, y, s_bp, e, dr))
                   if 200305 <= _mint(k) < _PRE}
        else:
            syn = {k: v for k, v in
                   _model5(rets["QQQ"], y_me, s_bp, e, dr).items()
                   if 200305 <= k < _PRE}
        missing = [m for m in pre_ms if m not in syn]
        dmax = max(abs(syn[m] - _asset_ret(rets, caos_cut, "TQQQ", m))
                   for m in pre_ms) if pre_ms else 0.0
        nchg = sum(1 for m in pre_ms
                   if abs(syn[m] - _asset_ret(rets, caos_cut, "TQQQ", m))
                   > 1e-12)
        algo.log("P2B1_SUBC t=%s n_pre=%d missing=%d n_changed=%d "
                 "maxdiff_bp=%.1f" % (name, len(pre_ms), len(missing),
                                      nchg, dmax * 1e4))
    algo.log("P2B1_EPX bull0307_n=%d gfc_n=%d other_n=%d"
             % (len([m for m in pre_ms if 200305 <= m <= 200709]),
                len([m for m in pre_ms if 200710 <= m <= 200906]),
                len([m for m in pre_ms
                     if not (200305 <= m <= 200906)])))
    # ---- item 2: 2020-03 daily decomposition (CALBEST from VAL3) ----
    s_c, e_c = 50, 0.0090
    rt_d = t.pct_change().dropna()
    rq_d = q.pct_change().dropna()
    df = pd.concat([rq_d, rt_d], axis=1, join="inner").dropna()
    rq2, rt2 = df.iloc[:, 0], df.iloc[:, 1]
    y2 = y.reindex(df.index).ffill()
    rm_d = 3.0 * rq2 - 2.0 * (y2 + s_c / 1e4) / 252.0 - e_c / 252.0
    e_d = rt2 - rm_d
    w = (df.index >= "2010-03-01") & (df.index <= "2023-02-28")
    gd = (e_d[w] / 3.0).values
    xq = rq2[w].values
    b_fit = float(np.cov(gd, xq, ddof=1)[0, 1] / np.var(xq, ddof=1))
    a_fit = float(np.mean(gd) - b_fit * np.mean(xq))
    r2 = 1.0 - float(np.var(gd - (a_fit + b_fit * xq), ddof=1)) \
        / float(np.var(gd, ddof=1))
    algo.log("P2B1_EX1 n=%d a_bp_per_day=%+.2f b_per_unit=%+.5f r2=%.3f "
             "(gap_x = e/3 = implied underlying minus QQQ, cost-equal)"
             % (int(w.sum()), a_fit * 1e4, b_fit, r2))
    idx_str = df.index.strftime("%Y-%m")
    for ym in ("2011-08", "2018-12", "2020-02", "2020-03", "2022-04"):
        mm = idx_str == ym
        if not bool(mm.any()):
            continue
        real = float((1.0 + rt2[mm]).prod() - 1.0)
        modl = float((1.0 + rm_d[mm]).prod() - 1.0)
        ed = e_d[mm]
        pred = float((a_fit + b_fit * rq2[mm]).sum())
        algo.log("P2B1_EXM m=%s n=%d real_mo=%+.4f model_mo=%+.4f "
                 "gap_pp=%+.2f sum_e_bp=%+.1f fit_pred_bp=%+.1f "
                 "resid_bp=%+.1f fin_chg_bp=%.1f"
                 % (ym, int(mm.sum()), real, modl, (real / (1.0 + modl)
                                                    - 1.0) * 100.0,
                    float(ed.sum()) * 1e4, pred * 1e4,
                    (float(ed.sum()) - pred) * 1e4,
                    float(2.0 * y2[mm].sum()) / 252.0 * 1e4))
    mm = idx_str == "2020-03"
    mrows = [(ts, float(rq2[ts]), float(rt2[ts]), float(rm_d[ts]),
              float(e_d[ts])) for ts in df.index[mm]]
    for ts, rq3, rt3, rm3, ed3 in mrows:
        algo.log("P2B1_EXD %s rq=%+.4f rt=%+.4f rm=%+.4f e=%+.4f"
                 % (ts.date(), rq3, rt3, rm3, ed3))
    top = sorted(mrows, key=lambda r: abs(r[4]), reverse=True)[:3]
    g20 = float((1.0 + rt2[mm]).prod() / (1.0 + rm_d[mm]).prod() - 1.0)
    algo.log("P2B1_EX2 mar20 sum_e_pp=%+.2f compounded_gap_pp=%+.2f "
             "top3=%s" % (sum(r[4] for r in mrows) * 100.0, g20 * 100.0,
                          " ".join("%s(%+.2f)" % (r[0].date(), r[4] * 100.0)
                                   for r in top)))
    # ---- item 3: PRE10 config + sign under both configurations ----
    ds = DmsReturnsParser().parse(algo.download(str(algo.get_parameter(
        "p2a2_url", _DMS_URL))))
    dms_t = {_mint(m): v for m, v in ds.series("TQQQ") if v is not None}
    dms_pre = [("%04d-%02d" % (m // 100, m % 100), dms_t[m])
               for m in _ym_range(200305, 201002) if m in dms_t]
    dc = _nav([v for _, v in dms_pre])
    for label, s_bp, e in (("CALBEST_S2cfg", s_c, e_c),
                           ("CENTRAL_S1cfg", 100, 0.0095)):
        m3p = [p for p in _monthly(_model(q, y, s_bp, e, 0.0))
               if 200305 <= _mint(p[0]) < _PRE]
        n, corr, te, bias, vr, wr = _pm(_align(m3p, dms_pre))
        mc = _nav([v for _, v in m3p])
        algo.log("P2B1_EXP10 cfg=%s n=%d corr=%.4f te_mo_bp=%.1f "
                 "bias_mo_bp=%+.1f dms_cum=%.4f mod_cum=%.4f "
                 "mod_minus_dms_pp=%+.2f"
                 % (label, n, corr, te, bias, dc, mc,
                    (mc / dc - 1.0) * 100.0))
    algo.log("P2B1_ERR done (bias = mean(model - DMS); positive = model "
             "richer)")


def b1_run(algo):
    task = str(algo.get_parameter("p2b1_task", "validate"))
    if task == "validate":
        _validate(algo)
    elif task == "port":
        _port(algo)
    elif task == "errata":
        _errata(algo)
    elif task == "p2b2a":
        from catalyst300_p2b2a import b2a_run
        b2a_run(algo)
    else:
        raise ValueError("unknown p2b1_task %r" % task)
