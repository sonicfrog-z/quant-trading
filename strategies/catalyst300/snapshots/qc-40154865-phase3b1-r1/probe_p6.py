from AlgorithmImports import *

from probe_common import ensure_window


# P6 - dual-subscription dispatch and dividend/split windows.
#
# Pre-registered assertions:
# A1: the same symbol (QQQ) subscribed at BOTH minute and daily resolution
#     delivers daily-shaped bars into on_data alongside minute bars; the
#     16:00 slice collision is resolved empirically and logged (which bar
#     occupies slice.bars[key] at the close minute).
# A2: dividend events appear in slice.dividends on the ex-date (ex-date
#     open), logged with reference price / distribution fields.
# A3: split events (if any in window) appear in slice.splits, logged.
# A4: the daily stream survives the whole window (>= 1 daily-shaped bar per
#     traded day, counted once per day).
#
# Design: add QQQ twice (MINUTE + DAILY), keep handle on both symbols,
# log bar lines only for end_time >= 15:55 (afternoon tail) to stay under
# the log cap, plus a per-day summary line at the 16:00 slice, plus every
# dividend/split event. Window 2026-06-15..2026-06-30 targets the June QQQ
# ex-dividend date; if no dividend appears, a September window run follows.


def setup(algo):
    ensure_window(algo, 2026, 6, 15, 2026, 6, 30)
    algo.qqq_m = algo.add_equity("QQQ", Resolution.MINUTE).symbol
    algo.qqq_d = algo.add_equity("QQQ", Resolution.DAILY).symbol
    algo._p6_day_count = {}
    algo._p6_daily_count = {}

    def _on_data(data):
        day = algo.time.strftime("%Y-%m-%d")
        has_bar = algo.qqq_m in data.bars
        if has_bar:
            bar = data.bars[algo.qqq_m]
            algo._p6_day_count[day] = algo._p6_day_count.get(day, 0) + 1
            # daily-shaped: opens 09:30, closes 16:00, same symbol key
            if (bar.end_time.hour == 16 and bar.end_time.minute == 0
                    and bar.time.hour == 9 and bar.time.minute == 30):
                algo._p6_daily_count[day] = (
                    algo._p6_daily_count.get(day, 0) + 1)
                algo.log(
                    "PROBE P6_DAILY t=%s bar_time=%s bar_end=%s close=%s "
                    "period=%s" % (algo.time, bar.time, bar.end_time,
                                   bar.close, bar.period))
            elif (bar.end_time.hour == 15 and bar.end_time.minute >= 55
                    and bar.end_time.hour * 60 + bar.end_time.minute
                    >= 15 * 60 + 55):
                algo.log(
                    "PROBE P6_MIN t=%s bar_time=%s bar_end=%s close=%s"
                    % (algo.time, bar.time, bar.end_time, bar.close))

        for sym, div in data.dividends.items():
            algo.log(
                "PROBE P6_DIV t=%s sym=%s ref_px=%s distribution=%s "
                "end_time=%s"
                % (algo.time, sym, div.reference_price,
                   div.distribution, div.end_time))
        for sym, split in data.splits.items():
            algo.log(
                "PROBE P6_SPLIT t=%s sym=%s ref_px=%s split=%s end_time=%s"
                % (algo.time, sym, split.reference_price,
                   split.split, split.end_time))

    # once per day at the 16:00 close minute, log the collision verdict
    def _tail():
        day = algo.time.strftime("%Y-%m-%d")
        algo.log(
            "PROBE P6_DAY %s bars_delivered=%s daily_shaped=%s"
            % (day, algo._p6_day_count.get(day, 0),
               algo._p6_daily_count.get(day, 0)))

    spy = algo.add_equity("SPY", Resolution.MINUTE).symbol
    algo.schedule.on(
        algo.date_rules.every_day(spy),
        algo.time_rules.before_market_close(spy, 5),
        _tail,
    )
    algo._data_hooks.append(_on_data)
    algo.log("PROBE P6_INIT qqq_m=%s qqq_d=%s" % (algo.qqq_m, algo.qqq_d))
