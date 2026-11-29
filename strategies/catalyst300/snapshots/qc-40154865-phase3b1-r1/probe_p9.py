from AlgorithmImports import *

from probe_common import ensure_window


# P9 - cancellation semantics and end-of-run open-order behavior.
#
# Pre-registered assertions:
# A1: a limit order far below the market stays SUBMITTED across bars and
#     never fills.
# A2: ticket.cancel() yields a CancelPending event then CANCELED; after
#     cancellation no fills arrive and no fees are charged for it.
# A3: an order deliberately left open at backtest end triggers the
#     platform's UNRESOLVED_ORDER message (or equivalent) - record
#     verbatim whatever the platform emits.
# A4: portfolio unchanged by canceled order (no cash delta, no position).
#
# Ledger:
#   09:35 2025-07-01 submit p9_keep  (left open through end of run)
#   09:40 2025-07-01 submit p9_cancel
#   09:45 2025-07-01 cancel p9_cancel via stored ticket


def setup(algo):
    ensure_window(algo, 2025, 7, 1, 2025, 7, 2)
    xle = algo.add_equity("XLE", Resolution.MINUTE).symbol
    spy = algo.add_equity("SPY", Resolution.MINUTE).symbol
    algo._p9_last_xle = None
    algo._p9_cancel_ticket = None

    def _on_data(data):
        if xle in data.bars:
            algo._p9_last_xle = data.bars[xle].close

    def _on_event(oe):
        algo.log(
            "PROBE P9_ORDER t=%s status=%s tag=%s id=%s sym=%s qty=%s "
            "fill_px=%s" % (algo.time, oe.status, oe.tag, oe.order_id,
                            oe.symbol, oe.fill_quantity, oe.fill_price))

    def _submit_keep():
        px = algo._p9_last_xle
        algo.limit_order(xle, 1, round(px * 0.5, 2), tag="p9_keep")
        algo.log("PROBE P9_SUB_KEEP t=%s px_last=%s limit_px=%s "
                 "open_orders=%s"
                 % (algo.time, px, round(px * 0.5, 2),
                    len(algo.transactions.get_open_orders())))

    def _submit_cancel():
        px = algo._p9_last_xle
        algo._p9_cancel_ticket = algo.limit_order(
            xle, 1, round(px * 0.5, 2), tag="p9_cancel")
        algo.log("PROBE P9_SUB_CANCEL t=%s px_last=%s limit_px=%s "
                 "open_orders=%s"
                 % (algo.time, px, round(px * 0.5, 2),
                    len(algo.transactions.get_open_orders())))

    def _do_cancel():
        t = algo._p9_cancel_ticket
        if t is None:
            algo.log("PROBE P9_CANCEL_SKIP no ticket")
            return
        t.cancel()
        algo.log("PROBE P9_CANCEL_CALLED t=%s ticket_status=%s "
                 "open_orders=%s"
                 % (algo.time, t.status,
                    len(algo.transactions.get_open_orders())))

    def _plan():
        d = algo.time.strftime("%Y-%m-%d")
        hm = algo.time.strftime("%H:%M")
        if d == "2025-07-01":
            if hm == "09:35":
                _submit_keep()
            elif hm == "09:40":
                _submit_cancel()
            elif hm == "09:45":
                _do_cancel()

    algo.schedule.on(algo.date_rules.every_day(spy),
                     algo.time_rules.at(9, 35), _plan)
    algo.schedule.on(algo.date_rules.every_day(spy),
                     algo.time_rules.at(9, 40), _plan)
    algo.schedule.on(algo.date_rules.every_day(spy),
                     algo.time_rules.at(9, 45), _plan)
    algo._order_hooks.append(_on_event)
    algo._data_hooks.append(_on_data)
    algo.log("PROBE P9_INIT xle=%s" % xle)
