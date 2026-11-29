# probe_p4r1.py - R1-C: minimal QUEUE/DRAIN sequential-execution probe.
# Binding architecture (Phase 3A): register execution intent BEFORE submission ->
# submit -> capture early-arriving fill events -> correlate intent<->order id ->
# ENQUEUE from on_order_event -> drain from a SINGLE authoritative execution
# context -> submit subsequent orders ONLY from that context, never directly
# inside on_order_event.
# Cases: SEED (0 sells -> 2 buys), ROT_A (2 sells -> 1 buy), ROT_B (1:1, early
# close), ROT_C (1 sell -> 2 buys). IDLE day: no orders.
# Window 2025-07-01..2025-07-08.

from AlgorithmImports import *

from probe_common import assert_log, ensure_window, tstamp, sym_name, acct

BOOK = ["IWB", "XLE", "QQQ", "CAOS"]

# (date, hh, mm, intent_id, kind)  kind: SEED / ROT sells->buy plan name
SCHEDULE = [
    ("2025-07-01", 15, 55, "I1", "SEED"),
    ("2025-07-02", 15, 55, "I2", "ROT_A"),   # sell XLE + QQQ -> buy CAOS (2->1)
    ("2025-07-03", 12, 55, "I3", "ROT_B"),   # sell CAOS -> buy XLE (1:1, early close)
    ("2025-07-07", 15, 55, "I4", "ROT_C"),   # sell XLE -> buy QQQ + CAOS (1->2)
]


def setup(algo):
    ensure_window(algo, 2025, 7, 1, 2025, 7, 8)
    assert_log(algo, "P4R1", "Q1 intents are registered BEFORE submission and carry a unique id.")
    assert_log(algo, "P4R1", "Q2 early-arriving FILLED events (synchronous inside market_order) are captured and correlated intent<->order id.")
    assert_log(algo, "P4R1", "Q3 on_order_event ONLY enqueues actions; buys are submitted ONLY from the drain context (scheduled handler tail or on_data tail).")
    assert_log(algo, "P4R1", "Q4 buy quantities are recomputed from ACTUAL post-fee cash at drain time; residuals < 1 share + fees.")
    assert_log(algo, "P4R1", "Q5 covers 0->2 (SEED), 2->1 (ROT_A), 1:1 early-close (ROT_B), 1->2 (ROT_C); final reconciliation logs full holdings/cash.")
    algo._p4r1_secs = {}
    algo._p4r1_intents = {}
    algo._p4r1_pending = {}      # order_id -> intent_id (sells and buys)
    algo._p4r1_queue = []        # authoritative action queue
    algo._p4r1_buy_fills = {}
    algo._p4r1_sell_fills = {}
    algo._p4r1_recons = []
    algo._p4r1_submitting = None
    for name in BOOK:
        algo._p4r1_secs[name] = algo.add_equity(name, Resolution.MINUTE)
    algo._data_hooks.append(_data_hook(algo))
    algo._order_hooks.append(_order_hook(algo))
    algo._end_hooks.append(lambda: on_end_report(algo))
    for date_s, h, m, iid, kind in SCHEDULE:
        algo.schedule.on(
            algo.date_rules.on(date_s),
            algo.time_rules.at(h, m),
            _make_handler(algo, iid, kind))


def _intent(algo, iid, kind):
    intent = {"id": iid, "kind": kind, "sells": [], "buys": [], "state": "registered"}
    algo._p4r1_intents[iid] = intent
    return intent


def _make_handler(algo, iid, kind):
    def handler():
        algo.log("PROBE P4R1_HANDLER %s %s kind=%s" % (iid, tstamp(algo), kind))
        intent = _intent(algo, iid, kind)
        if kind == "SEED":
            intent["buys"] = [("XLE", 0.45), ("QQQ", 0.25)]
        elif kind == "ROT_A":
            intent["sells"] = ["XLE", "QQQ"]
            intent["buys"] = [("CAOS", 1.0)]
        elif kind == "ROT_B":
            intent["sells"] = ["CAOS"]
            intent["buys"] = [("XLE", 1.0)]
        elif kind == "ROT_C":
            intent["sells"] = ["XLE"]
            intent["buys"] = [("QQQ", 0.5), ("CAOS", 0.5)]
        algo.log("PROBE P4R1_INTENT %s kind=%s sells=%s buys=%s (registered BEFORE submission)" % (
            iid, kind, intent["sells"], intent["buys"]))
        intent["state"] = "submitting"
        for name in intent["sells"]:
            qty = algo.portfolio[algo._p4r1_secs[name].symbol].quantity
            if qty == 0:
                algo.log("PROBE P4R1_SELL_SKIP %s %s qty=0" % (iid, name))
                continue
            intent.setdefault("sell_oids", []).append(
                _submit_sell(algo, iid, name, qty))
        if not intent["sells"]:
            # pure-buy intent: enqueue immediately for the drain context
            algo._p4r1_queue.append({"intent": iid})
            algo.log("PROBE P4R1_ENQUEUE %s no_sells queue=%d" % (iid, len(algo._p4r1_queue)))
        elif intent.get("sells_filled", 0) == len(intent["sells"]):
            # SYNC path: all sells FILLED synchronously inside market_order
            # (proven P4-v2/P3R1-v3/P4R1-v1); enqueue from the submit context,
            # on_order_event is too late for the handler-tail drain.
            intent["enqueued"] = True
            algo._p4r1_queue.append({"intent": iid})
            algo.log("PROBE P4R1_ENQUEUE %s sync_all_sells_filled queue=%d" % (
                iid, len(algo._p4r1_queue)))
        _drain(algo, "handler_tail:" + iid)
    return handler


def _submit_sell(algo, iid, name, qty):
    sec = algo._p4r1_secs[name]
    # attribute the SYNCHRONOUS fill (fires inside market_order, before any
    # post-return mapping): hook falls back to _p4r1_submitting
    algo._p4r1_submitting = (iid, "sell")
    ticket = algo.market_order(sec.symbol, -abs(qty), tag="P4R1_%s_SELL_%s" % (iid, name))
    algo._p4r1_submitting = None
    oid = ticket.order_id
    algo._p4r1_pending[oid] = iid
    # fill already processed synchronously inside market_order (P4/P7 finding);
    # prove it by inspecting the queue size right after the submission call.
    algo.log("PROBE P4R1_SELL_SUB %s oid=%d %s qty=%d queue_after_submit=%d" % (
        iid, oid, name, qty, len(algo._p4r1_queue)))
    return oid


def _order_hook(algo):
    def hook(order_event: OrderEvent):
        if order_event.status != OrderStatus.FILLED:
            return
        oid = order_event.order_id
        iid = algo._p4r1_pending.get(oid)
        sym = sym_name(order_event.symbol)
        if iid is None and algo._p4r1_submitting is not None:
            # synchronous fill inside market_order: attribute via the
            # currently-submitting intent (fill_quantity sign gives the leg)
            iid, leg = algo._p4r1_submitting
            algo.log("PROBE P4R1_SYNCFILL %s leg=%s oid=%d sym=%s (event fired INSIDE market_order)"
                     % (iid, leg, oid, sym))
        if iid is None:
            algo.log("PROBE P4R1_UNMATCHED_FILL oid=%d sym=%s" % (oid, sym))
            return
        intent = algo._p4r1_intents[iid]
        is_sell = order_event.fill_quantity < 0 or oid in (intent.get("sell_oids") or [])
        if is_sell:
            algo._p4r1_sell_fills[oid] = (iid, sym, order_event.fill_quantity,
                                          order_event.fill_price, order_event.utc_time)
            algo.log("PROBE P4R1_EVTCAP %s SELL oid=%d sym=%s qty=%d px=%.6f (captured early)" % (
                iid, oid, sym, order_event.fill_quantity, order_event.fill_price))
            intent["sells_filled"] = intent.get("sells_filled", 0) + 1
            if (intent["sells_filled"] == len(intent["sells"])
                    and not intent.get("enqueued")):
                intent["enqueued"] = True
                algo._p4r1_queue.append({"intent": iid})
                algo.log("PROBE P4R1_ENQUEUE %s all_sells_filled queue=%d" % (
                    iid, len(algo._p4r1_queue)))
        else:
            algo._p4r1_buy_fills[oid] = (iid, sym, order_event.fill_quantity,
                                         order_event.fill_price, order_event.utc_time)
            algo.log("PROBE P4R1_EVTCAP %s BUY oid=%d sym=%s qty=%d px=%.6f" % (
                iid, oid, sym, order_event.fill_quantity, order_event.fill_price))
        algo.log("PROBE P4R1_CORR oid=%d intent=%s" % (oid, iid))
    return hook


def _data_hook(algo):
    def hook(data: Slice):
        if algo._p4r1_queue:
            _drain(algo, "on_data_tail")
    return hook


def _drain(algo, context):
    algo.log("PROBE P4R1_DRAIN_ENTER ctx=%s queue=%d %s" % (
        context, len(algo._p4r1_queue), tstamp(algo)))
    while algo._p4r1_queue:
        action = algo._p4r1_queue.pop(0)
        iid = action["intent"]
        intent = algo._p4r1_intents[iid]
        if intent["state"] in ("done", "draining"):
            continue
        intent["state"] = "draining"
        cash = algo.portfolio.cash
        algo.log("PROBE P4R1_RECON_IN %s ctx=%s cash_before=%.2f" % (iid, context, cash))
        remaining = cash
        for name, frac in intent["buys"]:
            sec = algo._p4r1_secs[name]
            px = sec.price
            target_notional = remaining * frac
            qty = int(target_notional / px)
            if qty <= 0:
                algo.log("PROBE P4R1_BUY_SKIP %s %s qty=0 target=%.2f px=%.6f" % (
                    iid, name, target_notional, px))
                continue
            algo._p4r1_submitting = (iid, "buy")
            ticket = algo.market_order(sec.symbol, qty, tag="P4R1_%s_BUY_%s" % (iid, name))
            algo._p4r1_submitting = None
            oid = ticket.order_id
            algo._p4r1_pending[oid] = iid
            algo.log("PROBE P4R1_BUY_SUB %s oid=%d %s qty=%d px_ref=%.6f target_notional=%.2f (submitted FROM DRAIN CONTEXT, not on_order_event)" % (
                iid, oid, name, qty, px, target_notional))
            remaining = algo.portfolio.cash
        intent["state"] = "done"


def on_end_report(algo):
    algo.log("PROBE P4R1_FINAL intents=%d sells=%d buys=%d" % (
        len(algo._p4r1_intents), len(algo._p4r1_sell_fills), len(algo._p4r1_buy_fills)))
    for iid, intent in algo._p4r1_intents.items():
        sells = intent.get("sell_oids") or []
        all_filled = all(oid in algo._p4r1_sell_fills for oid in sells)
        algo.log("PROBE P4R1_RECON %s kind=%s sells=%d sells_filled=%d all_filled=%s state=%s" % (
            iid, intent["kind"], len(sells), intent.get("sells_filled", 0),
            all_filled, intent["state"]))
    acct(algo, "P4R1_FINAL")
