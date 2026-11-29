# probe_p1.py - P1: scheduled events and price freshness (Phase 3B-1).
#
# Pre-registered assertions (directive P1 + correction C1):
#   A1: time_rules.before_market_close("SPY", N), N in {5, 2}, fires at the
#       security's exchange-relative scheduled time (actual session close minus
#       N minutes; no hardcoded 16:00 ET) on every session in the window.
#   A2: no fire on the 2026-07-03 full holiday (Independence Day observed);
#       on the 2025-07-03 early close (13:00 ET) the callbacks are 12:55 and
#       12:58 ET.
#   A3: staleness (event fire time minus latest received bar end_time) is
#       recorded at every callback with the cached price and the last on_data
#       slice time, so a deterministic staleness-rejection rule is derivable.
# Classification: documented platform behavior (Scheduled Events) + observed
# LEAN backtest behavior. No orders placed.

from AlgorithmImports import *
from datetime import timedelta

from probe_common import assert_log, tstamp, acct, ensure_window, session_close


def setup(algo):
    assert_log(
        algo, "P1",
        "A1 exchange-relative before_market_close(5,2) fire times; "
        "A2 no fire on 2026-07-03 holiday, 2025-07-03 early close fires 12:55/12:58 ET; "
        "A3 staleness distribution recorded")
    algo.log("PROBE P1 INIT %s probe=p1" % tstamp(algo))
    ensure_window(algo, 2026, 7, 1, 2026, 7, 10)

    algo._spy = algo.add_equity("SPY", Resolution.MINUTE).symbol
    sec = algo.securities[algo._spy]
    hours = sec.exchange.hours

    # Calendar verification against LEAN's own exchange-hours configuration
    # (independently cross-checked against the official NYSE/ICE calendars).
    h26 = datetime(2026, 7, 3)
    h25 = datetime(2025, 7, 3)
    close_25 = hours.get_next_market_close(datetime(2025, 7, 3, 12, 0), False)
    close_26_jul2 = hours.get_next_market_close(datetime(2026, 7, 2, 12, 0), False)
    close_26_jul1 = hours.get_next_market_close(datetime(2026, 7, 1, 12, 0), False)
    algo.log(
        "PROBE P1_CAL is_open(2026-07-03)=%s is_open(2025-07-03)=%s "
        "close(2025-07-03)=%s close(2026-07-01)=%s close(2026-07-02)=%s tz=%s" % (
            hours.is_date_open(h26), hours.is_date_open(h25),
            close_25.isoformat(), close_26_jul1.isoformat(), close_26_jul2.isoformat(),
            sec.exchange.time_zone))

    algo._last_bar_end = None
    algo._last_quote_end = None
    algo._fired_count = {}

    algo.schedule.on(algo.date_rules.every_day("SPY"),
                     algo.time_rules.before_market_close("SPY", 5),
                     lambda: _fire(algo, 5))
    algo.schedule.on(algo.date_rules.every_day("SPY"),
                     algo.time_rules.before_market_close("SPY", 2),
                     lambda: _fire(algo, 2))
    acct(algo, "P1_INIT")
    algo._data_hooks.append(lambda data: _on_data(algo, data))


def _on_data(algo, data):
    spy = algo._spy
    if data.bars.contains_key(spy):
        bar = data.bars[spy]
        algo._last_bar_end = bar.end_time
    if data.quote_bars.contains_key(spy):
        qb = data.quote_bars[spy]
        algo._last_quote_end = qb.end_time


def _fire(algo, n):
    sec = algo.securities[algo._spy]
    close = session_close(sec, algo.time)
    target = close - timedelta(minutes=n)
    last_end = algo._last_bar_end
    staleness = (algo.time - last_end) if last_end is not None else None
    key = algo.time.strftime("%Y%m%d")
    first_today = key not in algo._fired_count
    algo._fired_count[key] = algo._fired_count.get(key, 0) + 1
    od_same = (algo._last_od_slice_time == algo.time) if algo._last_od_slice_time is not None else False
    if first_today:
        algo.log("PROBE P1_CLOSE %s close=%s" % (key, close.isoformat()))
    algo.log(
        "PROBE P1_FIRE n=%d %s close=%s target=%s bar_end=%s quote_end=%s "
        "staleness=%s px=%.4f od_same_slice=%s first_today=%s" % (
            n, tstamp(algo), close.isoformat(), target.isoformat(),
            last_end.isoformat() if last_end is not None else "None",
            algo._last_quote_end.isoformat() if algo._last_quote_end is not None else "None",
            str(staleness), sec.price, od_same, first_today))
