from AlgorithmImports import *

from probe_common import ensure_window


# P5 - brokerage / buying-power / settlement semantics.
#
# Pre-registered assertions:
# A1: run config is logged: brokerage model, account type, TQQQ fee/settlement/
#     buying-power model names (str() of each), plus initial cash book state.
# A2: portfolio.has_sufficient_buying_power_for_order([MarketOrder]) returns a
#     verdict for a ~$150k notional TQQQ order at the T-5 event, with reason;
#     logged BEFORE any real order. Margin account: sufficient; cash account:
#     insufficient when notional exceeds cash.
# A3: a real 1-share TQQQ market order at T-5 fills same-slice; after-fill
#     cash / unsettled_cash / margin_used / margin_remaining are logged.
# A4: settlement state is observable across days (unsettled cash at the next
#     day's T-5 reflects the prior day's fill under the account's model).
#
# Variants (run parameters): p5_model = default | alpaca; p5_acct = margin | cash.
# One run = one configuration. Flat-equity/margin advisories are expected noise.


def setup(algo):
    ensure_window(algo, 2025, 7, 1, 2025, 7, 8)
    model = (algo.get_parameter("p5_model") or "default").lower()
    acct = (algo.get_parameter("p5_acct") or "margin").lower()
    if model == "alpaca":
        at = AccountType.MARGIN if acct == "margin" else AccountType.CASH
        algo.set_brokerage_model(BrokerageName.ALPACA, at)

    algo.tqqq = algo.add_equity("TQQQ", Resolution.MINUTE).symbol
    spy = algo.add_equity("SPY", Resolution.MINUTE).symbol
    algo._p5_last = None

    sec = algo.securities[algo.tqqq]
    algo.log(
        "PROBE P5_CFG model=%s acct=%s fee=%s settle=%s bp=%s tqqq_quoteCurrency=%s"
        % (model, acct, sec.fee_model, sec.settlement_model,
           sec.buying_power_model, sec.quote_currency.symbol)
    )
    algo.log(
        "PROBE P5_CASH0 cash=%s unsettled=%s tpv=%s margin_used=%s margin_remaining=%s"
        % (algo.portfolio.cash, algo.portfolio.unsettled_cash,
           algo.portfolio.total_portfolio_value,
           algo.portfolio.total_margin_used,
           algo.portfolio.margin_remaining)
    )

    def _on_data(data):
        if algo.tqqq in data.bars:
            algo._p5_last = data.bars[algo.tqqq].close

    def _state(tag):
        p = algo.portfolio
        algo.log(
            "PROBE P5_STATE tag=%s t=%s cash=%s unsettled=%s tpv=%s "
            "margin_used=%s margin_remaining=%s last=%s"
            % (tag, algo.time, p.cash, p.unsettled_cash,
               p.total_portfolio_value, p.total_margin_used,
               p.margin_remaining, algo._p5_last)
        )

    def _preclose():
        _state("pre")
        if algo._p5_last is None:
            return
        big_qty = int(150000.0 / algo._p5_last)
        big = MarketOrder(algo.tqqq, big_qty, algo.utc_time)
        conv = IdentityCurrencyConverter(algo.account_currency)
        im = sec.buying_power_model.get_initial_margin_required_for_order(
            InitialMarginRequiredForOrderParameters(conv, sec, big))
        headroom = algo.portfolio.margin_remaining
        verdict = "SUFFICIENT" if im.value <= headroom else "INSUFFICIENT"
        algo.log(
            "PROBE P5_BP t=%s big_qty=%s notional~%.2f initial_margin=%.2f "
            "margin_remaining=%.2f verdict=%s"
            % (algo.time, big_qty, big_qty * algo._p5_last, im.value,
               headroom, verdict)
        )
        algo.market_order(algo.tqqq, 1, tag="t5")

    def _on_event(oe):
        if str(oe.status) == "FILLED":
            _state("fill id=%s px=%s" % (oe.order_id, oe.fill_price))

    algo.schedule.on(
        algo.date_rules.every_day(spy),
        algo.time_rules.before_market_close(spy, 5),
        _preclose,
    )
    algo._order_hooks.append(_on_event)
    algo._data_hooks.append(_on_data)
    algo.log("PROBE P5_INIT tqqq=%s" % algo.tqqq)
