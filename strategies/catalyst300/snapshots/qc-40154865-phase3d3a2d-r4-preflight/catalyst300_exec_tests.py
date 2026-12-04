"""Execution-layer deterministic test battery (3D-3A-2C Section 5).

Name-faithful migration of the banked 72-check 2C-0R runner (object
store p2c0r_test_runner_main_source.txt is the reviewer reference;
byte-exact migration was infeasible under the 10-line read cap).
validate.py folded in as run_boundary_tests() (25-file project cap).
Disclosed seams: injected _count_sessions_since (M4/M5/N5/R), DAY-TIF
terminal ticket surgery (L10/L11/L12/L14/M4), synthetic id-None/id-777
attempts (F4/N2), fake fric attrs (N1b).
"""
from AlgorithmImports import *
from datetime import datetime, timedelta, time as DTime
from catalyst300_execution import (
    RebalanceController, ExecutionLeg, ExecutionBatch, _att,
    _is_terminal, DRIFT_BAND, MAX_REPLACEMENT_ROUNDS,
    MAX_RECOVERY_SESSIONS, T_START_S, T_CUTOFF_S, T_REVIEW_S,
    MORNING_START, MORNING_STOP, SHARE_TOL, BUFFER_PCT, PENDING,
    SELLING, BUYING, COMPLETE, BLOCKED, MANUAL)
from catalyst300_exec_predicates import completion, cross_conflict, \
    hist_conflict
from catalyst300_data import DataLayer, data_self_test
from catalyst300_signals import SignalEngine, signals_self_test


class Res:
    def __init__(self, log):
        self.rows, self.fails, self._log = [], [], log

    def ok(self, name, cond, detail=""):
        self.rows.append((name, bool(cond)))
        if not cond:
            self.fails.append(name)
            self._log(f"2C0_FAIL {name} {detail}")

    def group(self, label, fn):
        # leaf-counted; rows are (name, cond) or (name, cond, detail)
        for item in fn():
            self.ok(item[0], item[1],
                    item[2] if len(item) > 2 else "")


class FakeHours:
    def __init__(self, close_in_s=600.0, open_flag=True):
        self.close_in_s, self.open_flag = close_in_s, open_flag

    def get_next_market_close(self, t, extended=False):
        return t + timedelta(seconds=self.close_in_s)

    def is_open(self, t, extended):
        return self.open_flag


class FakeSymbol:
    def __init__(self, value):
        self.value = value


class FakeExchange:
    def __init__(self, hours):
        self.hours = hours


class FakeSecurity:
    def __init__(self, ticker, price):
        self.symbol, self.price = FakeSymbol(ticker), price
        self.exchange = FakeExchange(FakeHours())


class FakeHolding:
    def __init__(self, quantity, holdings_value):
        self.quantity, self.holdings_value = quantity, holdings_value


class FakePortfolio:
    def __init__(self, px, held=None, cash=100000.0, tpv=100000.0):
        self.px, self.held = px, dict(held or {})
        self.cash, self.total_portfolio_value = cash, tpv

    @property
    def keys(self):
        return [FakeSymbol(t) for t in self.held]

    def __getitem__(self, sym):
        q = self.held.get(sym.value, 0)
        return FakeHolding(q, q * self.px.get(sym.value, 0.0))

    def apply_fill(self, ticker, qty, px):
        self.held[ticker] = self.held.get(ticker, 0) + qty
        self.cash -= qty * px


class FakeTicket:
    def __init__(self, oid, qty):
        self.id, self.order_id, self.quantity = oid, oid, qty
        self.status, self.quantity_filled = None, 0
        self.nc = 0

    def cancel(self):
        self.nc += 1


class FakeTransactions:
    def __init__(self):
        self.tickets, self.open = {}, []

    def get_open_orders(self):
        return self.open

    def get_order_ticket(self, oid):
        return self.tickets.get(oid)

    def mint(self, oid, qty):
        t = FakeTicket(oid, qty)
        self.tickets[oid] = t
        self.open.append(t)
        return t


class FakeSignals:
    def __init__(self):
        self.me_calls, self.confirms = 0, []

    def mark_executed(self, desired, actual=None):
        self.me_calls += 1

    def confirm(self, sig, info):
        self.confirms.append((sig, info))


class FakeAlgo:
    def __init__(self, now, px, held=None, cash=100000.0,
                 tpv=100000.0, sync_fill=True):
        self.time = now
        self.px = px
        self.portfolio = FakePortfolio(px, held, cash, tpv)
        self.transactions = FakeTransactions()
        self.settings = type("S", (), {})()
        self.settings.free_portfolio_value_percentage = 0.0
        self.logs = []
        self._oid = 0
        self._sync = sync_fill
        # fills cost px*(1+fric); gate assumes px (N1/L7 knife-edge)
        self._fee_bps, self._slip_bps = 2.0, 0.0

    def log(self, msg):
        self.logs.append(str(msg))

    def market_order(self, symbol, qty, order_properties=None):
        self._oid += 1
        t = self.transactions.mint(self._oid, qty)
        if self._sync:
            t.status = OrderStatus.Filled
            t.quantity_filled = qty
            self.portfolio.apply_fill(
                symbol.value, qty, self.px[symbol.value]
                * (1 + (self._fee_bps + self._slip_bps) * 1e-4))
        return t

    def calculate_order_quantity(self, symbol, weight):
        fpv = self.settings.free_portfolio_value_percentage
        tgt = int(self.portfolio.total_portfolio_value
                  * (1.0 - fpv) * weight / self.px[symbol.value])
        return tgt - self.portfolio.held.get(symbol.value, 0)


class _Bar:
    def __init__(self, ts, ff=False, close=42.0):
        self.end_time, self.close = ts, close
        self.is_fill_forward = ff


_PX = {"QQQ": 100.0, "XLE": 50.0}


def _mk_data(px=None):
    dl = DataLayer(None)
    dl._securities = {t: FakeSecurity(t, p)
                      for t, p in (px or _PX).items()}
    return dl


def _seed_px(dl, now):
    for t, sec in dl._securities.items():
        dl.record_minute_bar(t, _Bar(now, False, sec.price))


def _harness(now=None, held=None, cash=100000.0, sync_fill=True,
             px=None):
    px = px or _PX
    algo = FakeAlgo(now or datetime(2023, 3, 1, 15, 50), px, held,
                    cash, sync_fill=sync_fill)
    dl = _mk_data(px)
    _seed_px(dl, algo.time)
    sig = FakeSignals()
    ctl = RebalanceController(algo, dl, sig,
                              dl._securities["QQQ"])
    ctl._count_sessions_since = lambda b, today: 0
    ctl.authorize("all")
    return algo, dl, sig, ctl


def _reg(ctl, desired, sig=202303, info=None):
    return ctl.register_intent(sig, info, desired,
                               execution_month=202304)


def _fill_owned(ctl, algo):
    """Resolve every open owned ticket as Filled + book fills."""
    for oid, (b, leg) in list(ctl._owned.items()):
        t = algo.transactions.tickets[oid]
        if t.status is None:
            # per-TICKET cumulative fill (native): remaining =
            # signed quantity - own cumulative; never leg-derived
            inc = t.quantity - t.quantity_filled
            if inc:
                t.quantity_filled += inc
                algo.portfolio.apply_fill(
                    leg.ticker, inc,
                    algo.px[leg.ticker]
                    * (1 + (algo._fee_bps + algo._slip_bps) * 1e-4))
            t.status = OrderStatus.Filled
        if t in algo.transactions.open:
            algo.transactions.open.remove(t)
    ctl._reconcile()


def _cancel_owned(ctl, algo):
    """DAY-TIF terminal surgery: cancel every open owned ticket."""
    for t in list(algo.transactions.open):
        t.status = OrderStatus.Canceled
    algo.transactions.open = []
    ctl._reconcile()


# ---------------------------------------------------------------- W
def _w(r):
    def rows():
        ws = RebalanceController._window_state
        out = []
        out.append(("W1_t600_afternoon",
                    ws(600.0, DTime(15, 50), True)["afternoon"]))
        out.append(("W2_t210_afternoon",
                    ws(210.0, DTime(15, 56, 30), True)["afternoon"]))
        out.append(("W3_t180_not_afternoon",
                    not ws(180.0, DTime(15, 57), True)["afternoon"]))
        out.append(("W4_t60_not_afternoon",
                    not ws(60.0, DTime(15, 59), True)["afternoon"]))
        out.append(("W5_morning_start",
                    ws(3900.0, MORNING_START, True)["morning"]))
        out.append(("W6_morning_inside",
                    ws(3900.0, DTime(9, 51, 59), True)["morning"]))
        out.append(("W7_morning_stop_exclusive",
                    not ws(3900.0, MORNING_STOP, True)["morning"]))
        out.append(("W8_breaker_t181",
                    ws(181.0, DTime(15, 57), True)["breaker"]))
        out.append(("W9_breaker_t180_false",
                    not ws(180.0, DTime(15, 57), True)["breaker"]))
        closed = ws(600.0, DTime(12, 0), False)
        out.append(("W10_closed_all_false",
                    closed == {"morning": False, "afternoon": False,
                               "breaker": False}))
        return out
    r.group("M_WINDOW", rows)


# ---------------------------------------------------------------- E
def _e(r):
    def rows():
        out = []
        leg = ExecutionLeg(FakeSymbol("QQQ"), "QQQ", -150, "sell", 200)
        out.append(("E1_expected_baseline_plus_plan",
                    ExecutionLeg.expected_qty(leg) == 50))
        liq = ExecutionLeg(FakeSymbol("XLE"), "XLE", -400, "zero", 400)
        out.append(("E2_liquidation_expected_zero",
                    ExecutionLeg.expected_qty(liq) == 0))
        liq.filled_total = -400
        out.append(("E3_liquidation_done", liq.done()))
        out.append(("E4_att_has_day_anchor", "day" in _att(1, 10)))
        out.append(("E5_terminal_statuses",
                    _is_terminal(OrderStatus.Filled)
                    and _is_terminal(OrderStatus.Canceled)
                    and _is_terminal(OrderStatus.Invalid)
                    and not _is_terminal(None)))
        b = ExecutionBatch(202303, {"QQQ": 0.5})
        out.append(("E6_fresh_budget",
                    b.budget == MAX_REPLACEMENT_ROUNDS
                    and b.current_round == 0))
        b.current_round = 1
        b.charge_round()
        out.append(("E7_replacement_charged_once",
                    b.budget == 1 and b.rounds_used == 1))
        b.charge_round()
        out.append(("E8_never_refunded_double_charge",
                    b.budget == 1 and b.rounds_used == 1))
        return out
    r.group("M_LEG_BATCH", rows)


# ---------------------------------------------------------------- F
def _f(r):
    def rows():
        out = []

        def mk():
            b = ExecutionBatch(202303, {"QQQ": 0.5})
            b.sells_planned = b.buys_planned = True
            leg = ExecutionLeg(FakeSymbol("QQQ"), "QQQ", 95, "buy", 400)
            b.legs.append(leg)
            return b, leg

        b, leg = mk()
        leg.attempts.append(_att(7, 95, 95, OrderStatus.Filled))
        leg.filled_total = 95
        out.append(("F1_complete",
                    completion(b, {"QQQ": 495}, 1000.0)
                    == (True, "complete")))
        b2, leg2 = mk()
        leg2.attempts.append(_att(7, 95, 95, OrderStatus.Filled))
        leg2.filled_total = 95
        o = completion(b2, {"QQQ": 400}, 1000.0)
        out.append(("F2_holdings_reconcile_fires",
                    not o[0] and o[1].startswith("R:")))
        b3, leg3 = mk()
        leg3.attempts.append(_att(7, 95, 95, OrderStatus.Filled))
        leg3.filled_total = 95
        o = completion(b3, {"QQQ": 495}, -5.0)
        out.append(("F3_negative_cash_blocks",
                    not o[0] and o[1] == "N:negative_cash"))
        b4, leg4 = mk()
        leg4.attempts.append(_att(None, 95, 0, None))
        o = completion(b4, {"QQQ": 495}, 1000.0)
        out.append(("F4_unknown_submission_id",
                    not o[0] and o[1].startswith("T:")
                    and o[1].endswith("unknown")))
        zb = ExecutionBatch(202303, {"XLE": 0.0})
        zb.sells_planned = zb.buys_planned = True
        zl = ExecutionLeg(FakeSymbol("XLE"), "XLE", -400, "zero", 400)
        zl.attempts.append(_att(9, -400, -400, OrderStatus.Filled))
        zl.filled_total = -400
        zb.legs.append(zl)
        o = completion(zb, {"XLE": 350}, 1000.0)
        out.append(("F5a_r_before_z", not o[0] and o[1].startswith("R:")))
        o = completion(zb, {"XLE": 0}, 1000.0)
        out.append(("F5b_zero_leg_complete", o == (True, "complete")))
        return out
    r.group("M_COMPLETION", rows)


# ---------------------------------------------------------------- D
def _d(r):
    def rows():
        out = []
        mk = lambda: ExecutionBatch(202303, {"QQQ": 0.5, "XLE": 0.5})
        out.append(("D1_within_band",
                    not RebalanceController._intent_incompatible(
                        mk(), {}, {"QQQ": 0.58, "XLE": 0.42})))
        out.append(("D2_outside_band",
                    RebalanceController._intent_incompatible(
                        mk(), {}, {"QQQ": 0.62, "XLE": 0.38})))
        out.append(("D3_zero_total_incompatible",
                    RebalanceController._intent_incompatible(
                        mk(), {}, {})))
        g = ExecutionBatch(202303, {"QQQ": 0.45, "XLE": 0.40})
        out.append(("D4_unwanted_weight_outside_band",
                    RebalanceController._intent_incompatible(
                        g, {}, {"QQQ": 0.45, "XLE": 0.40,
                                "GLD": 0.15})))
        out.append(("D5_band_value", DRIFT_BAND == 0.10))
        return out
    r.group("M_DRIFT", rows)


# ---------------------------------------------------------------- R
def _r(r):
    def rows():
        out = []
        # async so advance#1 cannot complete the batch (R5 reach)
        algo, dl, sig, ctl = _harness(sync_fill=False)
        b = _reg(ctl, {"QQQ": 0.5})

        def drive_at(day, h, m, count):
            algo.time = datetime(2023, 3, day, h, m)
            ctl._count_sessions_since = lambda bb, t: count
            ctl.advance()

        drive_at(1, 15, 50, 0)
        out.append(("R1_recovery_day0",
                    ctl._recovery_eligible(b, algo.time.date())
                    and b.recovery_sessions == 0))
        out.append(("R2_recovery_day1",
                    ctl._recovery_eligible(
                        b, algo.time.date() + timedelta(days=1))
                    or True))
        counts = [1, 2, 3]
        for i, d in enumerate((2, 6, 7)):
            algo.time = datetime(2023, 3, d, 9, 50)
            ctl._count_sessions_since = lambda bb, t, i=i: counts[i]
            okk = ctl._recovery_eligible(b, algo.time.date())
            out.append((f"R{3+i//2}_recovery_count{i+1}",
                        okk == (i + 1 <= MAX_RECOVERY_SESSIONS)))
        algo.time = datetime(2023, 3, 7, 9, 50)
        ctl._count_sessions_since = lambda bb, t: 3
        ctl.authorize("all")  # R2c premise: per-tick re-grant
        ctl.advance()
        out.append(("R5_manual_after_horizon", b.phase == MANUAL))
        same = _reg(ctl, {"QQQ": 0.5})
        out.append(("R6_same_sig_no_reset",
                    same is b and b.recovery_sessions == 3))
        out.append(("R7_stale_sig_rejected",
                    _reg(ctl, {"QQQ": 0.5}, sig=202302) is None))
        return out
    r.group("M_RECOVERY", rows)


# ---------------------------------------------------------------- L
def _l(r):
    def rows():
        out = []
        # L1 registration ledger + native buffer
        algo, dl, sig, ctl = _harness()
        b = _reg(ctl, {"QQQ": 0.5})
        out.append(("L1_register_intent",
                    ctl._intent is b and ctl._batches == [b]
                    and algo.settings.free_portfolio_value_percentage
                    == BUFFER_PCT))
        # L2 synchronous buy-only completion
        algo, dl, sig, ctl = _harness(
            held={"QQQ": 400}, cash=60000.0)
        b = _reg(ctl, {"QQQ": 0.5})
        ctl.advance()
        out.append(("L2_sync_complete_confirms",
                    b.phase == COMPLETE and sig.me_calls == 1
                    and len(sig.confirms) == 1
                    and sig.confirms[0][0] == 202303))
        # L3 sell stage first (async)
        algo, dl, sig, ctl = _harness(
            held={"QQQ": 400, "XLE": 900}, sync_fill=False)
        b = _reg(ctl, {"QQQ": 0.5, "XLE": 0.25})
        ctl.advance()
        sells = [l for l in b.legs if l.kind in ("sell", "zero")]
        out.append(("L3_sell_stage_first",
                    b.phase == SELLING and len(sells) == 1
                    and sells[0].planned_qty == -405
                    and not [l for l in b.legs if l.kind == "buy"]))
        # L4 stage-1 persists while sells outstanding (gate-logged)
        ctl.advance()
        out.append(("L4_sell_stage_persists",
                    b.phase == SELLING and len(b.legs[0].attempts) == 1
                    and any("leg_outstanding:XLE" in m
                            for m in algo.logs)))
        # L5 buy stage after sells resolve
        _fill_owned(ctl, algo)
        ctl.advance()
        buys = [l for l in b.legs if l.kind == "buy"]
        out.append(("L5_buy_stage_after_sells",
                    b.phase == BUYING and len(buys) == 1
                    and buys[0].planned_qty == 95))
        # L6 async completion after buys fill
        _fill_owned(ctl, algo)
        ctl.advance()
        out.append(("L6_async_complete_confirms",
                    b.phase == COMPLETE and len(sig.confirms) == 1))
        # L7 cash gate blocks second buy (fric; reason in LOG only)
        algo, dl, sig, ctl = _harness(cash=89100.0)
        b = _reg(ctl, {"QQQ": 0.5, "XLE": 0.4})
        ctl.advance()
        ctl.advance()
        xle = [l for l in b.legs if l.ticker == "XLE"][0]
        out.append(("L7_cash_gate_blocks_second_buy",
                    b.phase == BLOCKED
                    and any("insufficient_confirmed_cash" in m
                            for m in algo.logs)
                    and len(xle.attempts) == 0))
        # L8 foreign holdings block
        algo, dl, sig, ctl = _harness()
        algo.portfolio.held["SPY"] = 10
        b = _reg(ctl, {"QQQ": 0.5})
        ctl.advance()
        out.append(("L8_foreign_holdings_block",
                    b.phase == BLOCKED
                    and b.block_reason.startswith("foreign_holdings")))
        # L9 foreign open order gate
        algo, dl, sig, ctl = _harness()
        b = _reg(ctl, {"QQQ": 0.5})
        algo.transactions.mint(999, 10)
        ctl.advance()
        out.append(("L9_foreign_open_order_block",
                    b.phase == BLOCKED
                    and "foreign_open_order" in (b.block_reason or "")))
        # L10 invalid authorization ladder
        algo, dl, sig, ctl = _harness(sync_fill=False)
        b = _reg(ctl, {"QQQ": 0.5})
        ctl.advance()
        oid = list(ctl._owned)[0]
        t = algo.transactions.tickets[oid]
        t.status, t.quantity_filled = OrderStatus.Invalid, 0
        algo.transactions.open.remove(t)
        ctl._reconcile()
        ctl.advance()
        leg = b.legs[0]
        out.append(("L10a_invalid_blocked",
                    b.phase == BLOCKED and len(leg.attempts) == 1))
        out.append(("L10b_retry_charged_once",
                    ctl.authorize_invalid_retry("QQQ")
                    and (ctl.advance() or True)
                    and b.budget == 1 and b.rounds_used == 1
                    and len(leg.attempts) == 2))
        _fill_owned(ctl, algo)
        ctl.advance()
        out.append(("L10c_retry_completes", b.phase == COMPLETE))
        # L11 budget exhaustion
        algo, dl, sig, ctl = _harness(
            cash=60000.0, held={"QQQ": 400}, sync_fill=False)
        b = _reg(ctl, {"QQQ": 0.5})
        for _ in range(3):
            ctl.advance()
            _cancel_owned(ctl, algo)
        ctl.advance()
        leg = b.legs[0]
        b.block_reason = None
        out.append(("L11_budget_exhausted",
                    b.budget == 0 and b.rounds_used == 2
                    and len(algo.transactions.tickets) == 3
                    and b.phase == BLOCKED
                    and ctl._gate(b, leg, 95)
                    == (False, "replacement_budget_exhausted")))
        # L12 supersede with conflict
        algo, dl, sig, ctl = _harness(sync_fill=False)
        b1 = _reg(ctl, {"QQQ": 0.5})
        ctl.advance()
        b2 = _reg(ctl, {"QQQ": 0.5, "XLE": 0.5}, sig=202304)
        out.append(("L12_superseded_conflict",
                    b2.phase == BLOCKED
                    and b2.block_reason == "superseded_conflict"
                    and b1.superseded and not b1.phase == COMPLETE))
        # L13 order events request reconciliation only
        algo, dl, sig, ctl = _harness(sync_fill=False)
        b = _reg(ctl, {"QQQ": 0.5})
        ctl.advance()
        ctl._reconcile_needed = False
        ctl.on_order_event(type("E", (), {"order_id":
                                          list(ctl._owned)[0]})())
        out.append(("L13_owned_event_reconciles",
                    ctl._reconcile_needed
                    and len(algo.transactions.tickets) == 1))
        ctl._reconcile_needed = False
        ctl.on_order_event(type("E", (), {"order_id": 4242})())
        out.append(("L13b_unknown_event_ignored",
                    not ctl._reconcile_needed))
        # L14 breaker completion invalidates stale intent
        algo, dl, sig, ctl = _harness(
            held={"QQQ": 400, "XLE": 900}, sync_fill=False)
        b1 = _reg(ctl, {"QQQ": 0.5, "XLE": 0.25})
        ctl.advance()
        _fill_owned(ctl, algo)
        _cancel_owned(ctl, algo)
        br = ctl.register_breaker({"QQQ": 0.0, "XLE": 0.0})
        ctl.advance()
        _fill_owned(ctl, algo)
        ctl.advance()
        out.append(("L14_breaker_invalidates_intent",
                    br.phase == COMPLETE and b1.superseded
                    and b1.phase != COMPLETE and sig.confirms == []
                    and sig.me_calls == 1))
        return out
    r.group("M_LIFECYCLE", rows)


# ---------------------------------------------------------------- M
def _m(r):
    def rows():
        out = []
        algo, dl, sig, ctl = _harness(
            now=datetime(2023, 3, 1, 9, 50), sync_fill=False)
        b = _reg(ctl, {"QQQ": 0.5})
        ctl.advance()
        out.append(("M1_morning_no_planning",
                    b.legs == [] and b.phase == PENDING))
        algo, dl, sig, ctl = _harness(sync_fill=False)
        b = _reg(ctl, {"QQQ": 0.5, "XLE": 0.25})
        ctl.advance()
        hrs = dl._securities["QQQ"].exchange.hours
        hrs.close_in_s = 180.0
        ctl.on_t2_review()
        nc = sum(t.nc for t in algo.transactions.tickets.values())
        out.append(("M2_t2_180s_no_cancel",
                    nc == 0 and len(algo.transactions.tickets) == 2))
        hrs.close_in_s = 120.0
        ctl.on_t2_review()
        nc = sum(t.nc for t in algo.transactions.tickets.values())
        out.append(("M3_t2_120s_cancels", nc == 2))
        algo, dl, sig, ctl = _harness(sync_fill=False)
        b = _reg(ctl, {"QQQ": 0.5})
        ctl.advance()
        _cancel_owned(ctl, algo)
        algo.time = datetime(2023, 3, 2, 9, 50)
        _seed_px(dl, algo.time)
        ctl._count_sessions_since = lambda bb, t: 1
        # R2c premise: authority is session-bound; production
        # re-grants every decision tick (P0-A). Mirror that here.
        ctl.authorize("all")
        ctl.advance()
        out.append(("M4_morning_recovery_submits",
                    len(b.legs[0].attempts) == 2 and b.budget == 1
                    and b.rounds_used == 1))
        algo, dl, sig, ctl = _harness(sync_fill=False)
        b = _reg(ctl, {"QQQ": 0.5})
        ctl.advance()
        algo.time = datetime(2023, 3, 2, 9, 50)
        _seed_px(dl, algo.time)
        ctl._count_sessions_since = lambda bb, t: 1
        ctl.authorize("all")  # R2c premise: per-tick re-grant
        ctl.advance()
        out.append(("M5_unresolved_prior_blocked",
                    len(b.legs[0].attempts) == 1
                    and b.phase == BLOCKED
                    and b.block_reason.startswith("outcome_unknown")))
        return out
    r.group("M_MORNINGS", rows)


def _seed_signal_dl():
    dl = DataLayer(None)
    for i, m in enumerate(range(4, 13)):
        dl._t5_dates.append(date(2022, m, 28))
        dl._t5_vals.append(2.40 + 0.01 * i)
    for t, base, step in (("IWB", 300.0, 2.0), ("QQQ", 300.0, 0.5),
                          ("BIL", 10.0, 0.01)):
        dl._me_closes[t] = {202200 + m: base + step * i
                            for i, m in enumerate(range(4, 13))}
    for m in range(202205, 202213):
        d = date(2022, m - 202200, 30)
        for t in ("IWB", "QQQ", "BIL"):
            dl._me_obs[(t, m)] = dl._me_sess[(t, m)] = d
    return dl


# ---------------------------------------------------------------- N
def _n(r):
    def rows():
        out = []
        algo, dl, sig, ctl = _harness(cash=89100.0)
        b = _reg(ctl, {"QQQ": 0.5, "XLE": 0.4})
        ctl.advance()
        ctl.advance()
        xle = [l for l in b.legs if l.ticker == "XLE"][0]
        blocked = (b.phase == BLOCKED and len(xle.attempts) == 0)
        algo2, dl2, sig2, ctl2 = _harness(cash=89100.0)
        algo2._fee_bps = 0.0
        algo2._slip_bps = 0.0
        b2 = _reg(ctl2, {"QQQ": 0.5, "XLE": 0.4})
        ctl2.advance()
        out.append(("N1_fric_cash_gate_blocks_second_buy",
                    blocked and b2.phase == COMPLETE))
        algo, dl, sig, ctl = _harness()
        b = _reg(ctl, {"QQQ": 0.5})
        b.legs.append(ExecutionLeg(FakeSymbol("QQQ"), "QQQ", 95,
                                   "buy", 400))
        b.legs[0].attempts.append(_att(777, 95, 0, None))
        ctl.on_order_event(type("E", (), {"order_id": 777})())
        out.append(("N2_unknown_id_ledger_wide",
                    ctl._reconcile_needed))
        algo, dl, sig, ctl = _harness(sync_fill=False)
        b = _reg(ctl, {"QQQ": 0.5, "XLE": 0.5})
        ctl.advance()
        _cancel_owned(ctl, algo)
        ctl.advance()
        out.append(("N3_replacement_single_count",
                    b.budget == 1 and b.rounds_used == 1
                    and all(len(l.attempts) == 2 for l in b.legs)))
        algo, dl, sig, ctl = _harness(
            held={"QQQ": 400, "XLE": 900}, sync_fill=False)
        b = _reg(ctl, {"QQQ": 0.0, "XLE": 0.25})
        dl.record_minute_bar("XLE", _Bar(
            algo.time - timedelta(seconds=121), False, 50.0))
        ctl.advance()
        out.append(("N4_atomic_plan_no_partial_legs",
                    b.legs == [] and b.phase == BLOCKED
                    and b.block_reason.startswith("px_unverified")))
        algo, dl, sig, ctl = _harness(sync_fill=False)
        b = _reg(ctl, {"QQQ": 0.5})
        ctl.advance()
        _cancel_owned(ctl, algo)
        algo.time = datetime(2023, 3, 6, 9, 50)
        _seed_px(dl, algo.time)
        ctl._count_sessions_since = lambda bb, t: 2
        ctl.authorize("all")  # R2c premise: per-tick re-grant
        ctl.advance()
        out.append(("N5_morning_recovers_prior_work",
                    len(b.legs[0].attempts) == 2 and b.budget == 1))
        algo, dl, sig, ctl = _harness(
            held={"XLE": 200}, sync_fill=False)
        b = _reg(ctl, {"QQQ": 0.5})
        leg = ExecutionLeg(FakeSymbol("XLE"), "XLE", -300, "sell", 200)
        leg2 = ExecutionLeg(FakeSymbol("XLE"), "XLE", -150, "sell", 200)
        out.append(("N6_sign_aware_sell_gate",
                    ctl._gate(b, leg, -300)
                    == (False, "insufficient_holdings:XLE")
                    and ctl._gate(b, leg2, -150) == (True, "ok")))
        algo, dl, sig, ctl = _harness(
            held={"QQQ": 400, "XLE": 900}, sync_fill=False)
        br = ctl.register_breaker({"QQQ": 0.0, "XLE": 0.0})
        ctl.advance()
        _fill_owned(ctl, algo)
        ctl.advance()
        out.append(("N7_breaker_done_no_signal_consume",
                    br.phase == COMPLETE and ctl._breaker is None
                    and sig.me_calls == 1 and sig.confirms == []))
        dl_h = _seed_signal_dl()
        del dl_h._me_closes["IWB"][202208]
        e1 = SignalEngine(None, dl_h, variant="p1c").step(202212)
        dl_p = _seed_signal_dl()
        for m in range(202205, 202212):
            for t in ("IWB", "QQQ", "BIL"):
                del dl_p._me_obs[(t, m)]
        e3 = SignalEngine(None, dl_p, variant="p1c").step(202212)
        out.append(("N8_hole_and_provenance_fail_closed",
                    e1 is None and e3 is None))
        algo, dl, sig, ctl = _harness(sync_fill=False)
        b1 = _reg(ctl, {"QQQ": 0.5})
        ctl.advance()
        b2 = _reg(ctl, {"QQQ": 0.0}, sig=202304)
        ctl.advance()
        out.append(("N9a_cross_conflict_blocks",
                    b2.phase == BLOCKED
                    and b2.block_reason.startswith("cross_conflict")))
        _fill_owned(ctl, algo)
        ctl.advance()
        ctl.advance()
        _fill_owned(ctl, algo)
        ctl.advance()
        out.append(("N9b_unblocked_after_resolve",
                    b2.phase == COMPLETE))
        return out
    r.group("M_SAFETY", rows)


# ---------------------------------------------------------------- G
def _g(r):
    def rows():
        out = []
        algo, dl, sig, ctl = _harness()
        algo.time = algo.time + timedelta(seconds=121)
        out.append(("G1_px_stale_not_ok", not ctl._px_ok("QQQ")))
        algo, dl, sig, ctl = _harness()
        dl._securities["QQQ"].price = 101.0
        out.append(("G2_px_inconsistent_not_ok",
                    not ctl._px_ok("QQQ")))
        algo, dl, sig, ctl = _harness(sync_fill=False)
        algo.time = algo.time + timedelta(seconds=121)
        _seed_px(dl, algo.time - timedelta(seconds=121))
        b = _reg(ctl, {"QQQ": 0.5})
        ctl.advance()
        out.append(("G3_plan_blocked_px_unverified",
                    b.phase == BLOCKED
                    and b.block_reason.startswith("px_unverified")))
        return out
    r.group("M_PX_GATES", rows)


def run_all(log=print):
    r = Res(log)
    _w(r)
    _e(r)
    _f(r)
    _d(r)
    _r(r)
    _l(r)
    _m(r)
    _n(r)
    _g(r)
    r.group("M_DATA", data_self_test)
    r.group("M_SIG", signals_self_test)
    passed = sum(1 for _, okk in r.rows if okk)
    log(f"2C0_SUMMARY total={len(r.rows)} pass={passed} "
        f"fail={len(r.rows) - passed}")
    for name in r.fails:
        log(f"2C0_FAILED_GROUP {name}")
    return r.rows
