# probe_p2.py - P2: daily signal timing (Phase 3B-1, directive C4 enhanced).
#
# Pre-registered assertions:
#   A1: the frozen subscription configuration (daily-resolution equity bars,
#       default algorithm settings) is reproduced WITHOUT importing frozen
#       source; the effective settings.daily_precise_end_time value and any
#       configuration difference vs the frozen description are logged.
#   A2: for each daily bar, the bar end_time and the actual on_data delivery
#       time (self.time / utc) are recorded separately, on regular and
#       early-close sessions (2025-07-03 close 13:00 ET).
#   A3: a completed daily-close signal is NOT available to a pre-close
#       execution event (T-5): at the T-5 event, today's daily bars have not
#       been delivered (no look-ahead). The minute SPY subscription is a
#       DIAGNOSTIC CLOCK only (documented separately, per C4); it is not part
#       of the frozen configuration.
#   A4: the exact timing at which completed daily signals become usable is
#       pinned (delivery time of the daily bar).
# Classification: observed LEAN backtest behavior. No orders placed.
#
# Run parameters: p2_variant = daily_only (default) | minute_clock

from AlgorithmImports import *

from probe_common import assert_log, tstamp, ensure_window


def setup(algo):
    variant = (algo.get_parameter("p2_variant") or "daily_only").lower()
    assert_log(
        algo, "P2",
        "A1 frozen-like daily subscriptions, daily_precise_end_time logged; "
        "A2 bar end_time vs on_data delivery time on regular + early-close sessions; "
        "A3 no look-ahead at T-5 event (minute_clock variant); A4 signal usability time pinned")
    algo.log("PROBE P2 INIT %s probe=p2 variant=%s" % (tstamp(algo), variant))
    ensure_window(algo, 2025, 7, 1, 2025, 7, 8)

    algo._p2_variant = variant
    algo.set_cash(100000)
    algo._dailies = {}
    for ticker in ("IWB", "QQQ", "XLE", "TQQQ", "CAOS"):
        algo._dailies[ticker] = algo.add_equity(ticker, Resolution.DAILY).symbol
    algo._seen_daily = {}      # ticker -> date of last delivered daily bar end_time
    algo._log_daily = {}       # ticker -> date already logged (one line per day)

    # C4: record the effective configuration (frozen project set no explicit
    # daily_precise_end_time; we reproduce the default and log it).
    algo.log("PROBE P2_CFG daily_precise_end_time=%s minute_clock=%s" % (
        algo.settings.daily_precise_end_time, variant == "minute_clock"))

    if variant == "minute_clock":
        algo._clock = algo.add_equity("SPY", Resolution.MINUTE).symbol
        algo._clock_bar_end = None
        algo.schedule.on(algo.date_rules.every_day("SPY"),
                         algo.time_rules.before_market_close("SPY", 5),
                         lambda: _preclose(algo))
    algo._data_hooks.append(lambda data: _on_data(algo, data))


def _on_data(algo, data):
    # Diagnostic clock bar tracking (minute_clock variant only).
    if algo._p2_variant == "minute_clock":
        clk = algo._clock
        if data.bars.contains_key(clk):
            algo._clock_bar_end = data.bars[clk].end_time

    for ticker, sym in algo._dailies.items():
        if not data.bars.contains_key(sym):
            continue
        bar = data.bars[sym]
        end_date = bar.end_time.date()
        algo._seen_daily[ticker] = end_date
        if algo._log_daily.get(ticker) != end_date:
            algo._log_daily[ticker] = end_date
            algo.log(
                "PROBE P2_BAR sym=%s %s bar_time=%s bar_end=%s close=%.4f "
                "delivered_at=%s" % (
                    ticker, tstamp(algo), bar.time.isoformat(), bar.end_time.isoformat(),
                    bar.close, algo.time.isoformat()))


def _preclose(algo):
    # T-5 execution-window analog. Check availability of TODAY's daily signal.
    today = algo.time.date()
    avail = ",".join(
        "%s:%s" % (ticker, "YES" if algo._seen_daily.get(ticker) == today else "NO")
        for ticker in algo._dailies)
    sec = algo.securities[algo._clock]
    close = sec.exchange.hours.get_next_market_close(algo.time, False)
    algo.log(
        "PROBE P2_EVENT %s close=%s clock_bar_end=%s daily_avail=[%s]" % (
            tstamp(algo), close.isoformat(),
            algo._clock_bar_end.isoformat() if algo._clock_bar_end is not None else "None",
            avail))
