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

__version__ = "0.2.0"

from AlgorithmImports import *
from math import isnan
from catalyst300_frozen_main import Catalyst300Algorithm
from catalyst300_live_tests import pre_boot_inject, synthetic_selftest


class Catalyst300Live(Catalyst300Algorithm):
    """Catalyst 300 live-ready algorithm: frozen decisions + live plumbing.

    Single inheritance from the frozen algorithm class: LEAN forbids a
    Python class from multiple inheritance when the chain includes a C#
    class (QCAlgorithm), so the former mixin's members live directly here
    and super() resolves to Catalyst300Algorithm.
    """

    # ------------------------------------------------------------ setup
    def initialize(self):
        # R1: ALL live-state attributes exist BEFORE super().initialize()
        # because the frozen initialize invokes _replay() mid-initialize,
        # and _replay may hard-halt on replay gaps (_live_halt sets halt
        # state) - initializing after would both crash and reset it.
        self._desired = {}
        self._submitted = []
        self._confirmed = {}
        self._live_exec_day = None
        self._live_fills = 0
        self._live_sig_processed = None  # P3 step-once marker
        self._live_pending_info = None
        self._live_boot_done = False
        self._live_paused = False
        self._live_pause_day = None
        self._live_recon_count = 0
        self._live_recon_submit = 0
        self._cb_queued = None
        self._live_bar_date = {}
        self._live_last_daily_obs = None
        self._live_replay_gaps = []
        self._live_replay_ok = True
        self._live_hard_halt_reason = ""
        self._test_injected = False
        self._live_test_task = str(self.get_parameter("live_task", ""))
        self._test_halt = str(self.get_parameter("force_halt", "")) == "1"
        self._test_open_order = \
            str(self.get_parameter("inject_open_order", "")) == "1"
        self._test_external = \
            str(self.get_parameter("inject_external", "")) == "1"
        self._test_t5_stale = \
            str(self.get_parameter("force_t5_stale", "")) == "1"
        self._test_spy = None
        super().initialize()
        if self._mode not in ("strategy", "base"):
            return
        # P4: the actual-live replay horizon anchors to the deployment
        # clock, never to the frozen research set_start_date(2023-03-06)
        # (which would leave a deployment's replay ~3 years stale).
        self._live_deploy_date = self.time.date()
        # P5: one-time observability of the data-staleness policy.
        self.log("CAT300_LIVE_STALE_POLICY bars/t5yie 7-cal-day from "
                 "sig_end AND decision date; no risk-reducing path is "
                 "suppressed for late macro data (breaker is price-based)")
        self._live_config_guard()
        if self._test_external:
            # Test-only (case 4): SPY at init, injected pre-boot.
            self._test_spy = self.add_equity("SPY", Resolution.DAILY)
        if self._test_halt:
            self._live_halt("test: forced hard halt")
        if self._live_test_task == "synth":
            synthetic_selftest(self)
            self._live_halt("test: synthetic selftest complete (no trading)")
        self.schedule.on(self.date_rules.every_day("QQQ"),
                         self.time_rules.at(9, 45), self._live_tick)
        self.log(f"CAT300_LIVE_INIT variant={self._variant} mode={self._mode} "
                 f"start={self.start_date:%Y-%m-%d} "
                 f"replay_last={self._live_replay_last()} "
                 f"sweep_gap={self._live_sweep_gap} "
                 f"live={self.live_mode} authorized={self._live_authorized}")

    def set_start_date(self, y, m, d):
        """Bootstrap switch: live_start=YYYYMMDD overrides the frozen
        2023-03-06 start for restart-case simulations (A = default)."""
        ov = str(self.get_parameter("live_start", ""))
        if ov and not self.live_mode:  # P4: never honored on real deployments
            super().set_start_date(int(ov[:4]), int(ov[4:6]), int(ov[6:8]))
            return
        super().set_start_date(y, m, d)

    # ------------------------------------------------------------ R1 safety
    def _live_config_guard(self):
        """R1 C7 fail-closed configuration guard: (a) the accepted
        investment variant is p1c - any other variant refuses to trade;
        (b) an ACTUAL live deployment (lean live mode) is blocked unless
        deploy_authorized=1 is explicitly set; historical live_start
        bootstrap simulations run in backtest mode and are unaffected;
        (c) research-only modes never reach here (see initialize)."""
        self._live_authorized = str(self.get_parameter("deploy_authorized", ""))
        if not self._live_config_ok(self._variant, self.live_mode,
                                    self._live_authorized):
            reason = (f"config guard failed variant={self._variant} "
                      f"live={self.live_mode} "
                      f"authorized={self._live_authorized!r}")
            self._live_halt(reason)

    @staticmethod
    def _live_config_ok(variant: str, live: bool, authorized: str) -> bool:
        """Pure R1 C7 rule: p1c only; live mode requires explicit
        deploy_authorized=1 (fails closed); historical simulations pass."""
        if variant != "p1c":
            return False
        if live and authorized != "1":
            return False
        return True

    def _live_halt(self, reason: str):
        """R1 C2: HARD trading halt (config guard, invalid order,
        account-safety pause). Distinct from _live_pause, which logs a
        temporary data-readiness wait. A halt requires manual review;
        no automated recovery."""
        self._live_paused = True
        self._live_hard_halt_reason = reason
        self.log(f"CAT300_LIVE_HALT {self.time.date()} {reason}")

    def _live_allow_execution(self):
        """R1 C2/C3 pure pre-submission check. Returns (ok, reason).
        Checks: hard halt; ANY unresolved open orders (foreign resting
        orders are as unexpected as foreign holdings - T4 lesson);
        holdings outside the authorized strategy universe; unintended
        shorts; unexpected negative cash. No logging, no state change."""
        if self._live_paused:
            return False, ("hard halt: " + self._live_hard_halt_reason)
        open_orders = self.transactions.get_open_orders()
        if open_orders:
            return False, f"{len(open_orders)} unresolved order(s)"
        foreign = [h.symbol.value for h in self.portfolio.get_values()
                   if h.symbol.value != "CASH"
                   and h.symbol.value not in self._TICKERS
                   and h.quantity != 0]
        if foreign:
            return False, f"unexpected external holdings {foreign}"
        shorts = [t for t in self._TICKERS
                  if self.portfolio[self._securities[t].symbol].quantity < 0]
        if shorts:
            return False, f"unexpected short holdings {shorts}"
        if self.portfolio.cash < 0:
            return False, f"unexpected negative cash {self.portfolio.cash:.2f}"
        return True, ""

    def _live_guard(self, context: str) -> bool:
        """R1 C2 common pre-submission safety gate wrapper (logs blocks)."""
        ok, reason = self._live_allow_execution()
        if not ok:
            self.log(f"CAT300_LIVE_BLOCKED {self.time.date()} "
                     f"{context} {reason}")
        return ok

    @staticmethod
    def _weight(holdings_value: float, tpv: float) -> float:
        """R1 C4 confirmed-allocation weight: market value over portfolio
        value - correct for positive, zero and negative holdings."""
        return holdings_value / tpv if tpv > 0 else 0.0

    # ------------------------------------------------------------ replay
    def _live_replay_last(self):
        # P4: live deployments derive the horizon from the deployment
        # clock; historical sims keep the start date.
        start = self._live_deploy_date if self.live_mode else self.start_date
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
                # R1 C1: a missing replay month is a material state
                # transition that must not be silently skipped.
                self._live_replay_gaps.append(ym)
                continue
            count += 1
            # R1 C1: _live_sig_done is the latest successfully processed
            # monthly signal, not an unconditionally presumed horizon.
            self._live_sig_done = ym
            self._replay_rows.append(info)
            self._cb_sweep(xle_daily, self._shift_ym(ym, 1))
        self._live_replay_ok = not self._live_replay_gaps
        # P3: replay months were stepped and concluded in-loop.
        self._live_sig_processed = self._live_sig_done

        # Restart continuity: XLE dailies between the replayed window and
        # the start date reproduce intramonth breaker trips a continuously
        # running deployment would have seen. Divergence class vs the
        # frozen backtest window is disclosed in the report.
        gap_swept = 0
        if self._live_sweep_gap:
            hz = self._live_deploy_date if self.live_mode \
                else self.start_date  # P4
            for bar in self.history[TradeBar](self._securities["XLE"].symbol,
                                              end, hz,
                                              Resolution.DAILY):
                self._cb.on_close(float(bar.close), self._regime_is_xle_full)
                gap_swept += 1
            self._cb_active = self._cb.active

        self._pending = self._live_effective_now()
        self.log(f"CAT300_LIVE_REPLAY_SUMMARY months={count} last={last} "
                 f"gaps={self._live_replay_gaps} gap_swept={gap_swept} "
                 f"deployments={len(self._sl_events)} "
                 f"qqq_ath={self._qqq_ath:.2f} armed={self._sl_armed} "
                 f"deployed={self._sl_deployed} cb_active={self._cb_active} "
                 f"regime={self._alloc_str(self._regime_alloc)} "
                 f"pending={self._alloc_str(self._pending)}")
        # R1 C1: bootstrap is unsafe while a replay month could not be
        # evaluated - historical signal inputs cannot self-resolve.
        if self._live_replay_gaps:
            self._live_halt(f"unsafe bootstrap: replay gaps "
                            f"{self._live_replay_gaps}")

    # ---------------------------------------------------------- decisions
    def _initial_decision(self):
        # Frozen engine executes the pending allocation here (16:31,
        # post-close) - past the exchange MOC cutoff, so the live path
        # defers the submission to the next 09:45 tick (fills at close).
        self.log(f"CAT300_LIVE_ENTRY_DEFER {self.time.date()} "
                 f"pending={self._alloc_str(self._pending)}")

    def _monthly_decision(self):
        # The frozen month-start schedule routes here. R1 C2: the
        # scheduled callback bypasses _live_tick, so the hard halt check
        # and the common pre-submission gate run HERE; a blocked
        # decision advances no execution marker.
        if self._live_paused:
            return
        self._refresh_confirmed()
        sig = self._live_completed_ym()
        if sig <= self._live_sig_done:
            return
        missing, no_px = self._live_data_ready(sig)
        if missing or no_px:
            self._live_pause(f"sig={sig} missing={missing} no_px={no_px}")
            return
        if not self._live_guard("monthly_decision"):
            return
        self._live_decision(sig, "CAT300_LIVE_MONTHLY")

    def on_data(self, data):
        # R1 C5: track daily-bar delivery per ticker (last bar end date)
        # so data readiness is measured on actually received bars.
        super().on_data(data)
        if self._mode not in ("strategy", "base"): return
        for t in self._TICKERS:
            sym = self._securities[t].symbol
            if data.bars.contains_key(sym):
                self._live_bar_date[t] = data.bars[sym].end_time.date()
        # P2: order-emitting test injections live in
        # catalyst300_live_tests.py (fail-closed on live deployments);
        # the production engine holds no test order path.
        if not self._test_injected and not self._live_boot_done \
                and self._live_started():
            pre_boot_inject(self)

    def _live_started(self):
        return self._live_replay_ok and self._pending is not None

    def _live_effective_now(self):
        """P1: latest effective target derived from CURRENT engine state -
        the single source of truth for the boot deployment (and reused by
        the replay finalization, so both paths share one formula)."""
        if self._mode == "base":
            effective = dict(self._regime_alloc)
        elif self._sl_deployed:
            effective = {("TQQQ" if k == "QQQ" else k): v
                         for k, v in self._regime_alloc.items()}
        else:
            effective = dict(self._regime_alloc)
        if self._cb_active and self._regime_is_xle_full:
            effective = {"CAOS": 1.0}
        return effective

    def _live_tick(self):
        """Daily 09:45 tick: bootstrap deployment, queued breaker actions,
        monthly decisions (exactly-once), and structural reconciliation.
        R1 C2: the halt state is honored here and again inside _execute
        (the common pre-submission gate)."""
        if self._live_paused:
            return
        self._refresh_confirmed()
        if self._cb_queued is not None and not self._live_boot_done:
            # P1: the early pre-boot return deadlocked the engine whenever
            # a breaker action queued before the first tick (the bootstrap
            # path below was unreachable forever). The breaker state is
            # already mirrored in _cb_active by the daily on_data path, so
            # the action's effect is incorporated by re-deriving the boot
            # target from CURRENT state - no pre-boot submission (T8's
            # hold-pre-boot intent preserved: no order before boot).
            self.log(f"CAT300_LIVE_CB_HOLD_PREBOOT {self.time.date()} "
                     f"{self._cb_queued}")
            self._cb_queued = None
        if self._cb_queued is not None:
            action = self._cb_queued
            if action == "trip":
                target = {"CAOS": 1.0}
            else:
                target = {"XLE": 1.0}
            if action == "recover" and not self._regime_is_xle_full:
                self._cb_queued = None
                return
            # C2/C3: keep queued while blocked; retried on clear.
            if not self._live_guard(f"cb_{action}"):
                return
            self._cb_queued = None
            self._execute(target, "CAT300_CB_"
                          + ("TRIP" if action == "trip" else "RECOVER"))
            return
        if not self._live_boot_done:
            # R1 C12 controlled injections (test-only, disclose in report):
            # case 2 (unresolved relevant open order at bootstrap) and
            # case 4 (unexpected external holding) are injected from
            # on_data once prices exist - a 09:45 first-tick injection
            # would be zero-price-rejected before submission (T2 first
            # attempt, superseded run 69e6eb98b54c27d166b0ca43f37cdff5)
            # and would consume the boot tick, shifting deployment.
            # R1 C1: fail-safe bootstrap - unsafe conditions block it.
            if self._live_replay_gaps:
                self._live_halt(f"unsafe bootstrap: replay gaps "
                                f"{self._live_replay_gaps}")
                return
            if not self._pending:
                self._live_pause("no replayed target at bootstrap")
                return
            # R1 C5: the bootstrap data-readiness result is NOT discarded.
            missing, no_px = self._live_data_ready(self._live_sig_done,
                                                   check_cache=False)
            if missing or no_px:
                self._live_pause(f"bootstrap inputs not ready "
                                 f"missing={missing} no_px={no_px}")
                return
            if not self._live_guard("bootstrap"):
                return
            # P1: deploy the LATEST effective target re-derived from
            # current state (a pre-boot breaker trip/recover is already
            # mirrored in _cb_active; the replay-time _pending would be
            # stale in exactly that case).
            target = self._live_effective_now()
            self._pending = dict(target)
            if not self._execute(target, "CAT300_LIVE_BOOT"):
                return
            self._live_boot_done = True
            self.log(f"CAT300_LIVE_BOOT {self.time.date()} "
                     f"pending={self._alloc_str(self._pending)} "
                     f"last_daily_obs={self._live_last_daily_obs}")
            return
        self._live_reconcile()
        self._monthly_decision()

    def _live_decision(self, sig, tag):
        # P3: step once per sig; blocked submissions retry, never re-step.
        if self._live_sig_processed != sig:
            info = self._step(sig)
            if info is None:
                self._live_pause(f"step failed sig={sig}")
                return
            self._live_sig_processed = sig
            self._live_pending_info = info
        else:
            info = self._live_pending_info
            self.log(f"CAT300_LIVE_RETRY {self.time.date()} sig={sig}")
        effective = info["effective"]
        changed = self._differs(effective, self._executed)
        drift = self._max_drift(effective)
        if changed or drift > 0.10:
            # R1 C2/C4: a blocked submission must not be recorded as a
            # successful execution - the exactly-once signal marker is
            # advanced only after a submission actually goes through.
            if not self._execute(effective, tag):
                return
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

    def _execute(self, targets: dict, tag: str) -> bool:
        """R1 C2/C4 common pre-submission gate: halt state, unresolved
        open orders (C3) and account-safety checks run before ANY
        submission from every order-producing path; a blocked submission
        is never recorded as executed and advances no marker. C6: the
        frozen native E0 research control is preserved unchanged."""
        ok, why = self._live_allow_execution()
        if not ok:
            self._live_guard(tag)
            return False
        self._desired = dict(targets)
        self._live_exec_day = self.time.date()
        self._submitted.append((self._live_exec_day, tag))
        super()._execute(targets, tag)
        open_after = len([o for o in self.transactions.get_open_orders()
                         if o.symbol.value in self._TICKERS])
        self.log(f"CAT300_LIVE_SUBMIT {self._live_exec_day} {tag} "
                 f"alloc={self._alloc_str(targets)} "
                 f"open_orders_after={open_after}")
        return True

    def on_order_event(self, order_event):
        super().on_order_event(order_event)
        if "bh" in self._mode: return  # G6-R3
        status = order_event.status
        if status == OrderStatus.INVALID:
            self._live_halt(f"invalid order {order_event.symbol} "
                            f"{order_event.message}")
        elif status == OrderStatus.FILLED:
            # C4: a fill only updates the confirmed snapshot; execution
            # markers are advanced by the submitting path alone.
            self._live_fills += 1
            self._refresh_confirmed()
            self.log(f"CAT300_LIVE_FILL {order_event.symbol.value} "
                     f"{order_event.fill_quantity}")

    # ---------------------------------------------------------- safety
    def _refresh_confirmed(self):
        """R1 C4: confirmed weights are actual holding market value over
        actual portfolio value (positive / zero / negative holdings all
        handled; dimensional q/tpv form retired). This is the
        confirmed-third of the desired / submitted / confirmed
        three-state separation."""
        tpv = self.portfolio.total_portfolio_value
        out = {}
        for t in self._TICKERS:
            sym = self._securities[t].symbol
            hv = self.portfolio[sym].holdings_value
            if hv != 0:
                out[t] = self._weight(hv, tpv)
        self._confirmed = out

    def _live_reconcile(self):
        """Structural reconciliation (bootstrap Case C): a name the book
        should hold but does not, or vice versa, means earlier orders did
        not fully land - re-derive and re-submit the deltas. Weight drift
        is NOT a trigger (the frozen 10% drift rule governs rebalancing)."""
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
        if not self._execute(self._desired, "CAT300_LIVE_RECONCILE"):
            return
        self._live_recon_submit += 1

    def _live_data_ready(self, sig, check_cache=True):
        """R1 C5 data-readiness gate. Returns (missing, no_px); a
        non-empty result blocks the decision; NO threshold silently
        changes an investment rule. STALENESS POLICY (not an investment
        rule): bars and the T5YIE observation must be within 7 calendar
        days of BOTH sig_end and the decision date. The _me_closes
        cache is keyed by bar-time month, so a sig-month entry exists
        only if an in-month bar was delivered (write provenance holds
        by construction); the 7-day decision-date freshness then
        guarantees that entry is the latest delivered bar's close.
        T5YIE publishes every business day with <=~3 business days of
        lag; 7 days covers weekends/holidays/lag; the final session
        can be up to 4 days before calendar month end, so a
        month-end-only comparison would wrongly delay weekend/holiday
        month ends (T2 finding). NO risk-reducing path is suppressed
        for late macro data: the breaker is price-based and flows
        regardless. DGS3MO is perf-only and deliberately not checked.
        At BOOTSTRAP (check_cache=False) the zero-gap replay already
        validated completed month-end closes via the frozen _step
        close-count requirement, so only bar delivery is re-checked."""
        missing = []
        required = ("IWB", "QQQ", "BIL")
        sig_end = self._month_end(sig).date()
        last_bar = self._live_bar_date.get("QQQ")
        for t in required:
            if check_cache and sig not in self._me_closes[t]:
                missing.append(t)
            else:
                bd = self._live_bar_date.get(t)
                if bd is None or (sig_end - bd).days > 7 \
                        or (self.time.date() - bd).days > 7:
                    missing.append(t + ":bars")
        if last_bar is None:
            missing.append("QQQ:bars")
        t5, obs = self._t5_at_obs(sig_end)
        if t5 is None:
            missing.append("T5YIE")
        elif obs:
            obs_date = datetime.fromisoformat(obs).date()
            if (sig_end - obs_date).days > 7:
                missing.append("T5YIE:stale")
        if self._test_t5_stale:
            missing.append("T5YIE:test_stale")
        no_px = []
        for t in self._TICKERS:
            if self._securities[t].price <= 0:
                no_px.append(t)
            elif last_bar is not None:
                bd = self._live_bar_date.get(t)
                if bd is None or bd != last_bar:
                    no_px.append(t + ":stale")
        return missing, no_px

    def _live_completed_ym(self):
        return self._shift_ym(self.time.year * 100 + self.time.month, -1)

    def _live_pause(self, msg):
        d = self.time.date()
        if self._live_pause_day != d:
            self._live_pause_day = d
            self.log(f"CAT300_LIVE_PAUSE {d} {msg}")
