from AlgorithmImports import *

from probe_common import assert_log, ensure_window, tstamp, sym_name

dtime = time  # time-of-day constructor (algorithm time is exchange tz)


# probe_p8r1.py - R1-F: execution-session guard layer.
#
# Builds on probe_p8 findings (8852a530, dcfb366d, 2a0689b8):
#   - MOC submissions inside the last 15.5 min are INVALID (LEAN rule).
#   - Fixed-time scheduled events FIRE after an early close (no market-hours
#     guard in LEAN scheduling) - the algorithm must self-guard.
#   - every_day(sec) events do not fire on full-holiday days (clock does not
#     advance without data).
#
# R1-F pre-registered assertions (F1-F7):
#   F1 holiday guard: attempts on full holiday 2024-06-19 never fire (clock);
#      guard would also block via is_market_open (defense in depth).
#   F2 market-closed guard: submission after early close 2024-07-03 13:00 is
#      BLOCKED by the guard (LEAN itself would silently convert to MOO).
#   F3 regular-deadline guard: market order after 15:40 ET deadline BLOCKED;
#      MOC after 15:44 ET deadline BLOCKED (LEAN would invalidate inside
#      15.5 min - guard is the earlier, explicit stop).
#   F4 stale-data guard: submission with last bar older than 5 min BLOCKED
#      (stale path demonstrated via injected stale timestamp, documented).
#   F5 unresolved-order guard: submission while an earlier order is open
#      BLOCKED.
#   F6 MOC spillover prevention: MOC submitted 12:39 on early-close day
#      (before 12:44:30 cutoff) fills AT the 13:00 early close; unresolved
#      limit orders are cancelled at the 15:47 reconciliation deadline, so
#      nothing persists past the session.
#   F7 deadlines separate: SUBMISSION deadline (guard, market 15:40 / MOC
#      15:44) vs RECONCILIATION deadline (15:47 cancel-all + verify) are
#      distinct checkpoints, both before session end; no market-to-MOO
#      conversion occurs for guarded orders.

_REG = {"market_sub": dtime(15, 40), "moc_sub": dtime(15, 44), "recon": dtime(15, 47)}
_EARLY = {"market_sub": dtime(12, 40), "moc_sub": dtime(12, 44), "recon": dtime(12, 47)}
_EARLY_DATE = datetime(2024, 7, 3).date()
_GATE = {datetime(2024, 6, 4).date(), datetime(2024, 6, 5).date(),
         datetime(2024, 7, 3).date(), datetime(2024, 7, 5).date()}


def setup(algo):
    ensure_window(algo, 2024, 6, 3, 2024, 7, 5)
    for msg in [
        "F1 holiday guard: no attempt fires on 2024-06-19 (full holiday); "
        "is_market_open is defense in depth.",
        "F2 market-closed guard: post-early-close submission (07-03 13:30) BLOCKED.",
        "F3 deadline guards: market after 15:40 BLOCKED; MOC after 15:44 BLOCKED.",
        "F4 stale-data guard: last bar > 5 min old BLOCKED (injected stale demo).",
        "F5 unresolved-order guard: submission with open order BLOCKED.",
        "F6 MOC 12:39 on early-close day fills AT 13:00; recon cancels NON-MOC "
        "unresolved only (accepted MOC tickets exempt - v4 finding: cancel-all "
        "recon destroyed the legitimate early-close MOC).",
        "F7 submission vs reconciliation deadlines separate (15:40/15:44 vs 15:47).",
    ]:
        assert_log(algo, "P8R1", msg)
    algo.qqq = algo.add_equity("QQQ", Resolution.MINUTE)
    algo._p8r1_last_bar = None
    algo._p8r1_stale_inject = False
    algo._p8r1_attempts = []
    algo._p8r1_blocked = {}
    algo._p8r1_allowed = 0
    algo._p8r1_hol_fires = 0
    algo._p8r1_fills = []
    algo._data_hooks.append(_data_hook(algo))
    algo._order_hooks.append(_order_hook(algo))
    algo._end_hooks.append(lambda: on_end_report(algo))

    def _att(kind):
        def handler():
            _guarded_submit(algo, kind)
        return handler

    def _limit_then_attempt():
        t = algo.limit_order(algo.qqq.symbol, 1, 1.00, tag="P8R1_LIM_UNRES")
        algo.log("PROBE P8R1_LIM_SUB t=%s oid=%s (far-below limit, stays open)" %
                 (tstamp(algo), t.order_id))
        _guarded_submit(algo, "market")

    def _recon():
        if algo.time.date() not in _GATE:
            return
        open_before = algo.transactions.get_open_orders()
        cancelled = []
        exempt = []
        for o in open_before:
            if str(o.type) == "MARKET_ON_CLOSE":
                exempt.append(o.id)
            else:
                algo.transactions.get_order_ticket(o.id).cancel()
                cancelled.append(o.id)
        algo.log("PROBE P8R1_RECON t=%s open_before=%d cancelled=%s moc_exempt=%s" %
                 (tstamp(algo), len(open_before), cancelled, exempt))

    # 06-04 timeline (regular day)
    algo.schedule.on(algo.date_rules.on("2024-06-04"), algo.time_rules.at(8, 0),
                     _bypass_moo(algo))
    algo.schedule.on(algo.date_rules.on("2024-06-04"), algo.time_rules.at(9, 32),
                     _att("market"))
    algo.schedule.on(algo.date_rules.on("2024-06-04"), algo.time_rules.at(15, 35),
                     _limit_then_attempt)
    algo.schedule.on(algo.date_rules.on("2024-06-04"), algo.time_rules.at(15, 41),
                     _att("market"))
    algo.schedule.on(algo.date_rules.on("2024-06-04"), algo.time_rules.at(15, 41),
                     _att("moc"))
    algo.schedule.on(algo.date_rules.on("2024-06-04"), algo.time_rules.at(15, 46),
                     _att("moc"))
    # 06-05 stale demo
    algo.schedule.on(algo.date_rules.on("2024-06-05"), algo.time_rules.at(9, 32),
                     _att("stale"))
    # 06-19 full holiday attempts (expect NO FIRE)
    algo.schedule.on(algo.date_rules.on("2024-06-19"), algo.time_rules.at(10, 0),
                     _hol(algo))
    algo.schedule.on(algo.date_rules.on("2024-06-19"), algo.time_rules.at(15, 0),
                     _hol(algo))
    # 07-03 early close
    algo.schedule.on(algo.date_rules.on("2024-07-03"), algo.time_rules.at(12, 39),
                     _att("moc"))
    algo.schedule.on(algo.date_rules.on("2024-07-03"), algo.time_rules.at(13, 30),
                     _att("market"))
    # 07-05 clean late-day market order (before deadline)
    algo.schedule.on(algo.date_rules.on("2024-07-05"), algo.time_rules.at(15, 30),
                     _att("market"))
    algo.schedule.on(algo.date_rules.every_day(algo.qqq.symbol),
                     algo.time_rules.at(15, 47), _recon)
    algo.schedule.on(algo.date_rules.every_day(algo.qqq.symbol),
                     algo.time_rules.at(12, 47), _recon)
    algo.log("PROBE P8R1_INIT deadlines_reg=%s early(%s)=%s moc_lean_buffer=15.5min" %
             (_REG, _EARLY_DATE, _EARLY))


def _bypass_moo(algo):
    def handler():
        # CONTROL: raw unguarded submission pre-open (documents the silent
        # market-to-MOO conversion the guard layer must prevent).
        t = algo.market_order(algo.qqq.symbol, 5, tag="P8R1_BYPASS_MOO")
        algo.log("PROBE P8R1_BYPASS t=%s oid=%s (unguarded pre-open market order)" %
                 (tstamp(algo), t.order_id))
    return handler


def _hol(algo):
    def handler():
        algo._p8r1_hol_fires += 1
        algo.log("PROBE P8R1_HOL_FIRE t=%s market_open=%s" %
                 (tstamp(algo), algo.is_market_open(algo.qqq.symbol)))
    return handler


def _deadlines(algo):
    return _EARLY if algo.time.date() == _EARLY_DATE else _REG


def _guarded_submit(algo, kind):
    reasons = []
    dl = _deadlines(algo)
    if not algo.is_market_open(algo.qqq.symbol):
        reasons.append("MARKET_CLOSED")
    sub_kind = "moc_sub" if kind == "moc" else "market_sub"
    if algo.time.time() > dl[sub_kind]:
        reasons.append("PAST_DEADLINE_%s" % sub_kind)
    last = algo._p8r1_last_bar
    stale_demo = kind == "stale"
    if stale_demo:
        algo.log("PROBE P8R1_STALE_INJECT t=%s real_last=%s" %
                 (tstamp(algo), last))
        last = algo.time - timedelta(minutes=30)
    if last is None or (algo.time - last) > timedelta(minutes=5):
        reasons.append("STALE_DATA")
    if algo.transactions.get_open_orders():
        reasons.append("OPEN_ORDER_UNRESOLVED")
    allowed = not reasons
    algo._p8r1_attempts.append((tstamp(algo), kind, allowed, ";".join(reasons)))
    for r in reasons:
        algo._p8r1_blocked[r] = algo._p8r1_blocked.get(r, 0) + 1
    if not allowed:
        algo.log("PROBE P8R1_BLOCK t=%s kind=%s reasons=%s" %
                 (tstamp(algo), kind, ";".join(reasons)))
        return
    algo._p8r1_allowed += 1
    if kind == "moc":
        t = algo.market_on_close_order(algo.qqq.symbol, 5, tag="P8R1_MOC_OK")
    else:
        t = algo.market_order(algo.qqq.symbol, 5, tag="P8R1_MKT_OK")
    algo.log("PROBE P8R1_ALLOW t=%s kind=%s oid=%s" % (tstamp(algo), kind, t.order_id))


def _data_hook(algo):
    def hook(data: Slice):
        for kvp in data.bars:
            if sym_name(kvp.key) == "QQQ" and kvp.value.volume > 0:
                algo._p8r1_last_bar = kvp.value.end_time
    return hook


def _order_hook(algo):
    def hook(order_event: OrderEvent):
        if str(order_event.status) not in ("FILLED", "INVALID", "CANCELED"):
            return
        o = algo.transactions.get_order_by_id(order_event.order_id)
        otype = str(o.type) if o is not None else "NA"
        algo._p8r1_fills.append((str(order_event.status), otype,
                                 order_event.fill_price))
        algo.log("PROBE P8R1_OEV t=%s status=%s type=%s px=%.6f qty=%s tag=%s" %
                 (tstamp(algo), order_event.status, otype,
                  order_event.fill_price, order_event.fill_quantity,
                  order_event.tag))
    return hook


def on_end_report(algo):
    bad_dates = [a[0] for a in algo._p8r1_attempts
                 if datetime.strptime(a[0][2:12], "%Y-%m-%d") == datetime(2024, 6, 19).date()]
    algo.log("PROBE P8R1_END attempts=%d allowed=%d blocked=%s hol_fires=%d "
             "hol_attempts=%d fills=%s" %
             (len(algo._p8r1_attempts), algo._p8r1_allowed,
              sorted(algo._p8r1_blocked.items()), algo._p8r1_hol_fires,
              len(bad_dates), algo._p8r1_fills))
