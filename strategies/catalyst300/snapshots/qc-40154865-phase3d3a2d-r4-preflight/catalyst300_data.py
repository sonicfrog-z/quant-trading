"""Catalyst 300 data layer - Phase 3D-3A-2A production module.

Extraction of the frozen investment-data conventions from
catalyst300_frozen_main.py, catalyst300_live.py, catalyst300_e1.py and
catalyst300_d3.py into an independent module composed with the
algorithm instance (composition, NOT inheritance from any historical
Algorithm/Controller class). No order handling, no execution recovery,
no dependency on E1/E2/D3/D4 controller classes.

Function-level source mapping (destination <- source):
  month_end/shift_ym/month_range/last_n/time_index
      <- frozen_main._month_end/_shift_ym/_month_range/_last_n/_time_index
  fetch_me_closes            <- frozen_main._fetch_me_closes (normalization
      mode now explicit ADJUSTED - R13, same data as subscription-driven
      frozen fetch under the frozen _subscribe convention)
  fetch_xle_daily/fetch_t5yie_history <- live._replay history blocks
  capture_t5_point/capture_rf_point   <- frozen_main.on_data macro capture
      (T5YIE dedup latest-or-same-day; DGS3MO -> daily accrual rate)
  record_daily_bar           <- frozen_main.on_data _me_closes write plus
      the R13 _me_obs write-provenance rule (only genuinely delivered
      bars dated the month's FINAL tradeable session register an
      observation; fill-forward and current-session bars excluded)
  feed_daily                 <- e1._feed (5-day ADJUSTED history, current
      session excluded) - the minute-subscription-mode daily refresh
  last_session               <- main._me_last_session
      (Time.each_tradeable_day final eligible session, cached)
  data_ready                 <- live._live_data_ready (7-calendar-day dual
      freshness: bars AND T5YIE observed within 7 cal days of both the
      sig month end and the decision date)
  record_minute_bar/px_fresh/px_observation/px_consistent
                             <- d3.on_data + d3._px_fresh: fill-forward
      minute bars never refresh the observation timestamp; freshness is
      an INCLUSIVE 120-second same-session bound; the accepted
      observation stores the bar close so the controller can verify the
      consistency of the accepted observation with the actual sizing
      price
  corporate_action_census    <- new R13 helper: ADJUSTED/RAW daily ratio
      per date, ex-date census (corporate-action consistency)

R13 namespace discipline: signal state (_me_closes/_me_obs/_t5_*/_rf)
is ADJUSTED-daily only; minute-RAW execution observations (_px_ts/
_px_px) live in a separate namespace and can never be substituted into
signal state.

The module defines no subscriptions itself; the entry point creates
subscriptions and registers symbols/securities with this layer.

Phase 3D-3A-2B-R corrections: shared _valid_close gate on every daily
close ingestion (fetch_me_closes/fetch_xle_daily/feed_daily/
record_daily_bar); History bootstrap registers month-end provenance
(_me_obs) only when the month's final fetched bar is that month's
final tradeable session; last_session returns None for unregistered
tickers (never cached, so late registration still works); rf_accrual
returns None for a missing observation (never a silent zero);
data_ready now ENFORCES the 7-day dual bar freshness with {t}:
daily_bars markers (the ineffective pass branch is removed).
"""

from AlgorithmImports import *
from bisect import bisect_right
from datetime import date
from math import isfinite, isnan
import pandas as pd


class DataLayer:
    INCLUSIVE_PX_MAX_AGE_SECONDS = 120.0

    def __init__(self, algo):
        self._a = algo
        self._me_closes = {}
        self._me_obs = {}
        self._me_sess = {}
        self._t5_dates = []
        self._t5_vals = []
        self._rf_daily = {}
        self._bar_date = {}
        self._symbols = {}
        self._securities = {}
        self._fred_symbols = {}
        self._px_ts = {}
        self._px_px = {}
        self._full_mode = False

    # ---------------------------------------------------- registration
    def register(self, ticker, security):
        self._symbols[ticker] = security.symbol
        self._securities[ticker] = security
        if ticker not in self._me_closes:
            self._me_closes[ticker] = {}
        return security

    def register_fred(self, name, symbol):
        self._fred_symbols[name] = symbol
        return symbol

    def set_full_mode(self, full):
        """Full (daily-subscription) mode records delivered daily bars
        into the month-end-close store (frozen_main.on_data); the
        minute-subscription (e1) mode never does - history refreshes
        are explicit (feed_daily)."""
        self._full_mode = bool(full)

    def _log(self, msg):
        if self._a is not None:
            self._a.log(msg)

    # -------------------------------------------------- close validation
    @staticmethod
    def _valid_close(bar):
        """Shared ingestion gate: finite positive close or None."""
        try:
            c = float(bar.close)
        except (TypeError, ValueError):
            return None
        return c if isfinite(c) and c > 0.0 else None

    # -------------------------------------------------- native history
    def fetch_me_closes(self, ticker, start, end):
        """ADJUSTED daily history -> {ym: last close of month}.
        Normalization is explicit (R13): signal observations are
        ADJUSTED-basis, never raw and never minute. Invalid closes are
        skipped. Registers month-end provenance (_me_obs) ONLY when a
        month's final fetched bar is that month's final tradeable
        session (window clipping and mid-month ends never register).
        s4: fill-forward bars are rejected; a month whose final VALID
        bar is not its final tradeable session is REJECTED (incomplete
        close is never stored as verifiable)."""
        bars = self._a.history[TradeBar](self._symbols[ticker], start, end,
                                         Resolution.DAILY,
                                         data_normalization_mode=
                                         DataNormalizationMode.ADJUSTED)
        out = {}
        last_day = {}
        for bar in bars:
            if getattr(bar, "is_fill_forward", False):
                continue
            c = DataLayer._valid_close(bar)
            if c is None:
                continue
            d = bar.end_time.date()
            ym = d.year * 100 + d.month
            out[ym] = c
            last_day[ym] = d
        if not out:
            self._log(f"CAT300_ME_FETCH_EMPTY {ticker} "
                      f"from {start:%Y-%m-%d}")
        for ym in list(out):
            ls = self.last_session(ticker, ym)
            if ls is not None and last_day[ym] != ls:
                del out[ym]
                del last_day[ym]
                self._log(f"CAT300_ME_FINAL_MISSING {ticker} {ym}")
        self._me_closes[ticker] = out
        for ym, d in last_day.items():
            if self.last_session(ticker, ym) == d:
                self._me_obs[(ticker, ym)] = d
        return out

    def fetch_xle_daily(self, start, end):
        out = []
        for bar in self._a.history[TradeBar](self._symbols["XLE"], start,
                                             end, Resolution.DAILY,
                                             data_normalization_mode=
                                             DataNormalizationMode.ADJUSTED):
            if getattr(bar, "is_fill_forward", False):
                continue
            c = DataLayer._valid_close(bar)
            if c is None:
                continue
            # R-correction (section 5): mark the consumed XLE close as
            # the high-water bar date so the replay gap-sweep and the
            # first live feed_daily hand off exactly-once (the swept
            # monthly last close is never re-fed as a daily).
            d = bar.end_time.date()
            prev = self._bar_date.get("XLE")
            if prev is None or d > prev:
                self._bar_date["XLE"] = d
            out.append((bar.end_time.year * 100 + bar.end_time.month, c))
        return out

    def fetch_t5yie_history(self, start, end):
        """T5YIE alignment: strict increasing dedup (drop repeats and
        same-day refires) - frozen replay convention."""
        df = self._a.history(self._fred_symbols["T5YIE"], start, end,
                             Resolution.DAILY)
        if df is None or df.empty or "value" not in df.columns:
            return 0
        n = 0
        for t_idx, v in zip(self.time_index(df), df["value"]):
            f = float(v)
            if isnan(f):
                continue
            d = t_idx.date() if hasattr(t_idx, "date") else t_idx
            if not self._t5_dates or d > self._t5_dates[-1]:
                self._t5_dates.append(d)
                self._t5_vals.append(f)
                n += 1
        return n

    # --------------------------------------------- on_data macro capture
    def capture_t5_point(self, point):
        """T5YIE slice: dedup latest-or-same-day (frozen on_data)."""
        f = float(point.value)
        if isnan(f):
            return False
        d = point.end_time.date()
        if self._t5_dates and d == self._t5_dates[-1]:
            self._t5_vals[-1] = f
            return True
        if self._t5_dates and d < self._t5_dates[-1]:
            return False
        self._t5_dates.append(d)
        self._t5_vals.append(f)
        return True

    def capture_rf_point(self, point):
        """DGS3MO slice -> daily accrual rate (1+y)^(1/252)-1."""
        f = float(point.value)
        if isnan(f):
            return False
        d = point.end_time.date()
        if d not in self._rf_daily:
            self._rf_daily[d] = (1.0 + f / 100.0) ** (1.0 / 252.0) - 1.0
        return True

    # ------------------------------------------- daily-signal recording
    def record_daily_bar(self, ticker, bar, now=None):
        """Delivered daily bar (full mode): R13 gating before the
        month-end-close store and the final-session observation."""
        if getattr(bar, "is_fill_forward", False):
            return "fill_forward"
        d = bar.end_time.date()
        if now is not None and d == now.date():
            return "current_session"
        c = DataLayer._valid_close(bar)
        if c is None:
            return "invalid_close"
        ym = d.year * 100 + d.month
        self._bar_date[ticker] = d
        self._me_closes[ticker][ym] = c
        if self.last_session(ticker, ym) == d:
            self._me_obs[(ticker, ym)] = d
            return "final_session"
        return "mid_month"

    def feed_daily(self, ticker, lookback_days=5, now=None):
        """e1._feed convention: explicit ADJUSTED daily history for one
        ticker, excluding the current (incomplete) session; updates the
        close store, the observation provenance and the bar-date
        freshness map. s4: fill-forward bars rejected; a bar for a PAST
        month that is not that month's final tradeable session is
        rejected (missing-final-session, refresh mode). Returns the
        closes of NEWLY observed sessions [(date, close)] for
        downstream state feeding."""
        if now is None:
            now = self._a.time
        bars = self._a.history[TradeBar](self._symbols[ticker],
                                         timedelta(days=lookback_days),
                                         Resolution.DAILY,
                                         data_normalization_mode=
                                         DataNormalizationMode.ADJUSTED)
        out = []
        for bar in bars:
            if getattr(bar, "is_fill_forward", False):
                continue
            c = DataLayer._valid_close(bar)
            if c is None:
                continue
            d = bar.end_time.date()
            if d == now.date():
                continue
            ym = d.year * 100 + d.month
            # R-correction (directive 3D-3A-2C-R section 5): strictly
            # chronological exactly-once feeding. An EQUAL date and any
            # EARLIER already-consumed date (overlapping History
            # windows, bootstrap/replay handoff) must never re-feed a
            # consumed close into the live-style breaker FSM.
            last = self._bar_date.get(ticker)
            if last is not None and d <= last:
                continue
            self._bar_date[ticker] = d
            ls = self.last_session(ticker, ym)
            if ls is not None and d != ls \
                    and ym < now.year * 100 + now.month:
                self._log(f"CAT300_FEED_FINAL_MISSING {ticker} {ym} {d}")
                continue
            self._me_closes[ticker][ym] = c
            if ls == d:
                self._me_obs[(ticker, ym)] = d
            out.append((d, c))
        return out

    # ------------------------------------- final eligible session (R13)
    def last_session(self, ticker, ym):
        key = (ticker, ym)
        if key not in self._me_sess:
            sec = self._securities.get(ticker)
            if sec is None:
                # unregistered ticker: fail-safe None, NOT cached
                return None
            y, m = divmod(ym, 100)
            end = DataLayer.month_end(ym)
            if not isinstance(end, datetime):
                end = datetime(end.year, end.month, end.day)
            days = list(Time.each_tradeable_day(sec,
                                                datetime(y, m, 1), end))
            self._me_sess[key] = days[-1].date() if days else None
        return self._me_sess[key]

    def me_observation_ok(self, ticker, ym):
        """R13: the sig-month close must have been observed from a
        genuine delivered daily bar dated the month's FINAL tradeable
        session. Current-session exclusion alone is insufficient."""
        ls = self.last_session(ticker, ym)
        obs = self._me_obs.get((ticker, ym))
        return obs is not None and ls is not None and obs == ls, ls, obs

    def me_lookback_ok(self, ticker, ym, n):
        """S7: EVERY month in the contiguous lookback window ending at
        ym needs a genuine final-session observation (R13 provenance),
        not only the sig month. Fail-closed on any missing month."""
        for i in range(n):
            if not self.me_observation_ok(
                    ticker, DataLayer.shift_ym(ym, -i))[0]:
                return False
        return True

    def me_close(self, ticker, ym):
        return self._me_closes[ticker][ym]

    def last_n(self, ticker, ym, n):
        # 2C-0R Fix 5: CONTIGUOUS final-session lookback only; a hole
        # fails closed (empty) instead of silently shifting the window
        cl = self._me_closes[ticker]
        want = [DataLayer.shift_ym(ym, -i) for i in range(n - 1, -1, -1)]
        if any(k not in cl for k in want):
            return []
        return [cl[k] for k in want]

    # --------------------------------------------- macro read accessors
    def t5_at(self, date):
        i = bisect_right(self._t5_dates, date)
        return self._t5_vals[i - 1] if i > 0 else None

    def t5_at_obs(self, date):
        i = bisect_right(self._t5_dates, date)
        if i == 0:
            return None, ""
        return self._t5_vals[i - 1], str(self._t5_dates[i - 1])

    def rf_accrual(self, date):
        # missing observation -> None (never a silent zero)
        return self._rf_daily.get(date)

    # --------------------------------------------- minute observations
    def record_minute_bar(self, ticker, bar):
        """RAW minute bar -> execution-price observation. A fill-forward
        bar is a subscription-gap artifact carrying the stale
        consolidated price, not a fresh observation: it must never
        refresh the observation timestamp (d3 convention)."""
        if getattr(bar, "is_fill_forward", False):
            return False
        self._px_ts[ticker] = bar.end_time
        self._px_px[ticker] = float(bar.close)
        return True

    def px_fresh(self, ticker, now):
        """Inclusive 120-second same-session freshness. Returns
        (ok, age_seconds)."""
        ts = self._px_ts.get(ticker)
        if ts is None:
            return False, -1.0
        age = (now - ts).total_seconds()
        if age < 0.0 or age > self.INCLUSIVE_PX_MAX_AGE_SECONDS:
            return False, age
        if ts.date() != now.date():
            return False, age
        return True, age

    def px_observation(self, ticker, now):
        """Sizing-readiness view: positive finite price, genuine
        observation timestamp, freshness verdict."""
        ts = self._px_ts.get(ticker)
        px = self._px_px.get(ticker)
        ok, age = self.px_fresh(ticker, now)
        finite_positive = px is not None and isfinite(px) and px > 0.0
        return {"ts": ts, "age_seconds": age, "fresh": ok,
                "price": px, "finite_positive": finite_positive}

    def px_consistent(self, ticker, sizing_price, tolerance=1e-6):
        """Consistency between the accepted observation and the actual
        sizing price (relative tolerance)."""
        obs = self._px_px.get(ticker)
        if obs is None or sizing_price is None:
            return False
        return abs(sizing_price - obs) <= tolerance * abs(obs)

    # ---------------------------------------- corporate-action census
    def corporate_action_census(self, ticker, start, end):
        """Ex-date census: dates where the ADJUSTED/RAW daily ratio
        changes. s4: fill-forward bars rejected in BOTH legs.
        Validation helper (pure data)."""
        raw = {}
        for bar in self._a.history[TradeBar](self._symbols[ticker], start,
                                             end, Resolution.DAILY,
                                             data_normalization_mode=
                                             DataNormalizationMode.RAW):
            if getattr(bar, "is_fill_forward", False):
                continue
            raw[bar.end_time.date()] = float(bar.close)
        adj = {}
        for bar in self._a.history[TradeBar](self._symbols[ticker], start,
                                             end, Resolution.DAILY,
                                             data_normalization_mode=
                                             DataNormalizationMode.ADJUSTED):
            if getattr(bar, "is_fill_forward", False):
                continue
            adj[bar.end_time.date()] = float(bar.close)
        out = []
        prev = None
        for d in sorted(set(raw) & set(adj)):
            ratio = adj[d] / raw[d] if raw[d] else float("nan")
            if (prev is None or not isfinite(prev)
                    or abs(ratio - prev) > 1e-9):
                out.append(d)
            prev = ratio
        return out

    # ------------------------------------------------ data readiness
    # frozen signal lookbacks (IWB SMA8, QQQ 7, BIL 7) - data_ready
    # enforces CONTIGUOUS months ending at sig for each
    REQUIRED_LOOKBACK = {"IWB": 8, "QQQ": 7, "BIL": 7}

    def data_ready(self, sig, required_closes=("IWB", "QQQ", "BIL"),
                   required_prices=(), freshness_days=7):
        """live._live_data_ready semantics. missing: required sig-month
        closes absent, provenance failure ({t}:provenance - the sig
        close is not from a genuine final-session bar), or a
        non-contiguous lookback ({t}:lookback, frozen IWB 8 / QQQ 7 /
        BIL 7). no_px: non-positive price, a bar predating the
        shared latest daily observation, or ENFORCED 7-calendar-day
        dual bar staleness ({t}:daily_bars). Dual 7-calendar-day
        freshness on bars and T5YIE against both the sig month end and
        the decision date."""
        missing, no_px = [], []
        sig_end = DataLayer.month_end(sig).date()
        for t in required_closes:
            if t not in self._me_closes or sig not in self._me_closes[t]:
                missing.append(f"{t}:closes")
                continue
            # s4 provenance + contiguous lookback (IWB 8 / QQQ 7 / BIL 7)
            if not self.me_observation_ok(t, sig)[0]:
                missing.append(f"{t}:provenance")
            n = DataLayer.REQUIRED_LOOKBACK.get(t)
            if n is not None:
                keys = sorted(k for k in self._me_closes[t] if k <= sig)
                want, k = [], sig
                for _ in range(n):
                    want.append(k)
                    k = DataLayer.shift_ym(k, -1)
                want.reverse()
                if len(keys) < n or keys[-n:] != want:
                    missing.append(f"{t}:lookback")
        now = self._a.time
        last_bar = max(self._bar_date.values()) if self._bar_date else None
        stale_bars = last_bar is None \
            or (now.date() - last_bar).days > freshness_days \
            or (sig_end - last_bar).days > freshness_days
        for t in required_prices:
            if stale_bars:
                no_px.append(f"{t}:daily_bars")
            sec = self._securities.get(t)
            px = sec.price if sec is not None else 0.0
            bd = self._bar_date.get(t)
            if px <= 0.0 or bd is None or bd != last_bar:
                no_px.append(f"{t}:{'stale' if bd is not None else 'no_bar'}")
        t5_ok = bool(self._t5_dates) \
            and (now.date() - self._t5_dates[-1]).days <= freshness_days \
            and (sig_end - self._t5_dates[-1]).days <= freshness_days
        if not t5_ok:
            missing.append("T5YIE:stale")
        return missing, no_px

    # ------------------------------------------- date/month utilities
    @staticmethod
    def month_end(ym):
        y, m = divmod(ym, 100)
        if m == 12:
            return datetime(y + 1, 1, 1) - timedelta(days=1)
        return datetime(y, m + 1, 1) - timedelta(days=1)

    @staticmethod
    def shift_ym(ym, k):
        y, m = divmod(ym, 100)
        total = y * 12 + (m - 1) + k
        y2, m2 = divmod(total, 12)
        return y2 * 100 + m2 + 1

    @staticmethod
    def month_range(first, last):
        out, cur = [], first
        while cur <= last:
            out.append(cur)
            cur = DataLayer.shift_ym(cur, 1)
        return out

    @staticmethod
    def time_index(df):
        idx = df.index
        if getattr(idx, "nlevels", 1) > 1:
            for i in range(idx.nlevels):
                lv = idx.get_level_values(i)
                if isinstance(lv[0], (datetime, pd.Timestamp)):
                    return pd.DatetimeIndex(lv)
            raise ValueError("history DataFrame has no datetime index level")
        return pd.DatetimeIndex(idx)


def data_self_test():
    """Deterministic focused tests (pure, no algorithm instance).
    Returns rows (name, ok, detail)."""
    rows = []
    def check(name, cond, detail=""):
        rows.append((name, bool(cond), detail))
    check("shift_ym_dec", DataLayer.shift_ym(200012, 1) == 200101)
    check("shift_ym_jan_back", DataLayer.shift_ym(200001, -1) == 199912)
    check("month_end_dec", DataLayer.month_end(202312).day == 31)
    check("month_end_nov", DataLayer.month_end(202311).day == 30)
    check("month_range_span",
          DataLayer.month_range(200711, 200802)
          == [200711, 200712, 200801, 200802])
    dl = DataLayer(None)
    dl._me_closes["QQQ"] = {202211: 300.0, 202212: 310.0, 202301: 320.0,
                            202302: 300.0}
    check("last_n_window", dl.last_n("QQQ", 202302, 3) == [310.0, 320.0, 300.0])
    # 2C-0R Fix 5: non-contiguous window fails CLOSED (no clamping)
    check("last_n_hole_fails_closed", dl.last_n("QQQ", 202301, 7) == [])
    dl._t5_dates = [date(2023, 1, 31), date(2023, 2, 28)]
    dl._t5_vals = [2.5, 2.6]
    check("t5_at_inclusive", dl.t5_at(date(2023, 2, 28)) == 2.6)
    check("t5_at_before_series", dl.t5_at(date(2023, 1, 1)) is None)
    obs, obs_d = dl.t5_at_obs(date(2023, 2, 28))
    check("t5_at_obs_pair", obs == 2.6 and obs_d == "2023-02-28")
    # minute-observation freshness: inclusive 120 s same-session bound
    now = datetime(2023, 4, 3, 12, 0, 0)
    class FakeBar:
        def __init__(self, ts, ff=False, close=42.0):
            self.end_time = ts
            self.close = close
            self.is_fill_forward = ff
    check("px_ff_rejected", dl.record_minute_bar("QQQ",
          FakeBar(now - timedelta(seconds=60), True)) is False)
    check("px_ts_unset_after_ff", "QQQ" not in dl._px_ts)
    dl.record_minute_bar("QQQ", FakeBar(now - timedelta(seconds=120)))
    check("px_fresh_inclusive_120", dl.px_fresh("QQQ", now) == (True, 120.0))
    dl.record_minute_bar("QQQ", FakeBar(now - timedelta(seconds=121)))
    check("px_fresh_121_stale", dl.px_fresh("QQQ", now)[0] is False)
    check("px_finite_positive", dl.px_observation("QQQ", now)
          ["finite_positive"] is True)
    check("px_consistent_ok", dl.px_consistent("QQQ", 42.0) is True)
    check("px_consistent_reject", dl.px_consistent("QQQ", 45.0) is False)
    # final-session observation gate (synthetic calendar)
    dl._me_sess[("XLE", 202304)] = date(2023, 4, 28)
    dl._me_obs[("XLE", 202304)] = date(2023, 4, 28)
    check("me_obs_ok", dl.me_observation_ok("XLE", 202304)[0] is True)
    dl._me_obs[("XLE", 202304)] = date(2023, 4, 14)
    check("me_obs_mid_month_blocked",
          dl.me_observation_ok("XLE", 202304)[0] is False)
    check("me_obs_missing_blocked",
          dl.me_observation_ok("XLE", 202305)[0] is False)
    # 2B-R corrections: close validation, fail-safe accessors, data_ready
    check("valid_close_ok", DataLayer._valid_close(FakeBar(now)) == 42.0)
    check("valid_close_nan", DataLayer._valid_close(
        FakeBar(now, close=float("nan"))) is None)
    check("valid_close_neg", DataLayer._valid_close(
        FakeBar(now, close=-1.0)) is None)
    check("valid_close_zero", DataLayer._valid_close(
        FakeBar(now, close=0.0)) is None)
    check("rf_accrual_missing_none",
          dl.rf_accrual(date(2023, 3, 1)) is None)
    dl._rf_daily[date(2023, 3, 2)] = 0.0001
    check("rf_accrual_present", dl.rf_accrual(date(2023, 3, 2)) == 0.0001)
    check("last_session_unregistered_none",
          dl.last_session("ZZZ", 202304) is None)
    class FakeAlgo:
        def __init__(self, t):
            self.time = t
    dl2 = DataLayer(FakeAlgo(datetime(2023, 4, 3, 9, 0)))
    dl2._bar_date["IWB"] = date(2023, 2, 10)  # 52 days stale
    dl2._t5_dates = [date(2023, 4, 1)]
    dl2._t5_vals = [2.3]
    dl2._me_closes["IWB"] = {202303: 100.0}
    miss, no_px = dl2.data_ready(202303, required_prices=("IWB",))
    check("data_ready_bar_stale_marked", "IWB:daily_bars" in no_px)
    check("data_ready_px_stale_marked",
          any(x.startswith("IWB:stale") for x in no_px))
    check("data_ready_enforced_missing", "QQQ:closes" in miss)
    dl2._bar_date["IWB"] = date(2023, 4, 1)
    miss2, no_px2 = dl2.data_ready(202303, required_prices=("IWB",))
    check("data_ready_fresh_no_bar_marker",
          not any(x.endswith("daily_bars") for x in no_px2))
    # 2C-0 data_ready: provenance + contiguous frozen lookback gates.
    # Negative path first: dl2 has only IWB 202303 -> provenance AND
    # lookback markers; QQQ/BIL remain closes-missing
    miss3, _ = dl2.data_ready(202303, required_prices=("IWB",))
    check("data_ready_provenance_marked", "IWB:provenance" in miss3)
    check("data_ready_lookback_marked", "IWB:lookback" in miss3)
    check("data_ready_others_still_closes",
          "QQQ:closes" in miss3 and "BIL:closes" in miss3)
    # Positive path: seed contiguous windows + genuine final-session
    # provenance for IWB(8) / QQQ(7) / BIL(7) ending 202303
    yms_iwb = [202208, 202209, 202210, 202211, 202212,
               202301, 202302, 202303]
    yms_7 = [202209, 202210, 202211, 202212, 202301, 202302, 202303]
    for t, yms in (("IWB", yms_iwb), ("QQQ", yms_7), ("BIL", yms_7)):
        dl2._me_closes.setdefault(t, {})
        for i, ym in enumerate(yms):
            dl2._me_closes[t][ym] = 100.0 + i
            ds = date(2023, 3, 31) if ym == 202303 else date(
                ym // 100, ym % 100, 15)
            dl2._me_sess[(t, ym)] = ds
            dl2._me_obs[(t, ym)] = ds
    miss4, _ = dl2.data_ready(202303, required_prices=("IWB",))
    check("data_ready_provenance_ok",
          not any(x.endswith(":provenance") for x in miss4))
    check("data_ready_lookback_ok",
          not any(x.endswith(":lookback") for x in miss4))
    check("data_ready_closes_ok",
          not any(x.endswith(":closes") for x in miss4))
    # Break contiguity: drop QQQ 202209 -> QQQ:lookback marked
    del dl2._me_closes["QQQ"][202209]
    miss5, _ = dl2.data_ready(202303, required_prices=("IWB",))
    check("data_ready_gap_marked", "QQQ:lookback" in miss5)
    # Break provenance: IWB 202303 obs no longer the final session
    dl2._me_obs[("IWB", 202303)] = date(2023, 3, 30)
    miss6, _ = dl2.data_ready(202303, required_prices=("IWB",))
    check("data_ready_bad_obs_marked", "IWB:provenance" in miss6)
    return rows
