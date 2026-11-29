# probe_p3r1.py - R1-B closure probe: P1/P2/P3 residual evidence.
# Covers: (1) T-5/T-2 market-order fill prices vs OFFICIAL session close in signed and
# absolute bps; (2) OnData -> scheduled-event ordering within one slice; (3) cached
# execution price / fill-forward status at event time + deterministic stale-data rule;
# (4) effective subscription configs and fill/fee/slippage/settlement/BP models.
# Window 2025-07-01..2025-07-08 (regular + 07-03 early close 13:00).

from AlgorithmImports import *

from probe_common import assert_log, ensure_window, tstamp, sym_name, session_close, model_name


EVENTS = [
    ("2025-07-01", 15, 55, "T5_BUY_QQQ", "QQQ", +10),
    ("2025-07-01", 15, 58, "T2_BUY_XLE", "XLE", +100),
    ("2025-07-02", 15, 55, "T5_SELL_QQQ", "QQQ", -10),
    ("2025-07-02", 15, 58, "T2_SELL_XLE", "XLE", -100),
    ("2025-07-03", 12, 55, "T5_BUY_QQQ_EC", "QQQ", +5),
    ("2025-07-03", 12, 58, "T2_SELL_QQQ_EC", "QQQ", -5),
    ("2025-07-07", 15, 55, "T5_BUY_XLE", "XLE", +50),
    ("2025-07-07", 15, 58, "T2_SELL_XLE", "XLE", -50),
]
BOOK = ["IWB", "QQQ", "XLE", "CAOS", "TQQQ"]


def setup(algo):
    ensure_window(algo, 2025, 7, 1, 2025, 7, 8)
    assert_log(algo, "P3R1", "D1 fill-vs-close bps: |fill_px - official_session_close| of the SAME session, signed = (fill/close - 1) * 1e4, grouped by T5/T2.")
    assert_log(algo, "P3R1", "D2 ordering: within the event slice, on_data handler must fire BEFORE the scheduled-event handler (log line order).")
    assert_log(algo, "P3R1", "D3 stale-data rule: a price is USABLE at event time T iff bar.end_time <= T AND bar.volume > 0 AND last completed bar reaches the previous session close; else REJECT (fill-forward/no-trade/look-ahead guard).")
    assert_log(algo, "P3R1", "D4 configs: log per-symbol subscription config + fill/fee/slippage/settlement/BP models + leverage.")
    algo._p3r1_secs = {}
    algo._p3r1_last_min = {}
    algo._p3r1_official = {}
    algo._p3r1_official_logged = set()
    algo._p3r1_fills = []
    algo._p3r1_pending = {}
    algo._p3r1_event_times = set()
    for name in BOOK:
        sec = algo.add_equity(name, Resolution.MINUTE)
        algo._p3r1_secs[name] = sec
    for name, sec in algo._p3r1_secs.items():
        for cfg in sec.subscriptions:
            algo.log("PROBE P3R1_CFG %s res=%s fill_fwd=%s ext=%s norm=%s tzone=%s" % (
                name, cfg.resolution, cfg.fill_data_forward, cfg.extended_market_hours,
                cfg.data_normalization_mode, cfg.exchange_time_zone))
        algo.log("PROBE P3R1_MODELS %s fill=%s fee=%s slip=%s settle=%s bp=%s lev=%s" % (
            name, model_name(sec.fill_model), model_name(sec.fee_model),
            model_name(sec.slippage_model), model_name(sec.settlement_model),
            model_name(sec.buying_power_model), sec.leverage))

    algo._data_hooks.append(_data_hook(algo))
    algo._order_hooks.append(_order_hook(algo))
    algo._end_hooks.append(lambda: on_end_report(algo))

    for date_s, h, m, tag, name, qty in EVENTS:
        d = datetime.strptime(date_s, "%Y-%m-%d")
        algo._p3r1_event_times.add(d + timedelta(hours=h, minutes=m))
        algo.schedule.on(
            algo.date_rules.on(date_s),
            algo.time_rules.at(h, m),
            _make_handler(algo, tag, name, qty))


def _make_handler(algo, tag, name, qty):
    def handler():
        now = algo.time
        algo.log("PROBE P3R1_SEV %s %s" % (tag, tstamp(algo)))
        # stale-data / fill-forward status of cached execution price
        sec = algo._p3r1_secs[name]
        last = algo._p3r1_last_min.get(name)
        if last is not None:
            end_t, close, vol = last
            usable = (end_t <= now) and (vol > 0)
            algo.log("PROBE P3R1_FRESH %s sym=%s last_end=%s vol=%d cached_px=%.6f usable=%s" % (
                tag, name, end_t.isoformat(), vol, sec.price, usable))
        else:
            algo.log("PROBE P3R1_FRESH %s sym=%s NO_BAR_YET usable=%s" % (tag, name, False))
        # pre-register intent: FILLED fires synchronously inside market_order
        # (P4-v2 finding), so the hook records fills into a per-symbol FIFO and
        # the handler claims them by oid right after the submission returns.
        ticket = algo.market_order(sec.symbol, qty, tag="P3R1_" + tag)
        oid = ticket.order_id
        algo._p3r1_pending[oid] = (tag, name, qty)
    return handler


def _data_hook(algo):
    def hook(data: Slice):
        if algo.time in algo._p3r1_event_times:
            algo.log("PROBE P3R1_ONDATA %s" % tstamp(algo))
        for kvp in data.bars:
            bar = kvp.value
            name = sym_name(kvp.key)
            sec = algo._p3r1_secs.get(name)
            if sec is None:
                continue
            algo._p3r1_last_min[name] = (bar.end_time, bar.close, bar.volume)
            close_t = session_close(sec, bar.end_time - timedelta(minutes=1))
            if bar.end_time == close_t and bar.volume > 0:
                key = (name, bar.end_time.date())
                if key not in algo._p3r1_official:
                    algo._p3r1_official[key] = bar.close
                    algo.log("PROBE P3R1_OFFICIAL %s %s close=%.6f end=%s vol=%d" % (
                        name, bar.end_time.date(), bar.close, bar.end_time.isoformat(), bar.volume))
    return hook


def _order_hook(algo):
    def hook(order_event: OrderEvent):
        if order_event.status != OrderStatus.FILLED:
            return
        sym = sym_name(order_event.symbol)
        # fill may arrive BEFORE the handler maps oid->tag (synchronous inside
        # market_order); tag resolution is deferred to on_end via _p3r1_pending
        algo._p3r1_fills.append(("PENDING", sym, order_event.fill_price,
                                 order_event.utc_time, order_event.order_id))
        algo.log("PROBE P3R1_FILL oid=%d sym=%s qty=%d px=%.6f t=%s" % (
            order_event.order_id, sym, order_event.fill_quantity,
            order_event.fill_price, order_event.utc_time.isoformat()))
    return hook


def on_end_report(algo):
    total_signed = {"T5": [], "T2": []}
    for _, name, fill_px, t, oid in algo._p3r1_fills:
        meta = algo._p3r1_pending.get(oid)
        tag = meta[0] if meta else "UNMAPPED"
        key = (name, t.date())
        close = algo._p3r1_official.get(key)
        if close is None:
            algo.log("PROBE P3R1_DELTA %s %s MISSING_OFFICIAL_CLOSE" % (tag, name))
            continue
        signed_bps = (fill_px / close - 1.0) * 1e4
        bucket = "T5" if tag.startswith("T5") else "T2"
        total_signed[bucket].append(signed_bps)
        algo.log("PROBE P3R1_DELTA %s %s fill=%.6f close=%.6f signed_bps=%.2f abs_bps=%.2f" % (
            tag, name, fill_px, close, signed_bps, abs(signed_bps)))
    for bucket, vals in total_signed.items():
        if not vals:
            algo.log("PROBE P3R1_SUM %s n=0" % bucket)
            continue
        mean_signed = sum(vals) / len(vals)
        mean_abs = sum(abs(v) for v in vals) / len(vals)
        algo.log("PROBE P3R1_SUM %s n=%d mean_signed_bps=%.2f mean_abs_bps=%.2f" % (
            bucket, len(vals), mean_signed, mean_abs))
    algo.log("PROBE P3R1_END orders=%d fills=%d" % (
        len(algo._p3r1_pending), len(algo._p3r1_fills)))
