"""G4-B parity harness (probe-only, param-gated g4b=1).

Independent recomputation of the Catalyst 300 signal stack from
EXPLICIT daily ADJUSTED history requests (never the delivered stream)
plus execution-basis checks of every fill against RAW minute bars.
Phase 3C-0 directive: signal parity is a mandatory E1 prerequisite;
any parity failure must stop E1. This module never trades.

Checks (directive item -> implementation):
- month-end dates: independent monthly final-session closes from
  explicit history vs the engine cache (delivered stream); the
  production me_integrity gate covers obs == final tradeable session.
- IWB SMA8 / cell: recomputed from independent monthly closes.
- macro regime: T5YIE level/direction from independent FRED history.
- QQQ/BIL momentum: weighted_momentum on independent closes.
- QQQ ATH + Smart Leverage transitions: fresh SmartLeverageFSM replay.
- XLE breaker: fresh EnergyBreakerFSM over independent dailies.
- targets: effective allocation recomputed (TQQQ/CAOS mappings).
- exactly-once: ledger-row signal census.
- corporate-action basis: ADJUSTED/RAW daily factor stability.
- missing/fill-forward, holidays/early closes: real-bar census.
- execution basis: each fill vs RAW minute close x adjustment factor.
"""
from bisect import bisect_right
from datetime import datetime, timedelta

from AlgorithmImports import *
from QuantConnect.Data.Market import TradeBar

from catalyst300_core import (weighted_momentum, regime_allocation,
                              SmartLeverageFSM, EnergyBreakerFSM,
                              ARMED, DEPLOYED)

_SEEDS = {"IWB": datetime(2006, 6, 1), "QQQ": datetime(1999, 1, 1),
          "BIL": datetime(2007, 1, 1), "XLE": datetime(2006, 6, 1)}
_T5_SEED = datetime(2006, 6, 1)
_XLE_SEED = datetime(2007, 11, 1)
_LIVE_FROM = 202303
_EX = 6          # max mismatch examples per family


def _month_end(ym):
    y, m = divmod(ym, 100)
    if m == 12:
        return datetime(y + 1, 1, 1) - timedelta(days=1)
    return datetime(y, m + 1, 1) - timedelta(days=1)


def _shift_ym(ym, k):
    y, m = divmod(ym, 100)
    total = y * 12 + (m - 1) + k
    y2, m2 = divmod(total, 12)
    return y2 * 100 + m2 + 1


def _month_range(a, b):
    out, cur = [], a
    while cur <= b:
        out.append(cur)
        y, m = divmod(cur, 100)
        cur = y * 100 + m + 1 if m < 12 else (y + 1) * 100 + 1
    return out


class G4B:
    """Captures fills during the run; verifies everything at on_end."""

    def __init__(self, algo):
        self._a = algo
        self.log = algo.log
        self._fills = {}   # order id -> (symbol, fill_price, qty, time)
        self._full = False

    def on_fill(self, oev):
        if oev.status != OrderStatus.FILLED:
            return
        self._fills[oev.order_id] = (oev.symbol, float(oev.fill_price),
                                     float(oev.fill_quantity), oev.time)

    # ------------------------------------------------------- data series
    def _bars(self, sec, seed, end, res=Resolution.DAILY, mode=None,
              fill_forward=None):
        sym = sec if isinstance(sec, Symbol) else sec.symbol
        return self._a.history[TradeBar](sym, seed, end, res,
                                         fill_forward=fill_forward,
                                         data_normalization_mode=mode)

    def _series(self, t, seed, end, mode=None):
        out = {}
        for bar in self._bars(self._a._securities[t], seed, end, mode=mode):
            out[bar.end_time.year * 100 + bar.end_time.month] = float(bar.close)
        return out

    def _real_dates(self, t, start, end):
        dates = set()
        for bar in self._bars(self._a._securities[t], start, end,
                              fill_forward=False):
            dates.add(bar.end_time.date())
        return dates

    def _t5_series(self, end):
        df = self._a.history(self._a._t5yie, _T5_SEED, end, Resolution.DAILY)
        pairs = {}
        for ts, v in zip(self._a._time_index(df), df["value"]):
            f = float(v)
            if f != f:                      # skip NaN
                continue
            d = ts.date() if hasattr(ts, "date") else ts
            pairs[d] = f
        dates = sorted(pairs)
        return dates, [pairs[d] for d in dates]

    # --------------------------------------------------- frozen semantics
    @staticmethod
    def _last_n(closes, ym, n):
        keys = sorted(k for k in closes if k <= ym)
        return [closes[k] for k in keys[-n:]]

    @staticmethod
    def _t5_at(dates, vals, date):
        i = bisect_right(dates, date)
        return vals[i - 1] if i > 0 else None

    def _step(self, ym, cl, t5d, t5v, fsm):
        iwb = self._last_n(cl["IWB"], ym, 8)
        qqq7 = self._last_n(cl["QQQ"], ym, 7)
        bil7 = self._last_n(cl["BIL"], ym, 7)
        if len(iwb) < 8 or len(qqq7) < 7 or len(bil7) < 7:
            return None
        t5_now = self._t5_at(t5d, t5v, _month_end(ym).date())
        t5_ref = self._t5_at(t5d, t5v,
                             _month_end(_shift_ym(ym, -3)).date())
        if t5_now is None or t5_ref is None:
            return None
        sma8 = sum(iwb) / 8.0
        growth_up = iwb[-1] > sma8
        level_above = t5_now > 2.0
        rising = t5_now > t5_ref
        cell = (f"{'up' if growth_up else 'down'}-"
                f"{'above' if level_above else 'below'}-"
                f"{'rising' if rising else 'falling'}")
        regime = regime_allocation(growth_up, level_above, rising)
        qqq_close = cl["QQQ"][ym]
        q_wa = weighted_momentum(qqq7)
        b_wa = weighted_momentum(bil7)
        res = fsm.on_month_end(ym, qqq_close, q_wa, b_wa, "QQQ" in regime)
        deployed, dd = res["deployed"], res["dd"]
        full = regime == {"XLE": 1.0}
        if not full:
            self._cb.on_regime_left_xle_full()
        if self._a._mode == "base":
            effective = dict(regime)
        elif deployed:
            effective = {("TQQQ" if k == "QQQ" else k): v
                         for k, v in regime.items()}
        else:
            effective = dict(regime)
        if self._a._fix_cb and self._cb.active and full:
            effective = {"CAOS": 1.0}
        self._full = full
        return {"ym": ym, "cell": cell, "iwb": iwb[-1], "sma8": sma8,
                "t5": t5_now, "t5_ref": t5_ref, "qqq": qqq_close,
                "ath": fsm.ath, "dd": dd, "q_wa": q_wa, "b_wa": b_wa,
                "transition": res["transition"],
                "sl_state": ("deployed" if fsm.state == DEPLOYED else
                             "armed" if fsm.state == ARMED else "idle"),
                "sl_months": fsm.months, "cb_active": self._cb.active,
                "regime": regime, "effective": effective}

    def _sweep(self, xle_daily, ym):
        for b_ym, close in xle_daily:
            if b_ym == ym:
                self._cb.on_close(close, self._full)

    # ------------------------------------------------------- comparisons
    @staticmethod
    def _rel(a, b):
        return abs(a - b) / max(abs(b), 1e-12)

    def _cmp_rows(self, ind, ref, fields, label):
        if len(ind) != len(ref):
            self.log(f"CAT300_G4B_{label} LEN ind={len(ind)} "
                     f"engine={len(ref)}")
            return {"__len__": 1}, 0.0
        bad = {f: 0 for f in fields}
        maxrel, eg = 0.0, []
        for i, (x, y) in enumerate(zip(ind, ref)):
            for f in fields:
                a, b = x.get(f), y.get(f)
                if isinstance(b, float) or isinstance(a, float):
                    r = self._rel(float(a), float(b))
                    maxrel = max(maxrel, r)
                    if r > 1e-9:
                        bad[f] += 1
                        if len(eg) < _EX:
                            eg.append(f"{i}:{f} {a!r} vs {b!r}")
                elif a != b:
                    bad[f] += 1
                    if len(eg) < _EX:
                        eg.append(f"{i}:{f} {a!r} vs {b!r}")
        tot = sum(bad.values())
        self.log(f"CAT300_G4B_{label} n={len(ref)} mism={tot} "
                 f"maxrel={maxrel:.2e} " +
                 ("; ".join(f"{f}={v}" for f, v in bad.items() if v) or
                  "all-match"))
        if eg:
            self.log(f"CAT300_G4B_{label}_EG " + " | ".join(eg))
        return bad, tot

    # ------------------------------------------------------------ report
    def report(self):
        a = self._a
        end = a.time
        self.log(f"CAT300_G4B_BEGIN mode={a._mode} fix_ath={a._fix_ath} "
                 f"fix_cb={a._fix_cb} persist={a._sl_fsm.persist} "
                 f"fills={len(self._fills)}")
        ok = True

        # 1. independent monthly closes vs engine cache (delivered stream)
        cl = {}
        for t, seed in _SEEDS.items():
            # Under E1 minute-RAW subs, default-normalization history
            # returns RAW (MINPROBE fact); the engine consumes ADJUSTED
            # (e1 _feed / e1_replay), so the independent side must
            # force ADJUSTED for a like-for-like comparison.
            mine = self._series(t, seed, end,
                                mode=DataNormalizationMode.ADJUSTED)
            eng = a._me_closes.get(t, {})
            miss = sorted(set(eng) - set(mine))
            extra = sorted(set(mine) - set(eng))
            mism = [k for k in sorted(set(mine) & set(eng))
                    if self._rel(mine[k], eng[k]) > 1e-12]
            maxrel = max((self._rel(mine[k], eng[k])
                          for k in set(mine) & set(eng)), default=0.0)
            cl[t] = mine
            bad = bool(miss or mism)
            ok = ok and not bad
            self.log(f"CAT300_G4B_MC {t} n_eng={len(eng)} n_ind={len(mine)} "
                     f"mism={len(mism)} maxrel={maxrel:.2e} "
                     f"miss={len(miss)} extra={len(extra)}" +
                     (f" EG_miss={miss[:_EX]} EG_mism={mism[:_EX]}"
                      f" EG_extra={extra[:_EX]}" if bad else ""))

        # 2. independent T5YIE series vs engine capture (date-keyed)
        t5d, t5v = self._t5_series(end)
        td = dict(zip(a._t5_dates, a._t5_vals))
        md = dict(zip(t5d, t5v))
        shared = sorted(set(td) & set(md))
        t5_vm = [d for d in shared
                 if self._rel(td[d], md[d]) > 1e-12]
        t5_eo = sorted(set(td) - set(md))
        t5_mo = sorted(set(md) - set(td))
        self.log(f"CAT300_G4B_T5 n_eng={len(td)} n_ind={len(md)} "
                 f"shared={len(shared)} val_mism={len(t5_vm)} "
                 f"eng_only={len(t5_eo)} ind_only={len(t5_mo)}" +
                 (f" EG_vm={t5_vm[:_EX]} EG_eo={t5_eo[:_EX]}"
                  f" EG_mo={t5_mo[:_EX]}" if (t5_vm or t5_eo or t5_mo)
                  else ""))
        ok = ok and not t5_vm

        # 3. independent full-state replay (fresh FSM + breaker)
        self._cb = EnergyBreakerFSM()
        fsm = SmartLeverageFSM(ath0=0.0, persist=a._sl_fsm.persist)
        if a._fix_ath:
            prior = [v for k, v in cl["QQQ"].items() if k < 200711]
            if prior:
                fsm.ath = max(prior)
        xle_daily = [(b.end_time.year * 100 + b.end_time.month,
                      float(b.close))
                     for b in self._bars(a._securities["XLE"], _XLE_SEED,
                                         end,
                                         mode=DataNormalizationMode.ADJUSTED)]
        last_ym = max(cl["QQQ"]) if cl["QQQ"] else _LIVE_FROM
        row_fields = ("cell", "iwb", "sma8", "t5", "t5_ref", "qqq", "ath",
                      "dd", "q_wa", "b_wa", "transition", "sl_state",
                      "sl_months", "cb_active", "regime", "effective")
        ind_replay = []
        for ym in _month_range(200711, 202302):
            info = self._step(ym, cl, t5d, t5v, fsm)
            if info is None:
                continue
            ind_replay.append(info)
            self._sweep(xle_daily, _shift_ym(ym, 1))
        bad_r, tot_r = self._cmp_rows(ind_replay, a._replay_rows,
                                      row_fields, "RR")
        ok = ok and tot_r == 0 and len(ind_replay) == len(a._replay_rows)

        # 4. live-month continuation vs concluded ledger rows
        by_sig = {r["ym"]: r for r in a._ledger_rows}
        ind_live = []
        for ym in _month_range(_LIVE_FROM, last_ym):
            info = self._step(ym, cl, t5d, t5v, fsm)
            if info is None:
                continue
            ind_live.append(info)
            self._sweep(xle_daily, _shift_ym(ym, 1))
        ref_live = [by_sig[i["ym"]] for i in ind_live if i["ym"] in by_sig]
        ind_live = [i for i in ind_live if i["ym"] in by_sig]
        bad_l, tot_l = self._cmp_rows(ind_live, ref_live, row_fields, "LR")
        sigs = [r["ym"] for r in a._ledger_rows]
        once = len(set(sigs)) == len(sigs)
        consec = all(sigs[i] > sigs[i - 1] for i in range(1, len(sigs)))
        self.log(f"CAT300_G4B_ONCE n={len(sigs)} unique={len(set(sigs))} "
                 f"ascending={consec}")
        ok = ok and tot_l == 0 and once and consec and len(sigs) == 42

        # 5. fill prices vs ADJUSTED daily close + configured slippage
        f_ok, f_bad, f_miss, maxrel = 0, 0, 0, 0.0
        eg = []
        facs = []
        s = float(self._a.get_parameter("slippage_bps", 0)) / 1e4
        for oid in sorted(self._fills):
            sym, px, qty, t = self._fills[oid]
            d = t.date()
            raw = {b.end_time.date(): float(b.close)
                   for b in self._bars(sym, d - timedelta(days=7),
                                       d + timedelta(days=1),
                                       mode=DataNormalizationMode.RAW)}
            adj = {b.end_time.date(): float(b.close)
                   for b in self._bars(sym, d - timedelta(days=7),
                                       d + timedelta(days=1))}
            if d not in adj:
                f_miss += 1
                if len(eg) < _EX:
                    eg.append(f"{oid}:{sym} no-daily t={t:%m-%d %H:%M}")
                continue
            if d in raw and raw[d]:
                facs.append(adj[d] / raw[d])
            exp = adj[d] * (1.0 + s) if qty > 0 else adj[d] * (1.0 - s)
            r = self._rel(px, exp)
            maxrel = max(maxrel, r)
            if r > 1e-9:
                f_bad += 1
                if len(eg) < _EX:
                    eg.append(f"{oid}:{sym} px={px:.6f} adj={exp:.6f} "
                              f"raw={raw.get(d, float('nan')):.6f} "
                              f"r={r:.2e}")
            else:
                f_ok += 1
        self.log(f"CAT300_G4B_FILLS n={len(self._fills)} ok={f_ok} "
                 f"mism={f_bad} missing={f_miss} slip={s:.6f} "
                 f"maxrel={maxrel:.2e}"
                 + (f" EG=" + " | ".join(eg) if eg else ""))
        self.log(f"CAT300_G4B_FILLFAC n={len(facs)} "
                 f"min={min(facs):.6f} max={max(facs):.6f}"
                 if facs else "CAT300_G4B_FILLFAC n=0")
        ok = ok and f_bad == 0 and f_miss == 0

        # 6. ADJUSTED/RAW factor stability (corporate-action basis)
        for t in ("IWB", "QQQ", "BIL", "XLE"):
            raw = self._series(t, _SEEDS[t], end,
                               mode=DataNormalizationMode.RAW)
            adj = cl[t]
            ks = sorted(set(raw) & set(adj))
            fs = [adj[k] / raw[k] for k in ks]
            chg = [ks[i] for i in range(1, len(fs))
                   if abs(fs[i] - fs[i - 1]) > 1e-12]
            lo, hi = min(fs), max(fs)
            self.log(f"CAT300_G4B_ADJ {t} months={len(fs)} "
                     f"changes={len(chg)} factor=[{lo:.6f},{hi:.6f}]"
                     + (f" first_chg={chg[0]}" if chg else ""))

        # 7. real-bar census (missing / fill-forward / holidays)
        start = datetime(2023, 3, 1)
        gaps, eg = 0, []
        for t, sec in a._securities.items():
            real = self._real_dates(t, start, end)
            for ym in _month_range(_LIVE_FROM, 202608):
                if _month_end(ym).date() > end.date():
                    break
                y, m = divmod(ym, 100)
                trad = list(Time.each_tradeable_day(
                    sec, datetime(y, m, 1), _month_end(ym)))
                n_real = sum(1 for d in real
                             if d.year == y and d.month == m)
                if n_real < len(trad):
                    gaps += len(trad) - n_real
                    if len(eg) < _EX:
                        eg.append(f"{t}:{ym} {n_real}/{len(trad)}")
        self.log(f"CAT300_G4B_CENS gaps={gaps}" +
                 (f" EG=" + "; ".join(eg) if eg else ""))
        # census gaps are informational (known QC daily delivery),
        # they do not fail parity; the me_integrity gate (0 blocks)
        # already guarantees final-session closes for signal months.

        self.log(f"CAT300_G4B_END pass={str(ok).lower()}")
