"""Catalyst 300 live-ready engine (Phase 3B-2B).

Live execution path over the frozen decision logic, with NO investment-rule
change. The frozen decision path (Catalyst300Algorithm._step, the core FSMs,
the six-cell regime table, the 10% drift rule) is reused by inheritance;
this module overrides only the execution/replay plumbing:

- Dynamic replay horizon: the seed replay runs through the last month-end
  strictly before the deployment start date, so every completed monthly
  observation is processed exactly once regardless of when the algorithm
  starts. Restart safety is by deterministic re-derivation from history -
  no persisted state is required.
- Native market-on-close execution: monthly decisions stay at 09:45 ET and
  submit MarketOnClose orders (fills at that session's official close,
  matching the frozen engine's observed same-day close fills). MOC is
  submitted ~6h15m before the close, well inside the 15.5-minute
  submission buffer, on every session shape (early closes included).
- Execution safety: desired / submitted / confirmed separation. The
  confirmed state is re-derived from actual portfolio holdings on every
  fill; a redeployment between submission and fill re-derives the delta
  from actual holdings (structural reconciliation) instead of re-issuing
  the full target.
- Data-readiness gating: a monthly decision only fires when all signal
  inputs are present (IWB/QQQ/BIL month-end closes for the signal month,
  a T5YIE observation on or before the signal month-end, and a tradable
  price for every book ticker); otherwise the engine PAUSES (logs,
  retains the previous allocation, retries the next session).
- Bootstrap cases (Phase 3B-2B live-path directive):
  A = cold start at a month boundary (canonical 2023-03-06 default);
  B = mid-cycle restart (live_start mid-month; state re-derived through
      the last completed month-end; pending allocation deployed at the
      first eligible tick);
  C = in-flight restart (live_start on a submission day; reconciliation
      must land on the canonical allocation without duplicate orders).

Disclosed execution-timing deltas vs the frozen backtest (mechanism, not
rules): the entry decision runs 2023-03-06 16:31 after CAOS's first close;
a post-close MOC submission is past the exchange MOC cutoff, so the live
path defers the entry submission to the next 09:45 tick (fills at that
session's close, one close later than the frozen engine's next-open fill).
Intramonth breaker trip/recover actions detected at the daily close are
queued and submitted at the next 09:45 tick for the same reason.
"""

__version__ = "0.1.0"

from AlgorithmImports import *
from math import isnan
from catalyst300_frozen_main import Catalyst300Algorithm


class Catalyst300Live(Catalyst300Algorithm):
    """Catalyst 300 live-ready algorithm: frozen decisions + live plumbing.

    Single inheritance from the frozen algorithm class: LEAN forbids a
    Python class from multiple inheritance when the chain includes a C#
    class (QCAlgorithm), so the former mixin's members live directly here
    and super() resolves to Catalyst300Algorithm.
    """

    # ------------------------------------------------------------ setup
    def initialize(self):
        super().initialize()
        if self._mode not in ("strategy", "base"):
            return
        self._desired = {}
        self._submitted = []
        self._confirmed = {}
        self._live_exec_day = None
        self._live_fills = 0
        self._live_boot_done = False
        self._live_paused = False
        self._live_pause_day = None
        self._live_recon_count = 0
        self._cb_queued = None
        self.schedule.on(self.date_rules.every_day("QQQ"),
                         self.time_rules.at(9, 45), self._live_tick)
        self.log(f"CAT300_LIVE_INIT variant={self._variant} mode={self._mode} "
                 f"start={self.start_date:%Y-%m-%d} "
                 f"replay_last={self._live_replay_last()} "
                 f"sweep_gap={self._live_sweep_gap}")

    def set_start_date(self, y, m, d):
        """Bootstrap switch: live_start=YYYYMMDD overrides the frozen
        2023-03-06 start for restart-case simulations (A = default)."""
        ov = str(self.get_parameter("live_start", ""))
        if ov:
            super().set_start_date(int(ov[:4]), int(ov[4:6]), int(ov[6:8]))
            return
        super().set_start_date(y, m, d)

    # ------------------------------------------------------------ replay
    def _live_replay_last(self):
        start = self.start_date
        ym = self._shift_ym(start.year * 100 + start.month, -1)
        while self._month_end(ym) >= start:
            ym = self._shift_ym(ym, -1)
        return ym

    def _replay(self):
        """Dynamic-horizon copy of the frozen seed replay: identical state
        semantics (seeds, ATH init, breaker sweep, T5YIE backfill, one
        _step per month) with the end derived from the start date."""
        self._live_sweep_gap = int(self.get_parameter("live_sweep_gap", 1))
        last = self._live_replay_last()
        self._live_sig_done = last
        end = self._month_end(last) + timedelta(days=1)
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

        months = self._month_range(self._REPLAY_FIRST, last)
        count = 0
        for ym in months:
            info = self._step(ym)
            if info is None:
                continue
            count += 1
            self._replay_rows.append(info)
            self._cb_sweep(xle_daily, self._shift_ym(ym, 1))

        # Restart continuity: XLE dailies between the replayed window and the
        # start date belong to the current live month for a redeployment, so
        # intramonth breaker trips seen by a continuously running deployment
        # are reproduced. Divergence class vs the frozen backtest window: the
        # frozen engine never processes these bars (disclosed in the report).
        gap_swept = 0
        if self._live_sweep_gap:
            for bar in self.history[TradeBar](self._securities["XLE"].symbol,
                                              end, self.start_date,
                                              Resolution.DAILY):
                self._cb.on_close(float(bar.close), self._regime_is_xle_full)
                gap_swept += 1
            self._cb_active = self._cb.active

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
        self.log(f"CAT300_LIVE_REPLAY_SUMMARY months={count} last={last} "
                 f"gap_swept={gap_swept} deployments={len(self._sl_events)} "
                 f"qqq_ath={self._qqq_ath:.2f} armed={self._sl_armed} "
                 f"deployed={self._sl_deployed} cb_active={self._cb_active} "
                 f"regime={self._alloc_str(self._regime_alloc)} "
                 f"pending={self._alloc_str(effective)}")

    # ---------------------------------------------------------- decisions
    def _initial_decision(self):
        # Frozen engine executes the pending allocation here (16:31,
        # post-close). A post-close MOC submission is past the exchange MOC
        # cutoff, so the live path defers the submission to the next 09:45
        # tick (fills at that session's close).
        self.log(f"CAT300_LIVE_ENTRY_DEFER {self.time.date()} "
                 f"pending={self._alloc_str(self._pending)}")

    def _monthly_decision(self):
        # The frozen month-start schedule routes here; the exactly-once gate
        # and data-readiness gate live in the shared decision path.
        self._refresh_confirmed()
        sig = self._live_completed_ym()
        if sig <= self._live_sig_done:
            return
        missing, no_px = self._live_data_ready(sig)
        if missing or no_px:
            self._live_pause(f"sig={sig} missing={missing} no_px={no_px}")
            return
        self._live_decision(sig, "CAT300_LIVE_MONTHLY")

    def _live_tick(self):
        """Daily 09:45 tick: bootstrap deployment, queued breaker actions,
        monthly decisions (exactly-once), and structural reconciliation."""
        if self._live_paused:
            return
        self._refresh_confirmed()
        if self._cb_queued is not None:
            action, self._cb_queued = self._cb_queued, None
            if action == "trip":
                self._execute({"CAOS": 1.0}, "CAT300_CB_TRIP")
            elif action == "recover" and self._regime_is_xle_full:
                self._execute({"XLE": 1.0}, "CAT300_CB_RECOVER")
            return
        if not self._live_boot_done:
            if not self._pending:
                self._live_pause("no replayed target at bootstrap")
                return
            _, no_px = self._live_data_ready(self._live_sig_done)
            if no_px:
                self._live_pause(f"bootstrap prices not ready {no_px}")
                return
            self._execute(self._pending, "CAT300_LIVE_BOOT")
            self._live_boot_done = True
            self.log(f"CAT300_LIVE_BOOT {self.time.date()} "
                     f"pending={self._alloc_str(self._pending)}")
            return
        self._live_reconcile()
        self._monthly_decision()

    def _live_decision(self, sig, tag):
        info = self._step(sig)
        if info is None:
            self._live_pause(f"step failed sig={sig}")
            return
        effective = info["effective"]
        changed = self._differs(effective, self._executed)
        drift = self._max_drift(effective)
        if changed or drift > 0.10:
            self._execute(effective, tag)
            action = "rebalance"
        else:
            action = f"hold drift={drift:.3f}"
        self._ledger_rows.append(info)
        self._last_action = action
        info["decision_date"] = str(self.time.date())
        info["nav"] = self.portfolio.total_portfolio_value
        self._live_sig_done = sig
        self.log(f"CAT300_LIVE_DECISION {self.time.date()} sig={sig} "
                 f"cell={info['cell']} sl={info['sl_state']} "
                 f"eff={self._alloc_str(effective)} action={action}")

    # ---------------------------------------------------------- execution
    def _cb_act(self, action: str):
        # Intramonth breaker actions are detected at the daily close; MOC is
        # already past cutoff at that time, so queue to the next tick.
        if action in ("trip", "recover"):
            self._cb_queued = action
            self.log(f"CAT300_LIVE_CB_QUEUE {action} {self.time.date()}")

    def _execute(self, targets: dict, tag: str):
        """Live execution delegates to the frozen set_holdings path: the
        canonical engine's sizing (5% free-portfolio-value buffer, delta
        sizing with simultaneous liquidation) and its observed
        market-on-close order type are preserved exactly. The live-only
        additions are the desired-state snapshot and the same-day
        reconcile suppression (MOC fills land at the close; a same-tick
        reconcile would read a stale book and re-issue the deltas)."""
        self._desired = dict(targets)
        self._live_exec_day = self.time.date()
        super()._execute(targets, tag)

    def on_order_event(self, order_event):
        super().on_order_event(order_event)
        status = order_event.status
        if status == OrderStatus.INVALID:
            self._live_paused = True
            self.log(f"CAT300_LIVE_HALT invalid order {order_event.symbol} "
                     f"{order_event.message}")
        elif status == OrderStatus.FILLED:
            self._live_fills += 1
            self._refresh_confirmed()
            self.log(f"CAT300_LIVE_FILL {order_event.symbol.value} "
                     f"{order_event.fill_quantity}")

    # ---------------------------------------------------------- safety
    def _refresh_confirmed(self):
        tpv = self.portfolio.total_portfolio_value
        out = {}
        if tpv > 0:
            for t in self._TICKERS:
                q = self.portfolio[self._securities[t].symbol].quantity
                if q != 0:
                    out[t] = q / tpv
        self._confirmed = out

    def _live_reconcile(self):
        """Structural reconciliation (bootstrap Case C): a name the book
        should hold but does not, or a name still held that the book should
        not, means earlier orders did not fully land - re-derive and
        re-submit the deltas. Weight drift within the target book is NOT a
        reconcile trigger (the frozen 10% drift rule governs rebalancing)."""
        if not self._desired:
            return
        if self._live_exec_day == self.time.date():
            # Orders submitted today are MOC and fill at today's close;
            # until then the book is stale by construction.
            return
        want = set(self._desired)
        have = set(self._confirmed)
        if want == have and all(abs(w) > 0.0 for w in self._confirmed.values()):
            return
        self._live_recon_count += 1
        self.log(f"CAT300_LIVE_RECONCILE {self.time.date()} "
                 f"want={self._alloc_str(self._desired)} "
                 f"have={self._alloc_str(self._confirmed)} "
                 f"count={self._live_recon_count}")
        self._execute(self._desired, "CAT300_LIVE_RECONCILE")

    def _live_data_ready(self, sig):
        missing = [t for t in ("IWB", "QQQ", "BIL")
                   if sig not in self._me_closes[t]]
        sig_end = self._month_end(sig).date()
        t5, _ = self._t5_at_obs(sig_end)
        if t5 is None:
            missing.append("T5YIE")
        no_px = [t for t in self._TICKERS if self._securities[t].price <= 0]
        return missing, no_px

    def _live_completed_ym(self):
        return self._shift_ym(self.time.year * 100 + self.time.month, -1)

    def _live_pause(self, msg):
        d = self.time.date()
        if self._live_pause_day != d:
            self._live_pause_day = d
            self.log(f"CAT300_LIVE_PAUSE {d} {msg}")
