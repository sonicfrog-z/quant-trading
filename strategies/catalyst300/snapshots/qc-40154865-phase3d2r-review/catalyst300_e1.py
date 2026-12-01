"""Phase 3C E1: minute-R execution probe (reviewer-approved design).

Replaces the frozen EXECUTION DATA LAYER only. Investment rules,
decisions, state machines and the replay bootstrap stay byte-frozen
(Catalyst300Live / catalyst300_frozen_main untouched).

Architecture (probe-proven by MINPROBE-2/3; evidence banked at
catalyst300_dev/phase3c_minprobe_results.txt):

- Minute-only RAW subscriptions for the 9 tickers. A same-symbol
  daily+minute dual subscription collapses to one transport stream and
  Security.Price mixes bases (XLE 91.50 RAW @1m vs 42.71 ADJUSTED
  @160m) - unusable for execution pricing.
- Daily ADJUSTED signal closes are fed from history at 09:35 ET (the
  engine-native mechanism the replay already uses via
  _fetch_me_closes): the last completed DAILY session per ticker is
  written to _me_closes, _me_obs (only when the bar date is that
  month's final tradeable session) and _live_bar_date, and the XLE
  close feeds the breaker exactly as the frozen daily on_data did.
  Minute bars are NEVER processed into the signal (RAW minute closes
  must not touch _me_closes).
- Decisions run at the frozen 09:45 tick. _execute becomes a deferral
  choke point: submissions are queued and executed at
  before_market_close("QQQ", delay) - e1a = 5 min, e1b = 2 min - so
  market orders fill at RAW minute prices instead of the daily-sub
  converted MOC close. Failed submissions stay queued for the next
  session and roll back the monthly sig marker so the decision retries
  (retry-not-lose preserved).
- Timestamps per submission (CAT300_E1_DEC / CAT300_E1_SUB /
  CAT300_E1_FILLS, all quiet-safe tags). _daily rows are captured at
  the 09:35 feed (NAV = previous session's close mark; a one-day date
  shift vs the frozen 16:00 capture - disclosed).
"""
from AlgorithmImports import *
from math import isnan
from QuantConnect.Data.Market import TradeBar

from catalyst300_live import Catalyst300Live
from catalyst300_live_tests import pre_boot_inject
from catalyst300_frozen_main import BpsFeeModel, BpsSlippageModel


def e1_subscribe(algo, ticker: str):
    """Minute-RAW twin of the frozen _subscribe (same fee/slippage)."""
    sec = algo.add_equity(ticker, Resolution.MINUTE)
    sec.set_data_normalization_mode(DataNormalizationMode.RAW)
    sec.set_fee_model(BpsFeeModel(algo._fee_bps))
    sec.set_slippage_model(BpsSlippageModel(algo._slip_bps))
    algo._securities[ticker] = sec


class E1Controller:

    def __init__(self, a):
        self._a = a
        d = 5 if a._mode == "e1a" else 2
        ov = str(a.get_parameter("e1_delay", ""))
        if ov.isdigit() and int(ov) > 0:
            d = int(ov)
        self._delay = d
        self._queue = []    # [(targets, tag, sig_done_snapshot)]
        self._dec = []      # (datetime, tag)
        self._sub = []      # (datetime, tag, ok)
        self._fills = []    # (datetime, symbol, qty, price)
        self._cash_min = float("inf")
        self._cap_date = None
        self._fedd = {}     # ticker -> last breaker-fed session date
        self._feed_n = 0
        self._feed_empty = 0
        # e1_quiet=1 drops per-event DEC/SUB/FILLS logs (evidence
        # already banked) so the on-end reports survive the log cap.
        self._quiet = str(a.get_parameter("e1_quiet", "")) == "1"
        q = a._securities["QQQ"].symbol
        a.schedule.on(a.date_rules.every_day(q),
                      a.time_rules.at(9, 35), self._feed)
        a.schedule.on(a.date_rules.every_day(q),
                      a.time_rules.before_market_close(q, d),
                      self._submit_due)
        a.log(f"CAT300_E1_INIT mode={a._mode} delay={d} "
              f"subs=minute_raw feed=0935 submit=bmc_{d}")
        if str(a.get_parameter("g4b", "")) == "1" and a._g4b is None:
            from catalyst300_g4b import G4B
            a._g4b = G4B(a)
        self._cs = None
        if str(a.get_parameter("capsafe", "")) == "1":
            from catalyst300_capsafe import CapSafe
            self._cs = CapSafe(a)

    # ------------------------------------------------------- data layer
    def on_data(self, data):
        """Frozen FRED capture + bootstrap injection. Minute bars are
        NOT processed (the signal state is fed by _feed from history)."""
        a = self._a
        if a._t5yie is not None and data.contains_key(a._t5yie):
            p = data[a._t5yie]
            v = float(p.value)
            if not isnan(v):
                d = p.end_time.date()
                if not a._t5_dates or d > a._t5_dates[-1]:
                    a._t5_dates.append(d)
                    a._t5_vals.append(v)
                elif d == a._t5_dates[-1]:
                    a._t5_vals[-1] = v
        if a._dgs3mo is not None and data.contains_key(a._dgs3mo):
            p = data[a._dgs3mo]
            v = float(p.value)
            if not isnan(v):
                a._rf_daily[p.end_time.date()] = \
                    (1.0 + v / 100.0) ** (1.0 / 252.0) - 1.0
        if not a._test_injected and not a._live_boot_done \
                and a._live_started():
            pre_boot_inject(a)

    def _feed(self):
        """09:35 ET: register the previous session's ADJUSTED closes
        and feed the breaker (frozen daily-on_data semantics, D+1)."""
        a = self._a
        if self._cs:
            self._cs.tick()
        if self._cap_date != a.time.date():
            self._cap_date = a.time.date()
            a._capture_day(a.time.date())
        n = 0
        sample = []
        for t, sec in a._securities.items():
            for bar in a.history[TradeBar](
                    sec.symbol, timedelta(days=5), Resolution.DAILY,
                    data_normalization_mode=DataNormalizationMode.ADJUSTED):
                n += 1
                d = bar.end_time.date()
                # 3D-2R R13: a daily bar stamped with the CURRENT
                # session is an intraday partial, not a completed
                # close - it never enters signal state.
                if d == a.time.date():
                    continue
                ym = d.year * 100 + d.month
                c = float(bar.close)
                a._me_closes[t][ym] = c
                if d == a._me_last_session(t, ym):
                    a._me_obs[(t, ym)] = d
                a._live_bar_date[t] = d
                if t == "XLE" and (t not in self._fedd or d > self._fedd[t]):
                    self._fedd[t] = d
                    act = a._cb.on_close(c, a._regime_is_xle_full)
                    a._cb_active = a._cb.active
                    a._cb_act(act)
                if len(sample) < 9:
                    sample.append(f"{t}:{d}={c:.4f}")
        self._feed_n += 1
        if n == 0:
            self._feed_empty += 1
        if self._feed_n == 1:
            a.log("CAT300_E1_FEED1 " + ";".join(sample))

    # ------------------------------------------------------- execution
    def execute(self, targets: dict, tag: str) -> bool:
        """Deferral choke point: queue the submission for the
        before_market_close handler; markers advance now (decision
        time) exactly as the frozen in-call submission would."""
        a = self._a
        if self._queue and self._queue[-1][1] == tag \
                and dict(targets) == self._queue[-1][0]:
            return True
        self._queue.append((dict(targets), tag, a._live_sig_done))
        a._desired = dict(targets)
        a._live_exec_day = a.time.date()
        self._dec.append((a.time, tag))
        if not self._quiet:
            a.log(f"CAT300_E1_DEC {a.time:%Y-%m-%d %H:%M} {tag}")
        return True

    def _submit_due(self):
        """T-5/T-2 before actual close: submit the queued targets as
        market orders (they fill at RAW minute prices immediately)."""
        a = self._a
        if not self._queue:
            return
        self._cash_min = min(self._cash_min, a.portfolio.cash)
        f0 = len(self._fills)
        while self._queue:
            targets, tag, snap = self._queue[0]
            ts0 = a.time
            if self._cs:
                self._cs.pre(tag, targets)
            if self._cs and self._cs.should_hang(tag):
                self._cs.hang(targets, tag)
                self._sub.append((a.time, tag, True))
                self._queue.pop(0)
                break
            ok = Catalyst300Live._execute(a, targets, tag)
            if self._cs:
                self._cs.post(tag, targets)
            self._sub.append((a.time, tag, bool(ok)))
            if not self._quiet or not ok:
                a.log(f"CAT300_E1_SUB {ts0:%Y-%m-%d %H:%M}->{a.time:%H:%M} "
                      f"{tag} ok={bool(ok)}")
            if ok:
                self._queue.pop(0)
            else:
                # Roll back the monthly sig marker so the decision
                # retries; the queued entry stays for the next session.
                a._live_sig_done = snap
                break
        new = self._fills[f0:]
        if new and not self._quiet:
            a.log("CAT300_E1_FILLS " + ";".join(
                f"{s}:{q}@{p:.3f}" for _, s, q, p in new))

    def oev(self, oev):
        if self._cs:
            self._cs.oev(oev)
        if oev.status != OrderStatus.FILLED:
            return
        self._fills.append((self._a.time, oev.symbol.value,
                            oev.fill_quantity, oev.fill_price))
        self._cash_min = min(self._cash_min, self._a.portfolio.cash)

    # ---------------------------------------------------------- report
    def report(self):
        a = self._a
        if self._cs:
            self._cs.report()
        a.log(f"CAT300_E1_END dec={len(self._dec)} sub={len(self._sub)} "
              f"fills={len(self._fills)} qleft={len(self._queue)} "
              f"feeds={self._feed_n} feed_empty={self._feed_empty} "
              f"cash_min={self._cash_min:.2f}")
        for ts, tag in self._dec[:3]:
            a.log(f"CAT300_E1_DEC0 {ts:%Y-%m-%d %H:%M} {tag}")
        for ts, tag, ok in self._sub[:3]:
            a.log(f"CAT300_E1_SUB0 {ts:%Y-%m-%d %H:%M} {tag} ok={ok}")


def e1_fetch_me_closes(algo, ticker: str, start: datetime,
                       end: datetime) -> dict:
    """Frozen _fetch_me_closes with explicit ADJUSTED normalization
    (minute-RAW subscriptions would otherwise seed RAW closes)."""
    bars = algo.history[TradeBar](algo._securities[ticker].symbol,
                                  start, end, Resolution.DAILY,
                                  data_normalization_mode=DataNormalizationMode.ADJUSTED)
    out = {}
    for bar in bars:
        # 3D-2R R13: never seed signal state from the current
        # session's partial daily bar.
        if bar.end_time.date() >= algo.time.date():
            continue
        out[bar.end_time.year * 100 + bar.end_time.month] = float(bar.close)
    if not out:
        algo.log(f"CAT300_WARN no pre-start history for {ticker} "
                 f"from {start:%Y-%m-%d}")
    return out


def e1_replay(algo):
    """E1: verbatim Catalyst300Live._replay with ADJUSTED-forced daily
    history. Run-2 evidence for why: minute-RAW subs make default
    normalization return RAW (qqq_ath=397.85 vs canonical 386.62,
    deployments=20 vs 11) and the breaker then tripped on a RAW-vs-
    ADJUSTED scale mismatch at the first 09:35 feed."""
    if not algo._e1_mode:
        return Catalyst300Live._replay(algo)
    algo._live_sweep_gap = int(algo.get_parameter("live_sweep_gap", 1))
    last = algo._live_replay_last()
    algo._live_sig_done = last
    end = algo._month_end(last) + timedelta(days=1)
    seeds = {"IWB": datetime(2006, 6, 1), "QQQ": datetime(1999, 1, 1),
             "BIL": datetime(2007, 1, 1), "XLE": datetime(2006, 6, 1)}
    for t, s in seeds.items():
        algo._me_closes[t] = e1_fetch_me_closes(algo, t, s, end)

    if algo._fix_ath:
        prior = [v for k, v in algo._me_closes["QQQ"].items()
                 if k < algo._REPLAY_FIRST]
        if prior:
            algo._sl_fsm.ath = max(prior)
            algo.log(f"CAT300_ATH_INIT pre_replay_peak={algo._sl_fsm.ath:.2f} "
                     f"months={len(prior)}")

    xle_daily = []
    for bar in algo.history[TradeBar](algo._securities["XLE"].symbol,
                                      datetime(2007, 11, 1), end,
                                      Resolution.DAILY,
                                      data_normalization_mode=DataNormalizationMode.ADJUSTED):
        # 3D-2R R13: never replay a current-session partial daily bar.
        if bar.end_time.date() >= algo.time.date():
            continue
        xle_daily.append((bar.end_time.year * 100 + bar.end_time.month,
                          float(bar.close)))

    df = algo.history(algo._t5yie, datetime(2006, 6, 1), end, Resolution.DAILY)
    if df is not None and not df.empty and "value" in df.columns:
        for t_idx, v in zip(algo._time_index(df), df["value"]):
            f = float(v)
            if not isnan(f):
                d = t_idx.date() if hasattr(t_idx, "date") else t_idx
                if not algo._t5_dates or d > algo._t5_dates[-1]:
                    algo._t5_dates.append(d)
                    algo._t5_vals.append(f)

    months = algo._month_range(algo._REPLAY_FIRST, last)
    count = 0
    for ym in months:
        info = algo._step(ym)
        if info is None:
            # R1 C1: a missing replay month is a material state
            # transition that must not be silently skipped.
            algo._live_replay_gaps.append(ym)
            continue
        count += 1
        # R1 C1: _live_sig_done is the latest successfully processed
        # monthly signal, not an unconditionally presumed horizon.
        algo._live_sig_done = ym
        algo._replay_rows.append(info)
        algo._cb_sweep(xle_daily, algo._shift_ym(ym, 1))
    algo._live_replay_ok = not algo._live_replay_gaps
    # P3: replay months were stepped and concluded in-loop.
    algo._live_sig_processed = algo._live_sig_done

    # Restart continuity: XLE dailies between the replayed window and
    # the start date reproduce intramonth breaker trips a continuously
    # running deployment would have seen. Divergence class vs the
    # frozen backtest window is disclosed in the report.
    gap_swept = 0
    if algo._live_sweep_gap:
        hz = algo._live_deploy_date if algo.live_mode \
            else algo.start_date  # P4
        for bar in algo.history[TradeBar](algo._securities["XLE"].symbol,
                                          end, hz,
                                          Resolution.DAILY,
                                          data_normalization_mode=DataNormalizationMode.ADJUSTED):
            algo._cb.on_close(float(bar.close), algo._regime_is_xle_full)
            gap_swept += 1
        algo._cb_active = algo._cb.active

    algo._pending = algo._live_effective_now()
    algo.log(f"CAT300_LIVE_REPLAY_SUMMARY months={count} last={last} "
             f"gaps={algo._live_replay_gaps} gap_swept={gap_swept} "
             f"deployments={len(algo._sl_events)} "
             f"qqq_ath={algo._qqq_ath:.2f} armed={algo._sl_armed} "
             f"deployed={algo._sl_deployed} cb_active={algo._cb_active} "
             f"regime={algo._alloc_str(algo._regime_alloc)} "
             f"pending={algo._alloc_str(algo._pending)}")
    # R1 C1: bootstrap is unsafe while a replay month could not be
    # evaluated - historical signal inputs cannot self-resolve.
    if algo._live_replay_gaps:
        algo._live_halt(f"unsafe bootstrap: replay gaps "
                        f"{algo._live_replay_gaps}")
