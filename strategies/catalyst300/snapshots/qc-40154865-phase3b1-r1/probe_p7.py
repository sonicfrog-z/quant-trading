from AlgorithmImports import *

from probe_common import ensure_window


# P7 - synchronous vs asynchronous order submission.
#
# Pre-registered assertions:
# A1: sync market order (asynchronous=False, default) fills in the
#     submission slice (re-confirm P3).
# A2: async market order (asynchronous=True) does NOT fill in the
#     submission slice; the SUBMITTED event fires in-submission-slice and
#     the FILLED event fires in a LATER data slice.
# A3: async fill price equals the next slice's bar price (post-submission
#     bar), not the submission-minute bar.
# A4: both orders end fully filled with qty == submitted qty.
#
# Design: IWB minute. At T-5 submit 1 share sync (tag t5sync); at T-2
# submit 1 share async (tag t2async). Log every order event with the
# submission-neighborhood last-bar state. Window 2025-07-01..2025-07-08.
# 5 shares IWB left open by design (mechanism probe).


def setup(algo):
    ensure_window(algo, 2025, 7, 1, 2025, 7, 8)
    algo.iwb = algo.add_equity("IWB", Resolution.MINUTE).symbol
    spy = algo.add_equity("SPY", Resolution.MINUTE).symbol
    algo._p7_last = None

    def _on_data(data):
        if algo.iwb in data.bars:
            algo._p7_last = (data.bars[algo.iwb].end_time,
                             data.bars[algo.iwb].close)

    def _on_event(oe):
        algo.log(
            "PROBE P7_ORDER tag=%s id=%s status=%s qty=%s fill_qty=%s "
            "fill_px=%s algo_time=%s last=%s"
            % (oe.tag, oe.order_id, oe.status, oe.quantity,
               oe.fill_quantity, oe.fill_price, algo.time,
               algo._p7_last))

    def _submit_sync():
        algo.log(
            "PROBE P7_SUBMIT sync t=%s last=%s"
            % (algo.time, algo._p7_last))
        algo.market_order(algo.iwb, 1, tag="t5sync",
                          asynchronous=False)

    def _submit_async():
        algo.log(
            "PROBE P7_SUBMIT async t=%s last=%s"
            % (algo.time, algo._p7_last))
        algo.market_order(algo.iwb, 1, tag="t2async",
                          asynchronous=True)

    algo.schedule.on(
        algo.date_rules.every_day(spy),
        algo.time_rules.before_market_close(spy, 5),
        _submit_sync,
    )
    algo.schedule.on(
        algo.date_rules.every_day(spy),
        algo.time_rules.before_market_close(spy, 2),
        _submit_async,
    )
    algo._order_hooks.append(_on_event)
    algo._data_hooks.append(_on_data)
    algo.log("PROBE P7_INIT iwb=%s" % algo.iwb)
