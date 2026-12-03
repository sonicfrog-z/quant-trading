"""Catalyst 300 investment-signal engine - Phase 3D-3A-2A production module.

Extraction of the frozen investment logic from
catalyst300_frozen_main.py and catalyst300_live.py into an independent
module composed with the algorithm instance (composition, NOT
inheritance from any historical Algorithm/Controller class). The engine
produces valid desired allocations and NEVER submits orders, manages
execution recovery, or depends on E1/E2/D3/D4 controller classes,
historical fault-injection scenarios, historical test dispatch or
custom order/fill accounting.

Function-level source mapping (destination <- source):
  __init__ state            <- frozen_main.initialize (strategy branch):
      variant FSM selection (p1c SmartLeverageFSM(persist=True) vs p1b
      corrected vs legacy replica), EnergyBreakerFSM, replay horizon
      constants 200711..202302, empty allocation state
  step                      <- frozen_main._step (verbatim): IWB 8 /
      QQQ 7 / BIL 7 last month-end ADJUSTED closes, T5YIE observation at
      the sig month end via bisect (inclusive on-or-before), T5 reference
      3 months earlier, strict > 2.0 level test, weighted momentum on
      QQQ/BIL, core FSM month-end advance, regime cell, effective target
      (TQQQ substitution when deployed; CAOS override when the breaker
      is active and the regime is XLE-full)
  mirror_sl                 <- frozen_main._mirror_sl (verbatim)
  cb_sweep / breaker feed   <- frozen_main._cb_sweep/_cb_act state
      semantics: the engine queues trip/recover events; it does not
      execute - the (future) controller drains the queue and submits
  effective_now             <- live._live_effective_now (verbatim)
  replay                    <- live._replay (dynamic horizon, verbatim
      structure): seeds, pre-replay ATH init (_fix_ath), XLE daily
      history, T5YIE backfill, one step per month with gap recording
      (R1 C1 fail-closed), sig_done advanced per evaluated month,
      restart-continuity XLE gap sweep, pending = effective_now
  latest_signal_ym          <- frozen_main._monthly_decision sig
      selection (latest month with QQQ closes strictly before now)
  resolve_decision/confirm/mark_executed
      <- live._live_decision (verbatim semantics): step-once per sig
      (P3) with blocked-submission retry from the pending info, drift
      band 0.10 with _differs tolerance 1e-9, the exactly-once marker
      (_sig_done) advances ONLY on confirmed execution
  month helpers             <- delegated to catalyst300_data.DataLayer

Validated conventions preserved unchanged: strict 2.0 boundary, 3-month
T5 reference, 10% drift band, 1e-9 allocation-difference tolerance,
weighted momentum windows, FSM arm/deploy month-end cadence.

Phase 3D-3A-2B-R corrections: step() restores the frozen
regime == {"XLE": 1.0} equality and the frozen on_regime_left_xle_full()
reset (fired on EVERY step whose regime is not XLE-full, with the
_cb_active refresh) and the base-mode effective branch; replay()
clears _cb_queued so no stale replay event survives bootstrap; new
evaluate_action(effective) is the integration call point producing
(changed, drift, action) for the controller; data-layer dict seeding
fixed in the self-test (KeyError IWB); breaker-regime-exit reset
covered by the self-test.
"""

from AlgorithmImports import *
from datetime import date
from catalyst300_core import (SmartLeverageFSM, SmartLeverageLegacyFSM,
                              EnergyBreakerFSM, weighted_momentum,
                              regime_allocation, ARMED, DEPLOYED)
from catalyst300_data import DataLayer


class SignalEngine:
    REPLAY_FIRST = 200711
    REPLAY_LAST = 202302
    REPLAY_SEEDS = {"IWB": (2006, 6, 1), "QQQ": (1999, 1, 1),
                    "BIL": (2007, 1, 1), "XLE": (2006, 6, 1)}

    def __init__(self, algo, data, variant="p1c", mode="strategy"):
        self._a = algo
        self._data = data
        self._variant = variant
        self._mode = mode
        self._fix_sl = self._fix_ath = self._fix_cb = variant in ("p1b", "p1c")
        # Smart Leverage (corrected or legacy replica per variant)
        self._sl_fsm = (SmartLeverageFSM(persist=(variant == "p1c"))
                        if self._fix_sl else SmartLeverageLegacyFSM())
        self._sl_armed = False
        self._sl_armed_ym = 0
        self._sl_deployed = False
        self._sl_months = 0
        self._sl_events = []
        self._qqq_ath = 0.0
        # Circuit breaker
        self._cb = EnergyBreakerFSM()
        self._cb_active = False
        self._cb_queued = None
        # S7/S6 provenance: last breaker event observed (source, action)
        # and the last event actually drained by the controller
        self._cb_event = None
        self._cb_last_event = None
        # Allocation state
        self._regime_alloc = {}
        self._regime_is_xle_full = False
        self._executed = {}
        # Exactly-once signal processing
        self._sig_done = 0
        self._sig_processed = 0
        self._pending_info = None
        self._pending = None
        self._replay_gaps = []
        self._replay_ok = False
        self._replay_rows = []
        self._ledger_rows = []

    def _log(self, msg):
        if self._a is not None:
            self._a.log(msg)

    # ------------------------------------------------------------ state
    def mirror_sl(self):
        self._sl_armed = self._sl_fsm.state == ARMED
        self._sl_deployed = self._sl_fsm.state == DEPLOYED
        self._sl_armed_ym = self._sl_fsm.armed_ym
        self._sl_months = self._sl_fsm.months
        self._sl_events = [dict(e) for e in self._sl_fsm.events]
        self._qqq_ath = self._sl_fsm.ath

    @staticmethod
    def substitute_tqqq(regime):
        return {("TQQQ" if k == "QQQ" else k): v
                for k, v in regime.items()}

    @staticmethod
    def _is_xle_full(regime):
        # frozen: strict dict equality
        return regime == {"XLE": 1.0}

    def _apply_exit_reset(self, regime):
        """Frozen regime application: set the allocation state, then
        fire on_regime_left_xle_full() on EVERY step whose regime is
        not XLE-full (with the _cb_active refresh)."""
        self._regime_alloc = regime
        self._regime_is_xle_full = SignalEngine._is_xle_full(regime)
        if self._fix_cb and not self._regime_is_xle_full:
            self._cb.on_regime_left_xle_full()
            self._cb_active = self._cb.active
            # the FSM state is cleared: a queued breaker event is stale
            self._cb_queued = None

    def effective_now(self):
        """P1: latest effective target from CURRENT engine state."""
        if self._mode == "base":
            effective = dict(self._regime_alloc)
        elif self._sl_deployed:
            effective = self.substitute_tqqq(self._regime_alloc)
        else:
            effective = dict(self._regime_alloc)
        if self._fix_cb and self._cb_active and self._regime_is_xle_full:
            effective = {"CAOS": 1.0}
        return effective

    # ----------------------------------------------------- monthly step
    def step(self, sig_ym: int):
        """Advance all monthly state to the signal month-end sig_ym."""
        d = self._data
        # S7: EVERY lookback month needs genuine final-session
        # provenance (normal decisions AND replay steps share this
        # gate); window lengths from the data layer's frozen constants
        for t in ("IWB", "QQQ", "BIL"):
            n = d.REQUIRED_LOOKBACK[t]
            if not d.me_lookback_ok(t, sig_ym, n):
                return None
        iwb = d.last_n("IWB", sig_ym, d.REQUIRED_LOOKBACK["IWB"])
        qqq7 = d.last_n("QQQ", sig_ym, d.REQUIRED_LOOKBACK["QQQ"])
        bil7 = d.last_n("BIL", sig_ym, d.REQUIRED_LOOKBACK["BIL"])
        if not (len(iwb) == d.REQUIRED_LOOKBACK["IWB"]
                and len(qqq7) == d.REQUIRED_LOOKBACK["QQQ"]
                and len(bil7) == d.REQUIRED_LOOKBACK["BIL"]):
            return None
        sig_end = DataLayer.month_end(sig_ym).date()
        t5_now, t5_obs = d.t5_at_obs(sig_end)
        t5_ref = d.t5_at(DataLayer.month_end(
            DataLayer.shift_ym(sig_ym, -3)).date())
        if t5_now is None or t5_ref is None:
            self._log(f"CAT300_WARN missing T5YIE at {sig_end}")
            return None

        sma8 = sum(iwb) / 8.0
        growth_up = iwb[-1] > sma8
        level_above = t5_now > 2.0
        rising = t5_now > t5_ref
        cell = (f"{'up' if growth_up else 'down'}-"
                f"{'above' if level_above else 'below'}-"
                f"{'rising' if rising else 'falling'}")
        regime = regime_allocation(growth_up, level_above, rising)
        has_qqq = "QQQ" in regime

        qqq_close = d.me_close("QQQ", sig_ym)
        q_wa = weighted_momentum(qqq7)
        b_wa = weighted_momentum(bil7)
        res = self._sl_fsm.on_month_end(sig_ym, qqq_close, q_wa, b_wa,
                                        has_qqq)
        self.mirror_sl()
        deployed, dd = res["deployed"], res["dd"]

        # frozen semantics via the shared helpers (strict equality +
        # regime-exit reset on every non-XLE-full step)
        self._apply_exit_reset(regime)
        if self._mode == "base":
            effective = dict(regime)
        elif self._sl_deployed:
            effective = self.substitute_tqqq(regime)
        else:
            effective = dict(regime)
        if self._fix_cb and self._cb_active and self._regime_is_xle_full:
            effective = {"CAOS": 1.0}
        return {"cell": cell, "growth_up": growth_up,
                "level_above": level_above, "rising": rising,
                "qqq": qqq_close, "ath": self._qqq_ath, "dd": dd,
                "q_wa": q_wa, "b_wa": b_wa,
                "transition": res["transition"],
                "sl_state": ("deployed" if self._sl_deployed
                             else "armed" if self._sl_armed else "idle"),
                "sl_months": self._sl_months,
                "cb_active": self._cb_active,
                "regime": regime, "effective": effective,
                "deployed": deployed}

    # ------------------------------------------------------------ breaker
    def cb_sweep(self, xle_daily: list, ym: int):
        """State-only replay of the breaker over one month's daily
        closes; trip/recover EVENTS are queued, never executed."""
        for b_ym, close in xle_daily:
            if b_ym == ym:
                action = self._cb.on_close(close,
                                           self._regime_is_xle_full)
                if action:
                    # S7: event provenance (replayed month, action)
                    self._cb_event = (b_ym, action)
                    self._cb_queued = action
        self._cb_active = self._cb.active

    def feed_breaker(self, close, xle_full):
        """Live daily-close breaker feed (frozen on_data path)."""
        action = self._cb.on_close(close, xle_full)
        self._cb_active = self._cb.active
        if action:
            # S7: event provenance (live observation date, action);
            # headless engines (self-tests, research) carry no algo.
            src = self._a.time.date() if self._a is not None else None
            self._cb_event = (src, action)
            self._cb_queued = action
        return action

    def drain_breaker_queue(self):
        """Returns (target_dict | None). Trip -> CAOS; recover -> XLE
        only when the current regime is XLE-full, else the event is
        dropped (live._live_tick semantics). The controller submits."""
        action = self._cb_queued
        if action is None:
            return None
        self._cb_last_event = action
        if action == "trip":
            target = {"CAOS": 1.0}
        else:
            if not self._regime_is_xle_full:
                self._cb_queued = None
                return None
            target = {"XLE": 1.0}
        self._cb_queued = None
        return target, action

    # ------------------------------------------------------------- replay
    def replay(self, last_ym, live_mode=False, hz=None,
               sweep_gap=True, log_summary=True):
        """Dynamic-horizon seed replay (live._replay structure, verbatim
        state semantics). Data access is delegated to the DataLayer
        (explicit ADJUSTED history - R13)."""
        d = self._data
        self._sig_done = last_ym
        end = DataLayer.month_end(last_ym) + timedelta(days=1)
        for t, (y, m, dd_) in self.REPLAY_SEEDS.items():
            d.fetch_me_closes(t, datetime(y, m, dd_), end)
        if self._fix_ath:
            prior = [v for k, v in d._me_closes["QQQ"].items()
                     if k < self.REPLAY_FIRST]
            if prior:
                self._sl_fsm.ath = max(prior)
                self._log(f"CAT300_ATH_INIT "
                          f"pre_replay_peak={self._sl_fsm.ath:.2f} "
                          f"months={len(prior)}")
        xle_daily = d.fetch_xle_daily(datetime(2007, 11, 1), end)
        d.fetch_t5yie_history(datetime(2006, 6, 1), end)

        months = DataLayer.month_range(self.REPLAY_FIRST, last_ym)
        count = 0
        for ym in months:
            info = self.step(ym)
            if info is None:
                # R1 C1: a missing replay month is a material state
                # transition that must not be silently skipped.
                self._replay_gaps.append(ym)
                continue
            count += 1
            self._sig_done = ym
            self._replay_rows.append(info)
            self.cb_sweep(xle_daily, DataLayer.shift_ym(ym, 1))
        self._replay_ok = not self._replay_gaps
        # P3: replay months were stepped and concluded in-loop.
        self._sig_processed = self._sig_done
        # 2B-R: no stale replay breaker event survives bootstrap.
        self._cb_queued = None

        gap_swept = 0
        if sweep_gap:
            # Restart continuity: XLE dailies between the replayed
            # window and the deployment date reproduce intramonth
            # breaker trips a continuously running deployment would
            # have seen. Divergence class vs a frozen backtest window
            # is disclosed.
            for bar_close in d.fetch_xle_daily(
                    end, hz) if hz is not None else []:
                self.feed_breaker(bar_close[1], self._regime_is_xle_full)
                gap_swept += 1
        self._pending = self.effective_now()
        summary = {"months": count, "last": last_ym,
                   "gaps": list(self._replay_gaps), "gap_swept": gap_swept,
                   "deployments": len(self._sl_events),
                   "qqq_ath": self._qqq_ath,
                   "armed": self._sl_armed,
                   "deployed": self._sl_deployed,
                   "cb_active": self._cb_active,
                   "regime": dict(self._regime_alloc),
                   "pending": self._pending}
        if log_summary:
            self._log(f"CAT300_SIGNAL_REPLAY_SUMMARY months={count} "
                      f"last={last_ym} gaps={self._replay_gaps} "
                      f"gap_swept={gap_swept} "
                      f"deployments={len(self._sl_events)} "
                      f"qqq_ath={self._qqq_ath:.2f} "
                      f"armed={self._sl_armed} "
                      f"deployed={self._sl_deployed} "
                      f"cb_active={self._cb_active}")
        # R1 C1: bootstrap is unsafe while a replay month could not be
        # evaluated - historical signal inputs cannot self-resolve.
        return summary

    # ---------------------------------------------------------- decisions
    def latest_signal_ym(self, cur_ym):
        """Latest month with a QQQ close strictly before cur_ym
        (frozen _monthly_decision sig selection)."""
        keys = [k for k in self._data._me_closes.get("QQQ", {})
                if k < cur_ym]
        return max(keys) if keys else None

    def needs_processing(self, sig):
        return sig > self._sig_done

    def resolve_decision(self, sig):
        """P3 step-once: the sig is stepped exactly once; blocked
        submissions retry from the pending info without re-stepping.
        Returns (info | None, is_retry). No order is ever submitted
        here and no marker is advanced."""
        if self._sig_processed != sig:
            info = self.step(sig)
            if info is None:
                return None, False
            self._sig_processed = sig
            self._pending_info = info
            return info, False
        self._log(f"CAT300_SIGNAL_RETRY sig={sig}")
        return self._pending_info, True

    @staticmethod
    def classify_action(changed, drift):
        """10% drift band (frozen/live): rebalance when the effective
        target differs from the executed book or drift exceeds 10%."""
        if changed or drift > 0.10:
            return "rebalance"
        return f"hold drift={drift:.3f}"

    def evaluate_action(self, effective):
        """Integration call point (2B-R): compare an authorized
        effective target against the confirmed executed book and the
        live drift; returns (changed, drift, action_str). No order is
        submitted and no marker advances."""
        changed = SignalEngine.differs(effective, self._executed)
        drift = self.max_drift(effective)
        return changed, drift, SignalEngine.classify_action(changed, drift)

    def mark_executed(self, targets, actual=None):
        """2C-0: store the THEORETICAL confirmed targets in _executed;
        the ACTUAL book is kept as SEPARATE monitoring state
        (_actual_book), never merged into the theoretical marker."""
        self._executed = dict(targets)
        self._actual_book = dict(actual) if actual is not None else None

    def actual_book(self):
        """Monitoring state: last actual book recorded at execution."""
        return dict(self._actual_book) if self._actual_book else {}

    def confirm(self, sig, info):
        """Exactly-once: the signal marker advances ONLY on confirmed
        execution (live._live_decision R1 C2/C4)."""
        self._ledger_rows.append(info)
        self._sig_done = sig

    def replay_ok(self):
        """Directive section 5: bootstrap and investment decisions are
        blocked while the historical replay has unresolved gaps."""
        return bool(self._replay_ok)

    # ------------------------------------------------------------- helpers
    @staticmethod
    def differs(a: dict, b: dict) -> bool:
        if set(a) != set(b):
            return True
        return any(abs(a[k] - b[k]) > 1e-9 for k in a)

    def max_drift(self, targets: dict) -> float:
        # 2C-0: loud failure - a NoneType algorithm is a wiring bug,
        # never a silent 0/None drift
        if self._a is None:
            raise ValueError(
                "max_drift: SignalEngine algorithm is None - "
                "wiring bug, not a data condition")
        total = self._a.portfolio.total_portfolio_value
        if total <= 0:
            return 1.0
        worst = 0.0
        for t, w in targets.items():
            cur = (self._a.portfolio[self._data._symbols[t]]
                   .holdings_value / total)
            worst = max(worst, abs(cur - w))
        return worst

    @staticmethod
    def alloc_str(alloc: dict) -> str:
        return ",".join(f"{t}:{w:.3f}" for t, w in sorted(alloc.items())) \
            or "none"


def signals_self_test():
    """Deterministic focused tests (pure, no algorithm instance).
    Returns rows (name, ok, detail)."""
    rows = []
    def check(name, cond, detail=""):
        rows.append((name, bool(cond), detail))
    dl = DataLayer(None)
    # synthetic macro series: T5YIE above 2.0 and rising across the window
    t5_dates = [date(2022, m, 28) for m in range(4, 13)]
    for i, dd_ in enumerate(t5_dates):
        dl._t5_dates.append(dd_)
        dl._t5_vals.append(2.40 + 0.01 * i)
    # nine month-end closes 202204..202212: IWB rising (growth up)
    for t in ("IWB", "QQQ", "BIL"):
        dl._me_closes[t] = {}
    for i in range(9):
        ym = 202200 + 4 + i
        dl._me_closes["IWB"][ym] = 300.0 + 2.0 * i
        dl._me_closes["QQQ"][ym] = 300.0 + 0.5 * i
        dl._me_closes["BIL"][ym] = 10.0 + 0.01 * i
    sig = 202212
    # S7: provenance seeds for EVERY lookback month (IWB 8 / QQQ 7 /
    # BIL 7), not only the signal month; synthetic final-session dates
    for m in range(202205, 202213):
        me_d = date(2022, m - 202200, 30)
        for t in ("IWB", "QQQ", "BIL"):
            dl._me_obs[(t, m)] = me_d
            dl._me_sess[(t, m)] = me_d
    eng = SignalEngine(None, dl, variant="p1c", mode="strategy")
    info = eng.step(sig)
    check("step_produces_info", info is not None)
    if info is not None:
        check("cell_up_above_rising", info["cell"] == "up-above-rising",
              info["cell"])
        check("regime_is_core_table",
              info["regime"] == regime_allocation(True, True, True),
              str(info["regime"]))
        check("effective_equals_regime_idle",
              SignalEngine.differs(info["effective"], info["regime"])
              is False)
        check("sl_state_idle", info["sl_state"] == "idle", info["sl_state"])
    # strict 2.0 boundary: T5 exactly 2.0 -> level_above False
    dl2 = DataLayer(None)
    dl2._t5_dates = [date(2022, 9, 28), date(2022, 12, 28)]
    dl2._t5_vals = [1.9, 2.0]
    for t in ("IWB", "QQQ", "BIL"):
        dl2._me_closes[t] = {}
    for i in range(9):
        ym = 202200 + 4 + i
        for t, base in (("IWB", 300.0), ("QQQ", 300.0), ("BIL", 10.0)):
            dl2._me_closes[t][ym] = base + 2.0 * i
    for m in range(202205, 202213):
        me_d = date(2022, m - 202200, 30)
        for t in ("IWB", "QQQ", "BIL"):
            dl2._me_obs[(t, m)] = me_d
            dl2._me_sess[(t, m)] = me_d
    eng2 = SignalEngine(None, dl2, variant="p1c")
    info2 = eng2.step(202212)
    check("strict_2_boundary_below", info2 is not None
          and info2["cell"] == "up-below-rising",
          info2["cell"] if info2 else "none")
    # drift-band classification
    check("classify_rebalance_on_change",
          SignalEngine.classify_action(True, 0.0) == "rebalance")
    check("classify_rebalance_over_band",
          SignalEngine.classify_action(False, 0.101) == "rebalance")
    check("classify_hold_in_band",
          SignalEngine.classify_action(False, 0.10) == "hold drift=0.100")
    check("differs_tolerance",
          SignalEngine.differs({"A": 1.0}, {"A": 1.0 + 1e-10}) is False)
    check("differs_keys", SignalEngine.differs({"A": 1.0}, {"B": 1.0}))
    # exactly-once marker protocol (counting stub subclass)
    calls = {"n": 0}
    class _CountingEngine(SignalEngine):
        def step(self, sig_ym):
            calls["n"] += 1
            return {"cell": "x"}
    eng3 = _CountingEngine(None, dl, variant="p1c")
    eng3._sig_done = 202211
    eng3._sig_processed = 202211
    info3, retry3 = eng3.resolve_decision(202212)
    check("first_step_once", calls["n"] == 1 and not retry3)
    info3b, retry3b = eng3.resolve_decision(202212)
    check("blocked_retry_no_restep", calls["n"] == 1 and retry3b)
    eng3.confirm(202212, info3b)
    check("confirm_advances_marker", eng3._sig_done == 202212
          and not eng3.needs_processing(202212))
    check("stale_sig_ignored", not eng3.needs_processing(202211))
    # breaker queue semantics (core FSM: first close seeds stretch high)
    eng4 = SignalEngine(None, dl, variant="p1c")
    eng4._regime_alloc = {"XLE": 1.0}
    eng4._regime_is_xle_full = True
    check("cb_first_close_no_trip", eng4.feed_breaker(100.0, True) == ""
          and not eng4._cb_active)
    check("cb_trip_queued", eng4.feed_breaker(80.0, True) == "trip"
          and eng4._cb_active)
    got = eng4.drain_breaker_queue()
    check("cb_drain_trip_caos", got[1] == "trip" and got[0] == {"CAOS": 1.0})
    check("cb_recover_recovers", eng4.feed_breaker(95.0, True) == "recover")
    eng4._regime_is_xle_full = False
    got2 = eng4.drain_breaker_queue()
    check("cb_recover_dropped_not_xle_full", got2 is None)
    # TQQQ substitution + CAOS override precedence
    eng5 = SignalEngine(None, dl, variant="p1c")
    eng5._regime_alloc = {"QQQ": 0.5, "XLE": 0.5}
    eng5._sl_deployed = True
    check("tqqq_substitution",
          eng5.effective_now() == {"TQQQ": 0.5, "XLE": 0.5})
    eng5._cb_active = True
    eng5._regime_is_xle_full = True
    check("caos_override_precedence", eng5.effective_now() == {"CAOS": 1.0})
    # FSM mirror integrity
    eng6 = SignalEngine(None, dl, variant="p1c")
    eng6._sl_fsm.state = DEPLOYED
    eng6._sl_fsm.months = 3
    eng6._sl_fsm.ath = 123.45
    eng6.mirror_sl()
    check("mirror_deployed", eng6._sl_deployed and eng6._sl_months == 3
          and abs(eng6._qqq_ath - 123.45) < 1e-9)
    # month helpers (delegation to the data layer)
    check("latest_signal_ym", eng.latest_signal_ym(202301) == 202212)
    # 2B-R: frozen regime equality + breaker regime-exit reset
    eng7 = SignalEngine(None, dl, variant="p1c")
    eng7._regime_alloc = {"XLE": 1.0}
    eng7._regime_is_xle_full = True
    eng7.feed_breaker(100.0, True)
    eng7.feed_breaker(80.0, True)
    check("cbx_tripped", eng7._cb_active)
    eng7._apply_exit_reset({"QQQ": 0.5, "XLE": 0.5})
    check("cbx_exit_resets", not eng7._cb_active
          and eng7._cb_queued is None)
    check("cbx_equality_strict",
          SignalEngine._is_xle_full({"XLE": 1.0})
          and not SignalEngine._is_xle_full({"XLE": 1.0, "QQQ": 0.0})
          and not SignalEngine._is_xle_full({}))
    # evaluate_action integration call point (2C-0: fake-portfolio algo -
    # max_drift now raises on a NoneType algorithm, so eng8 needs a book)
    class _FakeHold:
        def __init__(self, hv):
            self.holdings_value = hv

    class _FakeAlgo:
        class _Port:
            def __init__(self, total, h):
                self.total_portfolio_value = total
                self._h = h
            def __getitem__(self, sym):
                return _FakeHold(self._h.get(str(sym), 0.0))
        def __init__(self, total=100000.0, h=None):
            self.portfolio = _FakeAlgo._Port(total, h or {})

    fa8 = _FakeAlgo(100000.0, {"QQQ": 50000.0, "XLE": 50000.0})
    dl._symbols = {"QQQ": "QQQ", "XLE": "XLE", "CAOS": "CAOS"}
    eng8 = SignalEngine(fa8, dl, variant="p1c")
    eng8._executed = {"QQQ": 0.5, "XLE": 0.5}
    ch, dr, act = eng8.evaluate_action({"QQQ": 0.5, "XLE": 0.5})
    check("evaluate_hold", not ch and act.startswith("hold")
          and dr < 1e-9)
    ch2, dr2, act2 = eng8.evaluate_action({"CAOS": 1.0})
    check("evaluate_rebalance", ch2 and act2 == "rebalance" and dr2 >= 0.10)
    # 2C-0: NoneType algorithm must raise loudly, never a silent drift
    eng9 = SignalEngine(None, dl, variant="p1c")
    raised = False
    try:
        eng9.max_drift({"QQQ": 1.0})
    except ValueError:
        raised = True
    check("maxdrift_none_raises", raised)
    # 2C-0: mark_executed keeps theoretical targets and the actual book
    # as SEPARATE monitoring state
    eng8.mark_executed({"QQQ": 0.5, "XLE": 0.5},
                       actual={"QQQ": 0.49, "XLE": 0.51})
    check("mark_executed_theoretical",
          eng8._executed == {"QQQ": 0.5, "XLE": 0.5})
    check("mark_executed_actual_separate",
          eng8.actual_book() == {"QQQ": 0.49, "XLE": 0.51})
    eng8.mark_executed({"CAOS": 1.0})
    check("mark_executed_actual_absent",
          eng8._executed == {"CAOS": 1.0} and eng8.actual_book() == {})
    return rows
