from AlgorithmImports import *

from probe_common import ensure_window


# P8 - early-close MOC cutoff and holiday spillover guard. v2.
#
# v1 finding (8852a5304e227ac83eee30e80398d556, preserved): ALL 4 MOC
# submissions rejected (ticket -10). LEAN rule (platform error text):
# "you must place MOC orders at least 15.5 minutes before the close"
# (buffer = MarketOnCloseOrder.submission_time_buffer, default 15.5 min).
# Submissions inside the last 15.5 min are INVALID orders.
# v1 also found: on early-close day 2025-07-03 the fixed 13:05 and 15:55
# scheduled events STILL FIRED - scheduled events are NOT market-hours
# guarded (spillover exists; the algorithm must self-guard).
# v1 log cap cut the stream at ~2025-08-15, so the 2026-07-03 full-closure
# evidence was never persisted -> split into two window runs.
#
# Pre-registered assertions (v2):
# A1 (w1): MOC submitted 15:30 on full day 2025-07-02 is accepted and
#     fills at the 16:00 close.
# A2 (w1): MOC submitted 12:25 on early-close day 2025-07-03 (close
#     13:00 ET) is accepted and fills at the early close 13:00.
# A3 (w1): fixed 13:05 and 15:55 events fire on 2025-07-03 despite market
#     closed at 13:00 (spillover CONFIRMED - must self-guard in 3B-2).
# A4 (w2): every_day(spy) events do NOT fire on 2026-07-03 (full market
#     closure) and no orders exist that day; the MOC from 2026-07-02 does
#     not spill a fill into 2026-07-03.
# A5 (both): rejected-late submissions (inside 15.5 min) produce invalid
#     tickets - documented as the MOC cutoff rule.


def setup(algo):
    w2 = (algo.get_parameter("p8_w2") or "0") == "1"
    if w2:
        ensure_window(algo, 2026, 6, 25, 2026, 7, 7)
        moc_dates = {"2026-07-02": "16:00_full_close"}
    else:
        ensure_window(algo, 2025, 7, 1, 2025, 7, 8)
        moc_dates = {
            "2025-07-02": "16:00_full_close",
            "2025-07-03": "13:00_early_close",
        }
    algo.xle = algo.add_equity("XLE", Resolution.MINUTE).symbol
    algo.qqq = algo.add_equity("QQQ", Resolution.MINUTE).symbol
    spy = algo.add_equity("SPY", Resolution.MINUTE).symbol
    algo._p8_moc_dates = moc_dates

    def _moc(sym, tag):
        ticket = algo.market_on_close_order(sym, 1, tag=tag)
        algo.log("PROBE P8_MOC_SUB t=%s tag=%s sym=%s ticket=%s"
                 % (algo.time, tag, sym, ticket))

    def _evt_1530():
        d = algo.time.strftime("%Y-%m-%d")
        if d in algo._p8_moc_dates:
            _moc(algo.xle, "moc_%s_1530" % d)
        algo.log("PROBE P8_EVT1530 t=%s (fired)" % algo.time)

    def _evt_1225():
        d = algo.time.strftime("%Y-%m-%d")
        if d in algo._p8_moc_dates:
            _moc(algo.qqq, "moc_%s_1225" % d)
        algo.log("PROBE P8_EVT1225 t=%s (fired)" % algo.time)

    def _evt_1305():
        algo.log("PROBE P8_EVT1305 t=%s (fired AFTER early close?)"
                 % algo.time)

    def _evt_1555():
        algo.log("PROBE P8_EVT1555 t=%s (fired)" % algo.time)

    def _on_event(oe):
        if str(oe.status) in ("FILLED", "INVALID", "CANCELED"):
            algo.log(
                "PROBE P8_ORDER t=%s status=%s tag=%s id=%s sym=%s "
                "qty=%s fill_px=%s"
                % (algo.time, oe.status, oe.tag, oe.order_id, oe.symbol,
                   oe.fill_quantity, oe.fill_price))

    algo.schedule.on(algo.date_rules.every_day(spy),
                     algo.time_rules.at(15, 30), _evt_1530)
    algo.schedule.on(algo.date_rules.every_day(spy),
                     algo.time_rules.at(12, 25), _evt_1225)
    algo.schedule.on(algo.date_rules.every_day(spy),
                     algo.time_rules.at(13, 5), _evt_1305)
    algo.schedule.on(algo.date_rules.every_day(spy),
                     algo.time_rules.at(15, 55), _evt_1555)
    algo._order_hooks.append(_on_event)
    algo.log("PROBE P8_INIT w2=%s xle=%s qqq=%s moc_dates=%s"
             % (w2, algo.xle, algo.qqq, sorted(algo._p8_moc_dates)))
