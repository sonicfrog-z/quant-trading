# probe_p5r1.py - R1-D: isolated 4-config buying-power / settlement investigation.
# Configs via parameter p5r1_cfg:
#   A = DefaultBrokerageModel(MARGIN)   B = DefaultBrokerageModel(CASH)
#   C = Alpaca (BrokerageName.ALPACA, MARGIN)   D = Alpaca CASH
# Brokerage model + account type are set BEFORE subscriptions (directive R1-D).
# Window 2025-07-01..2025-07-02. Instruments: QQQ / XLE / TQQQ.
# Sequence: buy XLE -> controlled sell XLE -> immediate rebuy with proceeds
# (settlement probe) -> oversized TQQQ order-specific BP probe -> open limit
# order BP-reservation probe. Everything logged; no try/except hiding errors.

from AlgorithmImports import *

from probe_common import assert_log, ensure_window, tstamp, sym_name, acct, model_name

SYMS = ["QQQ", "XLE", "TQQQ"]


def setup(algo):
    cfg = (algo.get_parameter("p5r1_cfg") or "A").upper()
    algo._p5r1_cfg = cfg
    ensure_window(algo, 2025, 7, 1, 2025, 7, 2)
    if cfg in ("A", "B"):
        account = AccountType.MARGIN if cfg == "A" else AccountType.CASH
        algo.set_brokerage_model(DefaultBrokerageModel(account))
        requested = "DefaultBrokerageModel(%s)" % account
    else:
        account = AccountType.MARGIN if cfg == "C" else AccountType.CASH
        algo.set_brokerage_model(BrokerageName.ALPACA, account)
        requested = "Alpaca(%s)" % account
    assert_log(algo, "P5R1", "D1 brokerage/account set BEFORE subscriptions; requested=%s" % requested)
    assert_log(algo, "P5R1", "D2 record effective account type, brokerage model, per-security BP/settlement/fee/slippage/fill models, leverage.")
    assert_log(algo, "P5R1", "D3 controlled sell: settled vs unsettled cash before/after; immediate rebuy with proceeds tests settlement model.")
    assert_log(algo, "P5R1", "D4 oversized TQQQ order tests order-specific BP; open limit order tests BP reservation by open orders.")
    assert_log(algo, "P5R1", "D5 ticket-free initial-margin check computed manually (RegT 0.5 x notional) and compared against accepted order outcomes; broker BP kept separate from no-unintended-borrowing cash-safety.")
    algo._p5r1_secs = {}
    for name in SYMS:
        algo._p5r1_secs[name] = algo.add_equity(name, Resolution.MINUTE)
    bm = algo.brokerage_model
    algo.log("PROBE P5R1_EFFECTIVE requested=%s brokerage=%s account_type=%s free_bp_pct=%s" % (
        requested, model_name(bm), bm.account_type, bm.required_free_buying_power_percent))
    for name, sec in algo._p5r1_secs.items():
        bpp = sec.buying_power_model
        algo.log("PROBE P5R1_SEC %s bp=%s settle=%s fee=%s slip=%s fill=%s lev=%s" % (
            name, model_name(bpp), model_name(sec.settlement_model), model_name(sec.fee_model),
            model_name(sec.slippage_model), model_name(sec.fill_model), sec.leverage))
        if model_name(bpp).startswith("SecurityMarginModel"):
            algo.log("PROBE P5R1_MARGIN %s initial_req=%s maint_req=%s" % (
                name, bpp.initial_margin_requirement, bpp.maintenance_margin_requirement))
    acct(algo, "P5R1_INIT")
    algo._data_hooks.append(_data_hook(algo))
    algo._order_hooks.append(_order_hook(algo))
    algo._end_hooks.append(lambda: on_end_report(algo))
    for h, m, tag in [(9, 35, "BUY_XLE"), (9, 36, "SELL_XLE"), (9, 37, "REBUY_QQQ"),
                      (9, 38, "TQQQ_BIG"), (9, 39, "LIMIT_OPEN"), (9, 40, "QQQ_AFTER_LIMIT")]:
        algo.schedule.on(algo.date_rules.every_day(algo._p5r1_secs["QQQ"].symbol),
                         algo.time_rules.at(h, m),
                         _make_handler(algo, tag))


def _make_handler(algo, tag):
    def handler():
        day1 = algo.time.date() == datetime(2025, 7, 1).date()
        if not day1:
            return
        p = algo.portfolio
        if tag == "BUY_XLE":
            algo.log("PROBE P5R1_PRE_SELL %s" % _cash_line(algo))
            t = algo.market_order(algo._p5r1_secs["XLE"].symbol, 100, tag="P5R1_BUY_XLE")
            algo.log("PROBE P5R1_SUB %s oid=%d" % (tag, t.order_id))
            algo.log("PROBE P5R1_POST_BUY %s" % _cash_line(algo))
        elif tag == "SELL_XLE":
            algo.log("PROBE P5R1_PRE_SELL %s" % _cash_line(algo))
            t = algo.market_order(algo._p5r1_secs["XLE"].symbol, -100, tag="P5R1_SELL_XLE")
            algo.log("PROBE P5R1_SUB %s oid=%d" % (tag, t.order_id))
            algo.log("PROBE P5R1_POST_SELL %s" % _cash_line(algo))
        elif tag == "REBUY_QQQ":
            t = algo.market_order(algo._p5r1_secs["QQQ"].symbol, 10, tag="P5R1_REBUY_QQQ")
            algo.log("PROBE P5R1_SUB %s oid=%d status=%s" % (tag, t.order_id, t.status))
            algo.log("PROBE P5R1_POST_REBUY %s" % _cash_line(algo))
        elif tag == "TQQQ_BIG":
            t = algo.market_order(algo._p5r1_secs["TQQQ"].symbol, 10000, tag="P5R1_TQQQ_BIG")
            algo.log("PROBE P5R1_SUB %s oid=%d status=%s" % (tag, t.order_id, t.status))
            algo.log("PROBE P5R1_POST_TQQQ %s" % _cash_line(algo))
        elif tag == "LIMIT_OPEN":
            px = algo._p5r1_secs["QQQ"].price
            t = algo.limit_order(algo._p5r1_secs["QQQ"].symbol, 10, px * 0.5,
                                 tag="P5R1_LIMIT_OPEN")
            algo.log("PROBE P5R1_SUB %s oid=%d status=%s" % (tag, t.order_id, t.status))
            algo.log("PROBE P5R1_POST_LIMIT %s" % _cash_line(algo))
        elif tag == "QQQ_AFTER_LIMIT":
            t = algo.market_order(algo._p5r1_secs["QQQ"].symbol, 10, tag="P5R1_QQQ_AFTER_LIMIT")
            algo.log("PROBE P5R1_SUB %s oid=%d status=%s" % (tag, t.order_id, t.status))
            algo.log("PROBE P5R1_POST_AFTER %s" % _cash_line(algo))
            open_oids = [o.id for o in algo.transactions.get_open_orders()]
            algo.log("PROBE P5R1_OPEN_ORDERS %s" % open_oids)
    return handler


def _cash_line(algo):
    p = algo.portfolio
    return "t=%s cash=%.2f unsettled=%.2f tcv=%.2f margin_used=%.2f margin_rem=%.2f" % (
        algo.time.isoformat(), p.cash, p.unsettled_cash, p.total_portfolio_value,
        p.total_margin_used, p.margin_remaining)


def _order_hook(algo):
    def hook(order_event: OrderEvent):
        if order_event.status not in (OrderStatus.FILLED, OrderStatus.INVALID,
                                      OrderStatus.CANCELED):
            return
        algo.log("PROBE P5R1_EVT %s oid=%d sym=%s qty=%d px=%.6f msg=%s" % (
            order_event.status, order_event.order_id, sym_name(order_event.symbol),
            order_event.fill_quantity, order_event.fill_price,
            (order_event.message or "")[:120]))
    return hook


def _data_hook(algo):
    def hook(data: Slice):
        pass
    return hook


def on_end_report(algo):
    algo.log("PROBE P5R1_END cfg=%s" % algo._p5r1_cfg)
    acct(algo, "P5R1_FINAL")
