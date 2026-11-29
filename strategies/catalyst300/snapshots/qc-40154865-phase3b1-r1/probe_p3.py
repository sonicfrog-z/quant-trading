from datetime import datetime, timezone

from AlgorithmImports import *

from probe_common import ensure_window


# P3 - market-order fill timing and fill-slice semantics.
#
# Pre-registered assertions:
# A1: a market order submitted at the T-5 event (close-5min) is Filled in the
#     same submission slice or the immediately following slice; fill time is
#     logged against algo.time to pin which slice processed the fill.
# A2: same at T-2.
# A3: fill price is consistent with the minute bars around submission time
#     (within one bar of the last observed close); logged for manual check.
# A4: on_order_event fires with algo.time == event time (fill processed in
#     the slice whose clock equals the fill time).
# A5: orders round-trip (submission + fill events observed, quantity filled
#     equals submitted quantity for both the entry and any exit).
#
# Design: subscribe IWB minute (book ticker, deterministic fill data) and SPY
# minute (event anchor). Schedule before_market_close(SPY, 5) and (SPY, 2).
# At each event submit a 1-share market order in IWB, log submission context
# (algo.time, last IWB bar end/close). on_order_event logs full event detail.
# Positions are intentionally left open (tiny notional) - this is a mechanism
# probe, not a strategy; flat-equity advisories are expected noise.


def setup(algo):
    ensure_window(algo, 2025, 7, 1, 2025, 7, 8)
    algo.iwb = algo.add_equity("IWB", Resolution.MINUTE).symbol
    spy = algo.add_equity("SPY", Resolution.MINUTE).symbol
    algo._p3_last_iwb = None

    def _on_data(data):
        bars = data.bars
        if algo.iwb in bars:
            bar = bars[algo.iwb]
            algo._p3_last_iwb = (bar.end_time, bar.close)

    def _submit(tag):
        t = algo.time
        last = algo._p3_last_iwb
        algo.log(
            "PROBE P3_SUBMIT tag=%s t=%s utc=%s last_iwb=%s"
            % (tag, t.isoformat(), t.astimezone(timezone.utc).isoformat(), last)
        )
        algo.market_order(algo.iwb, 1, tag=tag)

    def _on_event(order_event):
        t = algo.time
        status = str(order_event.status)
        algo.log(
            "PROBE P3_ORDER id=%s status=%s sym=%s qty=%s fill_qty=%s "
            "fill_px=%s evt_time=%s algo_time=%s utc=%s"
            % (
                order_event.order_id,
                status,
                order_event.symbol,
                order_event.quantity,
                order_event.fill_quantity,
                order_event.fill_price,
                order_event.time,
                t,
                t.astimezone(timezone.utc).isoformat(),
            )
        )

    algo.schedule.on(
        algo.date_rules.every_day(spy),
        algo.time_rules.before_market_close(spy, 5),
        lambda: _submit("t5"),
    )
    algo.schedule.on(
        algo.date_rules.every_day(spy),
        algo.time_rules.before_market_close(spy, 2),
        lambda: _submit("t2"),
    )
    algo._order_hooks.append(_on_event)
    algo._data_hooks.append(_on_data)
    algo.log("PROBE P3_INIT iwb=%s spy=%s" % (algo.iwb, spy))
