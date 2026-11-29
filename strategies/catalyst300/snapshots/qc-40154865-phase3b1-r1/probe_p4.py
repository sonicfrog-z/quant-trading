from AlgorithmImports import *

from probe_common import ensure_window


# P4 (PRIMARY ACCEPTANCE) - event-level sequential execution:
# sell -> confirm fill -> recompute size from actual proceeds -> buy.
#
# v2 KEY FINDING (from failed v2 run 74a104ceb158f50091cec5a27ed808d6):
# in backtest the FILLED OrderEvent fires SYNCHRONOUSLY INSIDE the
# market_order() call (seed log shows P4_FILL before P4_BUY_SUB), so the
# pending action must be registered BEFORE submission.
#
# Pre-registered assertions:
# A1: every sell order is confirmed via on_order_event FILLED with fill px
#     and exact cash delta logged before any dependent buy is submitted.
# A2: each buy's quantity is computed AFTER the sell fill from ACTUAL
#     portfolio cash (inputs logged: cash, target px, computed qty).
# A3: after each rotation, cash residual is below one share + fee headroom;
#     the 1:2 rotation splits proceeds into two legs within 1 share each.
# A4: exactly 7 orders (1 seed + 3 sells + 3 buys) across the window; none
#     on the idle final day.
# A5: async variant (p4_async=1) produces identical sequencing and final
#     book (P7 showed async == sync in backtest; this asserts it at the
#     rotation level).
#
# Rotation ledger (T-5 events, all driven by schedule):
#   07-01 SEED      buy XLE  45% of equity
#   07-02 ROTATE11  XLE -> QQQ (all proceeds)
#   07-03 ROTATE21  QQQ -> XLE (all proceeds; early-close day 12:55)
#   07-07 ROTATE12  XLE -> QQQ + XLE 50/50
#   07-08 IDLE      no orders


def setup(algo):
    ensure_window(algo, 2025, 7, 1, 2025, 7, 8)
    algo.xle = algo.add_equity("XLE", Resolution.MINUTE).symbol
    algo.qqq = algo.add_equity("QQQ", Resolution.MINUTE).symbol
    spy = algo.add_equity("SPY", Resolution.MINUTE).symbol
    algo._p4_async = (algo.get_parameter("p4_async") or "0") == "1"
    algo._p4_last = {}
    algo._p4_pending = {}
    algo._p4_next_action = None

    def _on_data(data):
        for s in (algo.xle, algo.qqq):
            if s in data.bars:
                algo._p4_last[s] = data.bars[s].close

    def _buy(qty, sym, tag, split_note=""):
        if qty <= 0:
            algo.log("PROBE P4_BUY_SKIP tag=%s qty<=0" % tag)
            return
        kw = {"tag": tag}
        if algo._p4_async:
            kw["asynchronous"] = True
        algo.market_order(sym, qty, **kw)
        algo.log(
            "PROBE P4_BUY_SUB tag=%s sym=%s qty=%s px_last=%s cash=%s %s"
            % (tag, sym, qty, algo._p4_last.get(sym),
               algo.portfolio.cash, split_note))

    def _finish_sell(oe, action):
        qty = int(algo.portfolio.cash * 0.999
                  / algo._p4_last.get(action["buy"], oe.fill_price))
        algo.log(
            "PROBE P4_RECOMPUTE t=%s action=%s cash=%s buy=%s px_last=%s "
            "qty=%s" % (algo.time, action["tag"], algo.portfolio.cash,
                        action["buy"], algo._p4_last.get(action["buy"]),
                        qty))
        if action["kind"] == "all":
            _buy(qty, action["buy"], action["tag"])
        else:
            half_cash = algo.portfolio.cash * 0.5
            for t in (algo.qqq, algo.xle):
                q = int(half_cash * 0.999 / algo._p4_last.get(t, 0))
                _buy(q, t, action["tag"], split_note="half=%s" % half_cash)

    def _on_event(oe):
        if str(oe.status) == "FILLED":
            algo.log(
                "PROBE P4_FILL tag=%s id=%s sym=%s qty=%s fill_px=%s "
                "cash_after=%s algo_time=%s"
                % (oe.tag, oe.order_id, oe.symbol, oe.fill_quantity,
                   oe.fill_price, algo.portfolio.cash, algo.time))
            act = algo._p4_pending.pop(oe.order_id, None)
            if act is not None:
                _finish_sell(oe, act)

    def _on_event_map(oe):
        if (str(oe.status) == "FILLED"
                and oe.order_id not in algo._p4_pending
                and algo._p4_next_action is not None):
            algo._p4_pending[oe.order_id] = algo._p4_next_action
            algo._p4_next_action = None
        _on_event(oe)

    def _sell_all(sym, kind, tag, buy=None):
        q = int(algo.portfolio[sym].quantity)
        if q <= 0:
            algo.log("PROBE P4_SELL_SKIP tag=%s qty<=0" % tag)
            return
        # register the dependent action BEFORE submitting: the FILLED
        # event fires inside market_order() in backtest (v2 finding)
        algo._p4_next_action = {"kind": kind, "tag": tag, "buy": buy}
        kw = {"tag": tag}
        if algo._p4_async:
            kw["asynchronous"] = True
        algo.market_order(sym, -q, **kw)
        if algo._p4_next_action is not None:
            algo.log("PROBE P4_SELL_UNFILLED tag=%s (action kept pending)"
                     % tag)
        else:
            algo.log("PROBE P4_SELL_SUB tag=%s sym=%s qty=%s (filled "
                     "synchronously inside call)" % (tag, sym, q))

    def _seed():
        px = algo._p4_last.get(algo.xle)
        q = int(algo.portfolio.total_portfolio_value * 0.45 / px)
        _buy(q, algo.xle, "seed")

    def _plan():
        d = algo.time.strftime("%Y-%m-%d")
        if d == "2025-07-01":
            _seed()
        elif d == "2025-07-02":
            _sell_all(algo.xle, "all", "rot11", buy=algo.qqq)
        elif d == "2025-07-03":
            _sell_all(algo.qqq, "all", "rot21", buy=algo.xle)
        elif d == "2025-07-07":
            _sell_all(algo.xle, "split", "rot12")
        elif d == "2025-07-08":
            algo.log("PROBE P4_IDLE t=%s" % algo.time)

    algo.schedule.on(
        algo.date_rules.every_day(spy),
        algo.time_rules.before_market_close(spy, 5),
        _plan,
    )
    algo._order_hooks.append(_on_event_map)
    algo._data_hooks.append(_on_data)
    algo.log("PROBE P4_INIT async=%s xle=%s qqq=%s"
             % (algo._p4_async, algo.xle, algo.qqq))
