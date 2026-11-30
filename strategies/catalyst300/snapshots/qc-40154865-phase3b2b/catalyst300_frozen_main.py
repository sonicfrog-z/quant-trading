"""Catalyst 300 Quant Strategy - Phase 1B (corrected implementation).

Corrections vs the Phase 1 (v9) implementation, per the Phase 1B review and
the official Dual Momentum Systems documentation:
- Smart Leverage (findings 3.1/3.3): explicit finite state machine
  (catalyst300_core.SmartLeverageFSM). Every exit SPENDS the arming (one
  trigger, one deployment); no redeployment in the same month-end
  evaluation; redeployment requires a fresh arming month-end (QQQ >= 10%
  below its all-time-high month-end close) and a strictly later month-end
  with QQQ momentum > BIL momentum while the allocation includes QQQ. The
  legacy v9 behavior (arming survives exits, stale/same-step redeploy) is
  preserved under parameter variant="v9" via SmartLeverageLegacyFSM.
- QQQ ATH (finding 3.4): the all-time-high reference is initialized from
  all QQQ month-end closes BEFORE the replay window (history from 1999),
  capturing the March 2000 peak the official documentation cites; then
  updated incrementally with no look-ahead.
- Circuit breaker (finding 4.1): an active breaker now survives the
  month-end regime evaluation - the effective allocation is overridden to
  CAOS while the breaker is active and the regime is still XLE-full,
  identically in replay and live (v9 only did this in the replay seed).
- Execution tracking (finding 5.3): fill-aware via on_order_event; the
  submission-time snapshot is kept as the regression reference.

Modes (parameter "mode"): strategy | base | qqq_bh | qqq_bh95 | sl_tests.
  base = Base Catalyst (no TQQQ substitution, otherwise identical);
  qqq_bh95 = QQQ buy-and-hold with the same 5% cash buffer (95% exposure).
variant: p1b (default) | p1c (Smart Leverage arm persists) | v9 (legacy).
Exports: object store CSVs under catalyst300/<run_tag>-monthly.csv and
catalyst300/<run_tag>-daily.csv (bypasses the ~25k run-log cap).
exec_fill (parameter "exec_fill"): close (default, monthly orders fill at
  the month-start day's close) | open (08:00 ET pre-open submission, fills
  at the month-start day's open; entry unchanged).
compare_with (parameter "compare_with"): 0 (default) | 1 - diffs the run's
  filled orders against catalyst300_baseline.BASELINE_ORDERS (canonical v9
  order book) at on_end; logs CAT300_COMPARE(_DIFF).
"""

__version__ = "1.0.0"

from AlgorithmImports import *
from bisect import bisect_right
from math import isnan
import pandas as pd

from catalyst300_core import (SmartLeverageFSM, SmartLeverageLegacyFSM,
                              EnergyBreakerFSM, weighted_momentum,
                              regime_allocation, ARMED, DEPLOYED)
from catalyst300_perf import compute_stats, sharpe_grid
from catalyst300_baseline import BASELINE_ORDERS
from catalyst300_tests import run_all_tests
from catalyst300_recon import Recon


class BpsFeeModel:
    """Flat bps-of-notional fee per side. 0 bps reproduces Alpaca zero-commission."""

    def __init__(self, bps: float):
        self._bps = bps

    def get_order_fee(self, parameters) -> OrderFee:
        if self._bps <= 0.0:
            return OrderFee(CashAmount(0.0, "USD"))
        notional = abs(float(parameters.order.quantity)) * float(parameters.security.price)
        return OrderFee(CashAmount(notional * self._bps / 10000.0, "USD"))


class BpsSlippageModel:
    """Flat bps slippage as a per-share price delta (LEAN adds this to the fill)."""

    def __init__(self, bps: float):
        self._bps = bps

    def get_slippage_approximation(self, asset, order) -> float:
        return float(asset.price) * self._bps / 10000.0


class Catalyst300Algorithm(QCAlgorithm):
    """Catalyst 300 (Dual Momentum Systems, Randy Harris) - Phase 1B.

    Monthly regime: IWB vs SMA8 of month-end closes (growth), FRED T5YIE >2%
    (level) and vs value 3 months earlier (direction). Six-cell allocation
    table. Momentum: 0.25/0.25/0.50 of trailing 1/3/6-month returns of
    month-end adjusted closes; cash benchmark BIL. Smart Leverage and the
    energy circuit breaker as in catalyst300_core.py.
    """

    _TICKERS = ("IWB", "QQQ", "XLE", "TQQQ", "SGOL", "PDBC", "DBMF", "CAOS", "BIL")
    _REPLAY_FIRST = 200711
    _REPLAY_LAST = 202302

    # ------------------------------------------------------------ setup
    def initialize(self):
        self._mode = str(self.get_parameter("mode", "strategy"))
        # Full-mode data plumbing (month-end closes, XLE breaker); the
        # buy-and-hold modes subscribe only QQQ/BIL.
        self._full = self._mode not in ("qqq_bh", "qqq_bh95")
        self._variant = str(self.get_parameter("variant", "p1b"))
        self._run_tag = str(self.get_parameter("run_tag", self._mode))
        self._fee_bps = float(self.get_parameter("fee_bps", 0.0))
        self._slip_bps = float(self.get_parameter("slippage_bps", 2.0))
        self._log_replay = str(self.get_parameter("log_replay", "0")) == "1"
        self._log_ledger = str(self.get_parameter("log_ledger", "0")) == "1"
        self._fix_sl = self._fix_ath = self._fix_cb = self._variant in ("p1b", "p1c")

        self._ledger_rows = []
        self._replay_rows = []
        self._daily = []
        self._recon = Recon()
        self._rf_daily = {}
        self._order_stats = {"submitted": 0, "filled": 0, "invalid": 0}
        self._fills = []
        self._last_action = "seed"
        self._exports = str(self.get_parameter("exports", "0")) == "1"
        self._exec_fill = str(self.get_parameter("exec_fill", "close"))
        self._compare_with = str(self.get_parameter("compare_with", "0")) == "1"

        self.set_start_date(2023, 3, 6)
        self.set_cash(100000)
        self.set_benchmark("QQQ")

        if self._mode == "p2a2":
            self._full = False
            self._securities = {}
            self._t5yie = None
            self._dgs3mo = None
            from catalyst300_p2a2 import P2a2Harness
            P2a2Harness(self).run()
            return

        if self._mode == "sl_tests":
            self._run_tests()
            return

        if self._mode in ("qqq_bh", "qqq_bh95"):
            self.settings.free_portfolio_value_percentage = (
                0.05 if self._mode == "qqq_bh95" else 0.0)
            self._securities = {}
            for t in ("QQQ", "BIL"):
                self._subscribe(t)
            self._t5yie = None
            self._dgs3mo = None
            self.schedule.on(self.date_rules.on(2023, 3, 6),
                             self.time_rules.at(16, 31), self._bh_entry)
            return

        # strategy | base
        self.settings.free_portfolio_value_percentage = 0.05
        self._securities = {}
        for t in self._TICKERS:
            self._subscribe(t)
        self._t5yie = self.add_data(Fred, "T5YIE", Resolution.DAILY).symbol
        self._dgs3mo = self.add_data(Fred, "DGS3MO", Resolution.DAILY).symbol

        self._me_closes = {t: {} for t in self._TICKERS}
        self._t5_dates = []
        self._t5_vals = []

        # Smart Leverage (corrected or legacy replica per variant)
        self._sl_fsm = SmartLeverageFSM(
            persist=(self._variant == "p1c")) if self._fix_sl \
            else SmartLeverageLegacyFSM()
        self._sl_armed = False
        self._sl_armed_ym = 0
        self._sl_deployed = False
        self._sl_months = 0
        self._sl_events = []
        self._qqq_ath = 0.0

        # Circuit breaker
        self._cb = EnergyBreakerFSM()
        self._cb_active = False

        # Allocation state
        self._regime_alloc = {}
        self._regime_is_xle_full = False
        self._executed = {}
        self._pending = {}

        self._replay()

        # CAOS trades its first session 2023-03-06; its first daily bar arrives at
        # that session's close, so the entry decision runs after the close (fills
        # at the next open, 2023-03-07) to have a known price for sizing.
        self.schedule.on(self.date_rules.on(2023, 3, 6),
                         self.time_rules.at(16, 31), self._initial_decision)
        # exec_fill=open: submit pre-open (08:00 ET) so daily-bar market
        # orders fill at the month-start day's OPEN; "close" (default)
        # keeps the 09:45 submission (fills at that day's close). The
        # entry decision is unchanged: it already fills at the next open
        # and needs the prior close for CAOS sizing.
        hh, mm = (8, 0) if self._exec_fill == "open" else (9, 45)
        self.schedule.on(self.date_rules.month_start("QQQ"),
                         self.time_rules.at(hh, mm), self._monthly_decision)

        self.log(f"CAT300_INIT variant={self._variant} mode={self._mode} "
                 f"fee_bps={self._fee_bps} slip_bps={self._slip_bps} "
                 f"ath={self._qqq_ath:.2f} armed={self._sl_armed} "
                 f"deployed={self._sl_deployed} cb_active={self._cb_active} "
                 f"regime={self._alloc_str(self._regime_alloc)} "
                 f"pending={self._alloc_str(self._pending)}")
        self.log("CAT300_SL_HISTORY " + "; ".join(
            f"{e['start']}..{e['end']} months={e['months']} reason={e['reason'] or 'open'}"
            for e in self._sl_events))

    def _subscribe(self, ticker: str):
        sec = self.add_equity(ticker, Resolution.DAILY)
        sec.set_data_normalization_mode(DataNormalizationMode.ADJUSTED)
        sec.set_fee_model(BpsFeeModel(self._fee_bps))
        sec.set_slippage_model(BpsSlippageModel(self._slip_bps))
        self._securities[ticker] = sec

    def _run_tests(self):
        rows = run_all_tests()
        self._test_rows = rows
        for name, expected, actual, ok in rows:
            self.log(f"CAT300_TEST {name} expected={expected} actual={actual} "
                     f"{'PASS' if ok else 'FAIL'}")
        failed = [r[0] for r in rows if not r[3]]
        self.log(f"CAT300_TEST_SUMMARY total={len(rows)} "
                 f"failed={len(failed)} {' '.join(failed) if failed else 'NONE'}")

    # -------------------------------------------------------------- data
    def on_data(self, slice):
        if self._t5yie is not None and slice.contains_key(self._t5yie):
            point = slice[self._t5yie]
            v = float(point.value)
            if not isnan(v):
                d = point.end_time.date()
                if not self._t5_dates or d > self._t5_dates[-1]:
                    self._t5_dates.append(d)
                    self._t5_vals.append(v)
                elif d == self._t5_dates[-1]:
                    self._t5_vals[-1] = v
        if self._dgs3mo is not None and slice.contains_key(self._dgs3mo):
            point = slice[self._dgs3mo]
            v = float(point.value)
            if not isnan(v):
                self._rf_daily[point.end_time.date()] = \
                    (1.0 + v / 100.0) ** (1.0 / 252.0) - 1.0
        bar_end = None
        for t, sec in self._securities.items():
            if not slice.contains_key(sec.symbol):
                continue
            bar = slice[sec.symbol]
            if bar is None:
                continue
            bar_end = bar.end_time
            if self._full:
                self._me_closes[t][bar.end_time.year * 100 + bar.end_time.month] = \
                    float(bar.close)
        if self._full:
            xle_bar = slice.get(self._securities["XLE"].symbol)
            if xle_bar is not None:
                action = self._cb.on_close(float(xle_bar.close), self._regime_is_xle_full)
                self._cb_active = self._cb.active
                self._cb_act(action)
        if bar_end is not None:
            self._capture_day(bar_end.date())

    def _capture_day(self, d):
        row = (d, self.portfolio.total_portfolio_value,
               self.portfolio.total_holdings_value)
        if self._daily and self._daily[-1][0] == d:
            self._daily[-1] = row
        else:
            self._daily.append(row)
        self._recon.capture(self)

    # ------------------------------------------------------ state machine
    def _step(self, sig_ym: int):
        """Advance all monthly state to the signal month-end sig_ym."""
        iwb = self._last_n("IWB", sig_ym, 8)
        qqq7 = self._last_n("QQQ", sig_ym, 7)
        bil7 = self._last_n("BIL", sig_ym, 7)
        if len(iwb) < 8 or len(qqq7) < 7 or len(bil7) < 7:
            return None
        sig_end = self._month_end(sig_ym).date()
        t5_now, t5_obs = self._t5_at_obs(sig_end)
        t5_ref = self._t5_at(self._month_end(self._shift_ym(sig_ym, -3)).date())
        if t5_now is None or t5_ref is None:
            self.log(f"CAT300_WARN missing T5YIE at {sig_end}")
            return None

        sma8 = sum(iwb) / 8.0
        growth_up = iwb[-1] > sma8
        level_above = t5_now > 2.0
        rising = t5_now > t5_ref
        cell = (f"{'up' if growth_up else 'down'}-"
                f"{'above' if level_above else 'below'}-"
                f"{'rising' if rising else 'falling'}")
        regime = self._regime_allocation(growth_up, level_above, rising)
        has_qqq = "QQQ" in regime

        qqq_close = self._me_closes["QQQ"][sig_ym]
        q_wa = weighted_momentum(qqq7)
        b_wa = weighted_momentum(bil7)
        res = self._sl_fsm.on_month_end(sig_ym, qqq_close, q_wa, b_wa, has_qqq)
        self._mirror_sl()
        deployed, dd = res["deployed"], res["dd"]

        self._regime_alloc = regime
        self._regime_is_xle_full = regime == {"XLE": 1.0}
        if not self._regime_is_xle_full:
            self._cb.on_regime_left_xle_full()
            self._cb_active = self._cb.active

        if self._mode == "base":
            effective = dict(regime)
        elif deployed:
            effective = {("TQQQ" if k == "QQQ" else k): v
                         for k, v in regime.items()}
        else:
            effective = dict(regime)
        if self._fix_cb and self._cb_active and self._regime_is_xle_full:
            effective = {"CAOS": 1.0}

        return {"ym": sig_ym, "cell": cell, "iwb": iwb[-1], "sma8": sma8,
                "t5": t5_now, "t5_obs": t5_obs, "t5_ref": t5_ref,
                "growth_up": growth_up, "level_above": level_above,
                "rising": rising, "qqq": qqq_close, "ath": self._sl_fsm.ath,
                "dd": dd, "q_wa": q_wa, "b_wa": b_wa,
                "transition": res["transition"],
                "sl_state": ("deployed" if self._sl_deployed
                             else "armed" if self._sl_armed else "idle"),
                "sl_months": self._sl_months, "cb_active": self._cb_active,
                "regime": regime, "effective": effective}

    def _mirror_sl(self):
        self._sl_armed = self._sl_fsm.state == ARMED
        self._sl_deployed = self._sl_fsm.state == DEPLOYED
        self._sl_armed_ym = self._sl_fsm.armed_ym
        self._sl_months = self._sl_fsm.months
        self._sl_events = [dict(e) for e in self._sl_fsm.events]
        self._qqq_ath = self._sl_fsm.ath

    # ------------------------------------------------------------ breaker
    def _cb_sweep(self, xle_daily: list, ym: int):
        """State-only replay of the breaker over one month's daily closes."""
        for b_ym, close in xle_daily:
            if b_ym == ym:
                self._cb.on_close(close, self._regime_is_xle_full)
        self._cb_active = self._cb.active
    def _cb_act(self, action: str):
        if action == "trip":
            self._execute({"CAOS": 1.0}, "CAT300_CB_TRIP")
        elif action == "recover":
            if self._regime_is_xle_full:
                self._execute({"XLE": 1.0}, "CAT300_CB_RECOVER")

    # ------------------------------------------------------------- replay
    def _replay(self):
        """Seed the monthly signal state over 2007-11 .. 2023-02 so the live
        period starts with 15+ years of accumulated regime history."""
        end = datetime(2023, 3, 1)
        seeds = {"IWB": datetime(2006, 6, 1), "QQQ": datetime(1999, 1, 1),
                 "BIL": datetime(2007, 1, 1), "XLE": datetime(2006, 6, 1)}
        for t, s in seeds.items():
            self._me_closes[t] = self._fetch_me_closes(t, s, end)

        if self._fix_ath:
            prior = [v for k, v in self._me_closes["QQQ"].items()
                     if k < self._REPLAY_FIRST]
            if prior:
                self._sl_fsm.ath = max(prior)
                self.log(f"CAT300_ATH_INIT pre_replay_peak={self._sl_fsm.ath:.2f} "
                         f"months={len(prior)}")

        xle_daily = []
        for bar in self.history[TradeBar](self._securities["XLE"].symbol,
                                          datetime(2007, 11, 1), end,
                                          Resolution.DAILY):
            xle_daily.append((bar.end_time.year * 100 + bar.end_time.month,
                              float(bar.close)))

        df = self.history(self._t5yie, datetime(2006, 6, 1), end, Resolution.DAILY)
        if df is not None and not df.empty and "value" in df.columns:
            for t_idx, v in zip(self._time_index(df), df["value"]):
                f = float(v)
                if not isnan(f):
                    d = t_idx.date() if hasattr(t_idx, "date") else t_idx
                    if not self._t5_dates or d > self._t5_dates[-1]:
                        self._t5_dates.append(d)
                        self._t5_vals.append(f)

        months = self._month_range(self._REPLAY_FIRST, self._REPLAY_LAST)
        count = 0
        for ym in months:
            info = self._step(ym)
            if info is None:
                continue
            count += 1
            self._replay_rows.append(info)
            self._cb_sweep(xle_daily, self._shift_ym(ym, 1))
            if self._log_replay:
                self.log(f"CAT300_REPLAY {ym} cell={info['cell']} "
                         f"iwb={info['iwb']:.2f} sma8={info['sma8']:.2f} "
                         f"t5={info['t5']:.2f} t5ref={info['t5_ref']:.2f} "
                         f"dd={info['dd']:.3f} qwa={info['q_wa']:.4f} "
                         f"bwa={info['b_wa']:.4f} "
                         f"alloc={self._alloc_str(info['effective'])}")

        if self._mode == "base":
            effective = dict(self._regime_alloc)
        elif self._sl_deployed:
            effective = {("TQQQ" if k == "QQQ" else k): v
                         for k, v in self._regime_alloc.items()}
        else:
            effective = dict(self._regime_alloc)
        if self._cb_active and self._regime_is_xle_full:
            effective = {"CAOS": 1.0}
        self._pending = effective
        self.log(f"CAT300_REPLAY_SUMMARY months={count} "
                 f"deployments={len(self._sl_events)} "
                 f"qqq_ath={self._qqq_ath:.2f} armed={self._sl_armed} "
                 f"deployed={self._sl_deployed} cb_active={self._cb_active} "
                 f"regime={self._alloc_str(self._regime_alloc)} "
                 f"pending={self._alloc_str(effective)}")

    # ---------------------------------------------------------- decisions
    def _bh_entry(self):
        self.set_holdings(self._securities["QQQ"].symbol, 1.0)
        self.log("BH_ENTRY QQQ, fills at 2023-03-07 open")

    def _initial_decision(self):
        if not self._pending:
            self.log("CAT300_WARN no replayed target on entry")
            return
        self._execute(self._pending, "CAT300_INITIAL")
        self.log(f"CAT300_ENTRY {self.time.date()} "
                 f"regime={self._alloc_str(self._regime_alloc)} "
                 f"pending={self._alloc_str(self._pending)} "
                 f"armed={self._sl_armed} deployed={self._sl_deployed} "
                 f"cb_active={self._cb_active}")

    def _monthly_decision(self):
        cur_ym = self.time.year * 100 + self.time.month
        sig_ym = 0
        for k in self._me_closes["QQQ"]:
            if k < cur_ym and k > sig_ym:
                sig_ym = k
        if sig_ym == 0:
            self.log("CAT300_WARN no completed month at decision")
            return
        info = self._step(sig_ym)
        if info is None:
            self.log(f"CAT300_WARN insufficient data for {sig_ym}")
            return
        effective = info["effective"]
        changed = self._differs(effective, self._executed)
        drift = self._max_drift(effective)
        if changed or drift > 0.10:
            self._execute(effective, "CAT300_MONTHLY")
            action = "rebalance"
        else:
            action = f"hold drift={drift:.3f}"
        if self._log_ledger:
            self.log(f"CAT300_LEDGER {self.time.date()} sig={sig_ym} "
                     f"cell={info['cell']} iwb={info['iwb']:.2f} "
                     f"sma8={info['sma8']:.2f} t5={info['t5']:.2f} "
                     f"t5ref={info['t5_ref']:.2f} qwa={info['q_wa']:.4f} "
                     f"bwa={info['b_wa']:.4f} dd={info['dd']:.3f} "
                     f"sl={info['sl_state']} "
                     f"alloc={self._alloc_str(info['regime'])} "
                     f"eff={self._alloc_str(effective)} action={action}")
        self._ledger_rows.append(info)
        self._last_action = action
        info["decision_date"] = str(self.time.date())
        info["nav"] = self.portfolio.total_portfolio_value

    # ---------------------------------------------------------- execution
    def on_order_event(self, order_event):
        status = order_event.status
        if status == OrderStatus.SUBMITTED:
            self._order_stats["submitted"] += 1
        elif status == OrderStatus.FILLED:
            self._order_stats["filled"] += 1
            t = order_event.utc_time
            self._fills.append((order_event.symbol.value,
                                t.year * 10000 + t.month * 100 + t.day,
                                int(order_event.fill_quantity)))
        elif status == OrderStatus.INVALID:
            self._order_stats["invalid"] += 1
            self.log(f"CAT300_ORDER_INVALID {order_event.symbol} "
                     f"{order_event.message}")

    def _execute(self, targets: dict, tag: str):
        # Percent-encoded targets: the list overload of set_holdings interprets
        # target quantities as percentages of total portfolio value.
        pts = [PortfolioTarget(self._securities[t].symbol, w, tag)
               for t, w in targets.items()]
        self.set_holdings(pts, True)
        self._executed = dict(targets)
        self.log(f"CAT300_ORDER {tag} {self.time.date()} {self._alloc_str(targets)}")

    # ------------------------------------------------------------ compare
    def _compare_orders(self):
        """Diff this run's filled orders against the canonical v9 baseline."""
        got, base = self._fills, BASELINE_ORDERS
        n = min(len(got), len(base))
        diffs = [(i + 1, got[i], base[i]) for i in range(n)
                 if got[i] != base[i]]
        self.log(f"CAT300_COMPARE orders={len(got)} baseline={len(base)} "
                 f"matched={n - len(diffs)} diffs={len(diffs)}")
        for idx, g, b in diffs[:5]:
            self.log(f"CAT300_COMPARE_DIFF order#{idx} got={g} baseline={b}")

    # ---------------------------------------------------------------- end
    def on_end_of_algorithm(self):
        if self._mode == "sl_tests":
            failed = [r[0] for r in self._test_rows if not r[3]]
            self.log(f"CAT300_TEST_SUMMARY total={len(self._test_rows)} "
                     f"failed={len(failed)} {' '.join(failed) if failed else 'NONE'}")
            return
        self._recon.report(self)
        eq = self.portfolio.total_portfolio_value
        if self._full:
            self.log(f"CAT300_END_STATE variant={self._variant} mode={self._mode} "
                     f"armed={self._sl_armed} deployed={self._sl_deployed} "
                     f"sl_months={self._sl_months} cb_active={self._cb_active} "
                     f"qqq_ath={self._qqq_ath:.2f} "
                     f"executed={self._alloc_str(self._executed)} eq={eq:.2f}")
            self.log("CAT300_SL_EVENTS " + "; ".join(
                f"{e['start']}..{e['end']} months={e['months']} "
                f"reason={e['reason'] or 'open'}" for e in self._sl_events))
        else:
            self.log(f"CAT300_END_STATE variant={self._variant} mode={self._mode} "
                     f"eq={eq:.2f}")
        self.log("CAT300_ORDERS submitted=%d filled=%d invalid=%d" % (
            self._order_stats["submitted"], self._order_stats["filled"],
            self._order_stats["invalid"]))
        if self._compare_with:
            self._compare_orders()
        if self.get_parameter("diag_daily", 0) == 1:
            wd = {}
            for d, _, _ in self._daily:
                k = d.weekday()
                wd[k] = wd.get(k, 0) + 1
            flat = sum(1 for i in range(1, len(self._daily))
                       if self._daily[i][1] == self._daily[i - 1][1])
            gaps = sum(1 for i in range(1, len(self._daily))
                       if (self._daily[i][0] - self._daily[i - 1][0]).days > 1)
            self.log("CAT300_DAILY_DIAG rows=%d weekday=%s flat=%d gaps=%d" % (
                len(self._daily), sorted(wd.items()), flat, gaps))

        stats = compute_stats(self._daily, self._rf_daily or None)
        if stats:
            self.log(
                "CAT300_PERF total=%.4f cagr=%.4f vol=%.4f sharpe0=%.3f "
                "sharpe_rf=%.3f sortino=%.3f calmar=%.3f maxdd_daily=%.4f "
                "maxdd_me=%.4f avg_invested=%.3f" % (
                    stats["total_return"], stats["cagr"], stats["vol"],
                    stats["sharpe0"], stats["sharpe_rf"], stats["sortino"],
                    stats["calmar"], stats["maxdd_daily"],
                    stats["maxdd_month_end"], stats["avg_invested"]))
            self.log("CAT300_PERF_ANNUAL " + "; ".join(
                "%d:%.4f" % (y, r) for y, r in sorted(stats["annual"].items())))

        # Phase 2A diagnostics (Issue A Sharpe conventions, Issue B bounds).
        # Free-plan backtests cannot write the Object Store; log a compact
        # grid instead of exporting CSVs.
        if self._exports:
            grid = sharpe_grid(self._daily, self._rf_daily or None)
            self.log("CAT300_SGRID " + " ".join(
                "%s=%s" % (k, v) for k, v in sorted(grid.items())))
            d0, v0 = self._daily[0][0], self._daily[0][1]
            dN, vN = self._daily[-1][0], self._daily[-1][1]
            self.log("CAT300_BOUNDS first=%s first_eq=%.2f last=%s "
                     "last_eq=%.2f rows=%d" % (d0, v0, dN, vN,
                                               len(self._daily)))

    def _csv_row(self, phase, info, decision_date, action, nav):
        return ",".join(str(x) for x in [
            phase, info["ym"], decision_date, info["cell"],
            "%.4f" % info["iwb"], "%.4f" % info["sma8"], "%.4f" % info["t5"],
            info["t5_obs"], "%.4f" % info["t5_ref"],
            int(info["growth_up"]), int(info["level_above"]), int(info["rising"]),
            "%.4f" % info["qqq"], "%.4f" % info["ath"], "%.4f" % info["dd"],
            "%.6f" % info["q_wa"], "%.6f" % info["b_wa"],
            info["transition"] or "", info["sl_state"], info["sl_months"],
            int(info["cb_active"]), self._alloc_str(info["regime"]),
            self._alloc_str(info["effective"]), action, nav])

    # ------------------------------------------------------------ helpers
    def _regime_allocation(self, growth_up, level_above, rising):
        return regime_allocation(growth_up, level_above, rising)

    @staticmethod
    def _time_index(df):
        idx = df.index
        if getattr(idx, "nlevels", 1) > 1:
            for i in range(idx.nlevels):
                lv = idx.get_level_values(i)
                if isinstance(lv[0], (datetime, pd.Timestamp)):
                    return pd.DatetimeIndex(lv)
            raise ValueError("history DataFrame has no datetime index level")
        return pd.DatetimeIndex(idx)

    def _fetch_me_closes(self, ticker: str, start: datetime, end: datetime) -> dict:
        bars = self.history[TradeBar](self._securities[ticker].symbol,
                                      start, end, Resolution.DAILY)
        out = {}
        for bar in bars:
            out[bar.end_time.year * 100 + bar.end_time.month] = float(bar.close)
        if not out:
            self.log(f"CAT300_WARN no pre-start history for {ticker} "
                     f"from {start:%Y-%m-%d}")
        return out

    def _last_n(self, ticker: str, ym: int, n: int) -> list:
        keys = sorted(k for k in self._me_closes[ticker] if k <= ym)
        return [self._me_closes[ticker][k] for k in keys[-n:]]

    def _t5_at(self, date) -> float:
        i = bisect_right(self._t5_dates, date)
        return self._t5_vals[i - 1] if i > 0 else None

    def _t5_at_obs(self, date):
        i = bisect_right(self._t5_dates, date)
        if i == 0:
            return None, ""
        return self._t5_vals[i - 1], str(self._t5_dates[i - 1])

    @staticmethod
    def _month_end(ym: int) -> datetime:
        y, m = divmod(ym, 100)
        if m == 12:
            return datetime(y + 1, 1, 1) - timedelta(days=1)
        return datetime(y, m + 1, 1) - timedelta(days=1)

    @staticmethod
    def _shift_ym(ym: int, k: int) -> int:
        y, m = divmod(ym, 100)
        total = y * 12 + (m - 1) + k
        y2, m2 = divmod(total, 12)
        return y2 * 100 + m2 + 1

    @staticmethod
    def _month_range(start_ym: int, end_ym: int) -> list:
        out = []
        cur = start_ym
        while cur <= end_ym:
            out.append(cur)
            cur = Catalyst300Algorithm._shift_ym(cur, 1)
        return out

    @staticmethod
    def _alloc_str(alloc: dict) -> str:
        return ",".join(f"{t}:{w:.3f}" for t, w in sorted(alloc.items())) or "none"

    @staticmethod
    def _differs(a: dict, b: dict) -> bool:
        if set(a) != set(b):
            return True
        return any(abs(a[k] - b[k]) > 1e-9 for k in a)

    def _max_drift(self, targets: dict) -> float:
        total = self.portfolio.total_portfolio_value
        if total <= 0:
            return 1.0
        worst = 0.0
        for t, w in targets.items():
            cur = self.portfolio[self._securities[t].symbol].holdings_value / total
            worst = max(worst, abs(cur - w))
        return worst
