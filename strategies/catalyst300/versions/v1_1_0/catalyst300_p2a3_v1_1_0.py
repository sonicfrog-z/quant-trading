"""Catalyst 300 Phase 2A-3 forensic probes (validation-only).

Dispatched from the p2a2 harness with p2a2_task=p0; never subscribes,
never orders, never touches the frozen v1.0.0 trading rules.

  p0 - Priority 0 forensics: reconstruct the official Aug-Oct 2020
       -27.2% month-end drawdown that the Phase 2A-2 recon missed.
       Replays the frozen _step rules over 2003-05..2022-12 under BOTH
       Smart Leverage FSM variants (persist=False = the recon-as-built
       superseded logic; persist=True = the frozen p1c engine),
       logging month-end decisions/holdings/NAV around 2020 plus
       deployment events for 2015-2022, the raw source columns over
       Jun 2020 - Jan 2021, and the official 100% TQQQ local path.
       Official holdings (100% TQQQ Jun 2020 - Jan 2021) are
       user-supplied official DMS allocation-history facts.
"""

__version__ = "0.1.0"

from datetime import datetime

from AlgorithmImports import *  # noqa: F401,F403 - Resolution, Fred

from catalyst300_core import EnergyBreakerFSM, SmartLeverageFSM
from catalyst300_history import DmsReturnsParser
from catalyst300_p2a2 import _DMS_URL, _chain, _fred_hist, _ym_range

_COLS = ("TQQQ", "QQQ", "XLE", "CAOS", "IEF")
_EV_LO = 201501


def _asset_ret(rets, caos_cut, col, m):
    if col == "CAOS" and m < caos_cut:
        col = "IEF"  # official IEF-for-CAOS pre-2013-09 proxy
    return rets.get(col, {}).get(m, 0.0)


def _advance(algo, xle, sig):
    algo._cb_sweep([(sig, xle[sig])], sig)
    return algo._step(sig)


def _row(algo, p, m, info, r, nav, pk):
    dd = 1.0 - nav / pk if pk > 0 else 0.0
    algo.log("P2A3_P0M p=%d ym=%d cell=%s reg=%s eff=%s sl=%s/%d tr=%s "
             "cb=%d r=%+.4f nav=%.4f dd=%+.4f"
             % (p, m, info["cell"], algo._alloc_str(info["regime"]),
                algo._alloc_str(info["effective"]), info["sl_state"],
                info["sl_months"], info["transition"] or "-",
                1 if info["cb_active"] else 0, r, nav, -dd))


def _pass(algo, persist, rets, caos_cut, xle, ath0):
    p = 1 if persist else 0
    algo._cb = EnergyBreakerFSM()
    algo._cb_active = False
    algo._regime_alloc = {}
    algo._regime_is_xle_full = False
    algo._sl_fsm = SmartLeverageFSM(persist=persist)
    algo._mirror_sl()
    algo._sl_fsm.ath = ath0
    prev_info = algo._step(200304)
    prev_eff = prev_info["effective"]
    nav, pk, pk_ym = 1.0, 1.0, 200305
    ddmax, tr_ym, rec_ym = 0.0, None, None
    depl = []
    lo, hi = (202003, 202104) if not persist else (201901, 202212)
    for m in _ym_range(200305, 202212):
        r = sum(w * _asset_ret(rets, caos_cut, k, m)
                for k, w in prev_eff.items())
        monthly_r = r
        nav *= 1.0 + r
        if nav >= pk:
            pk, pk_ym = nav, m
        dd = 1.0 - nav / pk
        if dd > ddmax:
            ddmax, tr_ym = dd, m
        elif rec_ym is None and tr_ym is not None and nav >= pk:
            rec_ym = m
        if lo <= m <= hi:
            _row(algo, p, m, prev_info, r, nav, pk)
        info = _advance(algo, xle, m)
        tr = info["transition"]
        if tr == "deploy":
            depl.append([m, None])
        elif tr and tr.startswith("exit") and depl and depl[-1][1] is None:
            depl[-1][1] = m
        if persist and m >= _EV_LO:
            last = getattr(algo, "_p0_last", None)
            fire = (bool(tr) or info["cb_active"] != (
                last["cb"] if last else False)
                or info["sl_state"] != (last["sl"] if last else "idle")
                or info["sl_months"] == 1)
            if fire:
                algo.log("P2A3_P0EV p=1 ym=%d cell=%s trans=%s sl=%s/%d "
                         "cb=%d regime=%s"
                         % (m, info["cell"], tr or "-",
                            info["sl_state"], info["sl_months"],
                            1 if info["cb_active"] else 0,
                            algo._alloc_str(info["regime"])))
        prev_info, prev_eff = info, info["effective"]
        algo._p0_last = {"cb": info["cb_active"], "sl": info["sl_state"]}
    segs = " ".join("%d-%d" % (s, e or 202212) for s, e in depl)
    algo.log("P2A3_P0_DD p=%d maxdd=%.4f ddpeak=%d ddlow=%d nav_end=%.4f"
             % (p, ddmax, pk_ym, tr_ym or 0, nav))
    algo.log("P2A3_P0_DEP p=%d n=%d %s" % (p, len(depl), segs))
    return depl


def p0(algo):
    algo.log("P2A3_P0 begin v%s" % __version__)
    ds = DmsReturnsParser().parse(
        algo.download(str(algo.get_parameter("p2a2_url", _DMS_URL))))
    rets = {c: {int(m[:4] + m[5:7]): v for m, v in ds.series(c)
                if v is not None} for c in set(_COLS) | {"IWB", "BIL"}}
    caos_cut = int(ds.first_valid("CAOS")[:4] + ds.first_valid("CAOS")[5:7])
    # ---- window source columns (evidence, independent of any pass) ----
    for m in _ym_range(202006, 202102):
        algo.log("P2A3_P0_SRC ym=%d %s" % (m, " ".join(
            "%s=%+.4f" % (c, rets[c].get(m, float("nan")))
            for c in _COLS)))
    # ---- official local path: 100% TQQQ Jun 2020 - Jan 2021 ----
    nav, pk = 1.0, 1.0
    ddmax, ddpk, ddtr = 0.0, None, None
    for m in _ym_range(202006, 202101):
        nav *= 1.0 + rets["TQQQ"][m]
        if nav >= pk:
            pk = nav
        dd = 1.0 - nav / pk
        if dd > ddmax:
            ddmax, ddpk, ddtr = dd, m, m
        algo.log("P2A3_P0_OFF ym=%d nav=%.6f dd=%+.4f" % (m, nav, -dd))
    c29 = (1.0 + rets["TQQQ"][202009]) * (1.0 + rets["TQQQ"][202010]) - 1.0
    algo.log("P2A3_P0_OFF_SUM cum=%.6f sep_oct=%+.6f maxdd=%.4f pk=%d tr=%d"
             % (nav, c29, ddmax, ddpk or 0, ddtr or 0))
    # ---- seeded frozen-input state (recon-identical) ----
    qqq = _chain(ds.series("QQQ"))
    xle = _chain(ds.series("XLE"))
    algo._me_closes = {"IWB": _chain(ds.series("IWB")), "QQQ": qqq,
                       "BIL": _chain(ds.series("BIL")), "XLE": xle}
    algo._fix_cb = True
    prior = [v for k, v in qqq.items() if k < 200305]
    ath0 = max(prior)
    algo.log("P2A3_P0_ATH0 ath0=%.6f months=%d" % (ath0, len(prior)))
    s5 = _fred_hist(algo, "T5YIE", datetime(2003, 1, 1),
                    datetime(2026, 9, 1)) * 100.0
    algo._t5_dates = [ts.date() for ts in s5.index]
    algo._t5_vals = [float(v) for v in s5.values]
    algo._t5yie = algo.add_data(Fred, "T5YIE", Resolution.DAILY).symbol
    algo.log("P2A3_P0_T5 seed_obs=%d" % len(s5))
    depl0 = _pass(algo, False, rets, caos_cut, xle, ath0)
    depl1 = _pass(algo, True, rets, caos_cut, xle, ath0)
    algo.log("P2A3_P0_DONE p0=%d p1=%d" % (len(depl0), len(depl1)))
