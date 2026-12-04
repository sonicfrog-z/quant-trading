"""Catalyst 300 production rebalance controller (3D-3A-2C)."""

from AlgorithmImports import *
from math import isfinite
from datetime import time as DTime, timedelta
from catalyst300_data import DataLayer
from catalyst300_exec_predicates import authorize, auth_ok, completion, \
    cross_conflict, cross_gate, drive_ok, held_book_finite, \
    ensure_snapshot, hist_conflict, init_authority, \
    invalidate_stale_intent, pending_sells, plan_buys, \
    register_adjustment, sell_gate_holdings
from catalyst300_observer import (EV_REG, EV_SUP, EV_MAN, EV_WIN,
                                  EV_COMP, EV_PLANBLK, EV_BLK, EV_GBLK)

BUFFER_PCT = 0.01
MAX_REPLACEMENT_ROUNDS = 2
MAX_RECOVERY_SESSIONS = 2
FEE_BPS = 0.0          # modeled fee funding allowance
SLIPPAGE_BPS = 2.0     # modeled slippage funding allowance
DRIFT_BAND = 0.10      # frozen 10% drift band (empty-leg invalidation)
T_START_S = 600.0      # close-600s INCLUSIVE window start (T-10)
T_CUTOFF_S = 180.0     # close-180s EXCLUSIVE submission cutoff (T-3)
T_REVIEW_S = 120.0     # T-2 review at <= 120s to close
MORNING_START = DTime(9, 45)
MORNING_STOP = DTime(9, 52)  # EXCLUSIVE end of the morning segment
SHARE_TOL = 1e-9

PENDING = "PENDING"
SELLING = "SELLING"
BUYING = "BUYING"
COMPLETE = "COMPLETE"
BLOCKED = "BLOCKED"
MANUAL = "MANUAL"


def _is_terminal(status):
    return status in (OrderStatus.Filled, OrderStatus.Canceled,
                      OrderStatus.Invalid)


def _att(oid, qty, filled=0, status=None):
    # attempt dict factory (tests)
    return {"id": oid, "qty": qty, "filled": filled, "status": status,
            "cancel_requested": False, "round": 0,
            "recoverable": False, "invalid_cause": "", "day": None}


class ExecutionLeg:
    def __init__(self, symbol, ticker, planned_qty, kind, baseline_qty):
        self.symbol, self.ticker = symbol, ticker
        self.planned_qty, self.kind = int(planned_qty), kind
        self.baseline_qty = int(baseline_qty)
        self.attempts, self.filled_total = [], 0
        self.revision = False  # section 7: residual-revision sell

    def residual(self):
        return self.planned_qty - self.filled_total

    def done(self):
        return abs(self.residual()) <= SHARE_TOL

    def unresolved(self):
        return [a for a in self.attempts
                if a["status"] is None or not _is_terminal(a["status"])]

    @staticmethod
    def expected_qty(leg):
        return leg.baseline_qty + leg.planned_qty


class ExecutionBatch:
    def __init__(self, sig, desired, priority="monthly"):
        self.sig, self.info, self.desired = sig, None, dict(desired)
        self.priority = priority
        self.phase = PENDING
        self.execution_month = None
        self.execution_session = None
        self.legs = []
        self.budget = MAX_REPLACEMENT_ROUNDS
        self.recovery_sessions = 0  # diagnostic counter
        self.block_reason = self.incomplete_reason = None
        self.superseded = False
        self.rounds_used = self.current_round = 0
        self.charged_round = None
        self.sells_planned = self.buys_planned = False
        self.event_key = None  # S6 breaker event identity

    def charge_round(self):
        if self.charged_round != self.current_round:
            self.budget = max(0, self.budget - 1)
            self.charged_round = self.current_round
            self.rounds_used = max(self.rounds_used, self.current_round)


class RebalanceController:
    def __init__(self, algo, data, signals, session_security):
        self._algo, self._data = algo, data
        self._signals, self._sec = signals, session_security
        self._intent = self._breaker = None
        self._owned = {}
        self._batches = []
        self._breaker_keys = set()
        self._reconcile_needed = self._advancing = False
        self._halt = False
        self._foreign_open = []
        self._submitted_this_drive = False
        self._obs = None
        init_authority(self)
        if algo is not None:
            algo.settings.free_portfolio_value_percentage = BUFFER_PCT

    def _log(self, msg):
        if self._algo is not None:
            self._algo.log(msg)

    def _obs_ev(self, code):
        if self._obs is not None:
            self._obs.event(code)

    def _qty(self, symbol):
        return self._algo.portfolio[symbol].quantity

    def _active(self):
        return self._breaker if self._breaker is not None else self._intent

    @staticmethod
    def _window_state(secs_to_close, now_time, regular_open):
        # s1 2C-0 raw secs
        if not regular_open:
            return {"morning": False, "afternoon": False,
                    "breaker": False}
        return {"morning": MORNING_START <= now_time < MORNING_STOP,
                "afternoon": T_CUTOFF_S < secs_to_close <= T_START_S,
                "breaker": secs_to_close > T_CUTOFF_S}

    def _secs_to_close(self):
        cs = self._sec.exchange.hours.get_next_market_close(
            self._algo.time, False)
        return (cs - self._algo.time).total_seconds()

    def _regular_open(self):
        return self._sec.exchange.hours.is_open(self._algo.time, False)

    def _in_window(self, b):
        w = self._window_state(self._secs_to_close(),
                               self._algo.time.time(),
                               self._regular_open())
        if b.priority == "breaker":
            return w["breaker"]
        # S5: post-execution-session batches recover mornings ONLY
        if b.execution_session is not None \
                and self._algo.time.date() > b.execution_session:
            return w["morning"]
        return w["morning"] or w["afternoon"]

    def _morning_now(self):
        return MORNING_START <= self._algo.time.time() < MORNING_STOP

    def _prior_session_unresolved(self, b):
        # Fix 3: prior outstanding/residual work
        today = self._algo.time.date()
        for leg in b.legs:
            prior = [a for a in leg.attempts
                     if a.get("day") is not None
                     and a["day"] < today]
            if not prior:
                continue
            if leg.unresolved():
                return True
            if abs(leg.residual()) > SHARE_TOL:
                return True
        return False

    @staticmethod
    def _reg_class(current_sig, sig):
        if current_sig is None:
            return "free"
        if sig == current_sig:
            return "same"
        return "stale" if sig < current_sig else "new"

    @staticmethod
    def _alloc_differs(d1, d2):
        return any(abs(float(d1.get(t, 0.0)) - float(d2.get(t, 0.0)))
                   > 1e-9 for t in set(d1) | set(d2))

    def register_intent(self, sig, info, desired, execution_month=None):
        cur = self._intent.sig if self._intent is not None else None
        kind = RebalanceController._reg_class(cur, sig)
        if kind == "stale":
            self._log(f"CAT300_EXEC_REJECT_STALE sig={sig} current={cur}")
            return None
        if kind == "same":
            return self._intent
        if execution_month is None:
            execution_month = DataLayer.shift_ym(sig, 1)
        old = self._intent
        b = ExecutionBatch(sig, desired, "monthly")
        b.info, b.execution_month = info, execution_month
        b.execution_session = self._algo.time.date()
        ensure_snapshot(self, b)
        self._intent = b
        self._batches.append(b)
        self._log(f"CAT300_EXEC_INTENT sig={sig} month={execution_month}")
        self._obs_ev(EV_REG)
        if old is not None and old.phase != COMPLETE:
            old.superseded = True
            self._cancel_open_owned(old)
            self._log(f"CAT300_EXEC_SUPERSEDED old_sig={old.sig}")
            self._obs_ev(EV_SUP)
            if self._conflicts(b, old):
                b.block_reason = "superseded_conflict"
                b.phase = BLOCKED
        if (self._breaker is not None
                and self._breaker.phase != COMPLETE
                and self._alloc_differs(b.desired,
                                        self._breaker.desired)):
            self._breaker.superseded = True
            self._cancel_open_owned(self._breaker)
            self._log("CAT300_EXEC_BREAKER_INVALIDATED")
            self._obs_ev(EV_SUP)
            self._breaker = None
        return b

    def register_breaker(self, target, event_key=None):
        if event_key is not None:
            if event_key in self._breaker_keys:
                self._log(f"CAT300_EXEC_BREAKER_DUP {event_key}")
                return None
            self._breaker_keys.add(event_key)
        cur = self._breaker
        if cur is not None and cur.phase != COMPLETE:
            if event_key is not None and cur.event_key == event_key:
                return cur
            cur.superseded = True
            self._cancel_open_owned(cur)
        b = ExecutionBatch(None, dict(target), "breaker")
        b.event_key = event_key
        b.execution_session = self._algo.time.date()
        ensure_snapshot(self, b)
        self._breaker = b
        self._batches.append(b)
        self._log(f"CAT300_EXEC_BREAKER target={target}")
        return b

    def halt(self, reason):
        self._halt = True
        self._log(f"CAT300_EXEC_HALT reason={reason}")

    def set_manual(self, reason="manual"):
        if self._intent is not None:
            self._intent.phase = MANUAL
            self._intent.block_reason = reason

    def resume_from_manual(self):
        if self._intent is not None and self._intent.phase == MANUAL:
            self._intent.phase = PENDING
            self._intent.block_reason = None

    def authorize_invalid_retry(self, ticker, cause="resolved"):
        b = self._active()
        if b is None:
            return False
        hit = False
        for leg in b.legs:
            if leg.ticker != ticker:
                continue
            for a in leg.attempts:
                if (a["status"] == OrderStatus.Invalid
                        and not a.get("recoverable")):
                    a["recoverable"] = True
                    a["invalid_cause"] = cause
                    hit = True
        if hit and b.phase == BLOCKED:
            b.phase = PENDING
            b.block_reason = None
        return hit

    def authorize(self, scope):
        authorize(self, scope)

    def register_adjustment(self, ticker, delta, reason=""):
        return register_adjustment(self, ticker, delta, reason)

    def invalidate_stale_intent(self, sig, desired):
        return invalidate_stale_intent(self, sig, desired)

    def advance(self):
        if self._advancing:
            return
        self._advancing = True
        try:
            self._advance_inner()
        finally:
            self._advancing = False

    def _advance_inner(self):
        self._foreign_open = []
        if self._algo is not None:
            for o in self._algo.transactions.get_open_orders():
                if o.id not in self._owned:
                    self._foreign_open.append(o.id)
        if self._reconcile_needed:
            self._reconcile_needed = False
            self._reconcile()
        if self._halt:
            return
        if self._breaker is not None:
            self._drive(self._breaker)
            if self._breaker is not None \
                    and self._breaker.phase == COMPLETE:
                self._breaker_done()
        b = self._intent
        if b is not None and not b.superseded and self._breaker is None:
            self._drive(b)

    def _breaker_done(self):
        # 4d no consume
        br = self._breaker
        self._breaker = None
        if self._signals is not None:
            self._signals.mark_executed(br.desired,
                                        self._actual_book())
        b = self._intent
        if b is None or b.superseded or b.phase == COMPLETE:
            return
        if self._intent_incompatible(b, self._held_book(),
                                     self._book_values()):
            b.superseded = True
            self._cancel_open_owned(b)
            self._log(f"CAT300_EXEC_INTENT_INVALIDATED old_sig={b.sig}")
            self._obs_ev(EV_SUP)
        else:
            self._log("CAT300_EXEC_BREAKER_DONE intent_compatible")

    @staticmethod
    def _intent_incompatible(b, actual, values=None):
        for leg in b.legs:
            if abs(actual.get(leg.ticker, 0)
                   - leg.baseline_qty) > SHARE_TOL:
                return True
        # 10% drift band vs ACTUAL book weights
        if not b.legs and values is not None and b.desired:
            total = sum(abs(v) for v in values.values())
            if total <= 0.0:
                return True
            worst = 0.0
            for t, w in b.desired.items():
                worst = max(worst,
                            abs(w - values.get(t, 0.0) / total))
            for t, v in values.items():
                if t not in b.desired and v > 0.0:
                    worst = max(worst, v / total)
            return worst > DRIFT_BAND
        return False

    def _recovery_eligible(self, b, today):
        if b.execution_session is None:
            return True
        if today <= b.execution_session:
            b.recovery_sessions = 0
            return True
        n = self._count_sessions_since(b, today)
        b.recovery_sessions = n
        return n <= MAX_RECOVERY_SESSIONS

    def _count_sessions_since(self, b, today):
        return len(list(Time.each_tradeable_day(
            self._sec, b.execution_session + timedelta(days=1), today)))

    def _drive(self, b):
        if b.phase in (COMPLETE, MANUAL) or b.superseded:
            return
        if not drive_ok(self, b):
            return
        if not self._recovery_eligible(b, self._algo.time.date()):
            b.phase = MANUAL
            b.block_reason = "recovery_sessions_exhausted"
            self._log("CAT300_EXEC_MANUAL "
                      f"reason={b.block_reason} sig={b.sig}")
            self._obs_ev(EV_MAN)
            return
        foreign = self._foreign_holdings()
        if foreign:
            b.phase = BLOCKED
            b.block_reason = f"foreign_holdings:{','.join(foreign[:3])}"
            return
        xt = self._cross_conflict(b)
        if xt is not None:
            b.phase = BLOCKED
            b.block_reason = f"cross_conflict:{xt}"
            return
        if not (b.sells_planned and b.buys_planned):
            same = (b.execution_session is None
                    or self._algo.time.date() == b.execution_session)
            if b.priority != "breaker":
                if same and (self._morning_now()
                             or not self._in_window(b)):
                    return
                if not same and not self._morning_now():
                    return
            if not b.sells_planned and not self._plan_sells(b):
                return
            if not self._sells_settled(b):
                self._submit_stage(b, "sell")
                return
            if not b.buys_planned and not self._plan_buys(b):
                return
        c, why = self._check(b)
        if c:
            self._complete(b)
            return
        if b.phase == BLOCKED:
            if self._still_blocked(b):
                return
            b.phase = PENDING
            b.block_reason = None
        if not self._in_window(b):
            self._obs_ev(EV_WIN)
            return
        self._submitted_this_drive = False
        sells = [l for l in b.legs
                 if l.kind in ("sell", "zero") and not l.done()]
        if sells:
            self._submit_stage(b, "sell")
        if self._sells_settled(b):
            if not b.buys_planned and not self._plan_buys(b):
                return
            self._submit_stage(b, "buy")
        if self._reconcile_needed:
            self._reconcile()
            self._reconcile_needed = False
        c, why = self._check(b)
        if c:
            self._complete(b)
            return
        if any(l.unresolved() for l in b.legs) \
                and not self._submitted_this_drive:
            b.phase = BLOCKED
            b.block_reason = f"outcome_unknown:{why}"
        elif not self._submitted_this_drive:
            b.phase = BLOCKED
            b.block_reason = f"gate:{why}"
        if b.phase == BLOCKED:
            self._obs_ev(EV_BLK)

    def _submit_stage(self, b, stage):
        if not self._in_window(b):
            return
        self._submitted_this_drive = False
        if stage == "sell":
            legs = [l for l in b.legs
                    if l.kind in ("sell", "zero") and not l.done()]
            if legs:
                b.phase = SELLING
                self._submit_round(b, legs)
        else:
            legs = [l for l in b.legs if l.kind == "buy" and not l.done()]
            if legs:
                b.phase = BUYING
                self._submit_round(b, legs)
        if self._reconcile_needed:
            self._reconcile()
            self._reconcile_needed = False

    @staticmethod
    def _sells_settled(b):
        for l in b.legs:
            if l.kind in ("sell", "zero") \
                    and (not l.done() or l.unresolved()):
                return False
        return True

    def _submit_round(self, b, legs):
        b.current_round = b.rounds_used + 1 \
            if RebalanceController._is_replacement(legs) \
            or any(l.revision for l in legs) else 0
        for leg in legs:
            res = leg.residual()
            if res != 0:
                self._submit_leg(b, leg, res)

    @staticmethod
    def _is_replacement(legs):
        return any(l.attempts for l in legs)

    def _submit_leg(self, b, leg, qty):
        ok, reason = self._gate(b, leg, qty)
        if not ok:
            self._log(f"CAT300_EXEC_GATE leg={leg.ticker} qty={qty} "
                      f"block={reason}")
            self._obs_ev(EV_GBLK)
            return
        if b.current_round > 0 and b.charged_round != b.current_round:
            b.charge_round()
        att = {"id": None, "qty": int(qty), "filled": 0, "status": None,
               "cancel_requested": False, "round": b.current_round,
               "recoverable": False, "invalid_cause": "",
               "day": self._algo.time.date()}
        leg.attempts.append(att)  # attempt first (s3)
        if self._obs is not None:
            self._obs.cash_obs("pre")
        op = OrderProperties()
        op.time_in_force = TimeInForce.DAY
        try:
            ticket = self._algo.market_order(leg.symbol, int(qty),
                                             order_properties=op)
        except Exception as exc:
            self._log(f"CAT300_EXEC_SUBMIT_EXC leg={leg.ticker} err={exc}")
            self._submitted_this_drive = True
            b.phase = BLOCKED
            b.block_reason = "submission_exception"
            return
        if ticket is not None:
            att["id"] = ticket.order_id
            self._owned[ticket.order_id] = (b, leg)
        self._submitted_this_drive = True
        self._reconcile()
        if self._obs is not None:
            self._obs.cash_obs("post")
        if att["status"] is None:
            self._reconcile_needed = True

    @staticmethod
    def _invalid_unauthorized(leg):
        for a in leg.attempts:
            if a["status"] == OrderStatus.Invalid \
                    and not a.get("recoverable"):
                return True
        return False

    def _gate(self, b, leg, qty):
        if b is not self._active():
            return False, "not_current_intent"
        if b.superseded:
            return False, "superseded"
        if self._halt:
            return False, "hard_halt"
        if b.phase == MANUAL:
            return False, "manual"
        if b.phase == BLOCKED and b.block_reason:
            return False, f"blocked:{b.block_reason}"
        if self._foreign_open:
            return False, "foreign_open_order"
        ok, why = cross_gate(self, b, leg, qty)
        if not ok:
            return False, why
        if not self._px_ok(leg.ticker):
            return False, f"px_invalid:{leg.ticker}"
        if not self._regular_open():
            return False, "not_regular_session"
        if not self._in_window(b):
            return False, "outside_window"
        if leg.kind in ("sell", "zero"):
            ok, why = sell_gate_holdings(self, b, leg, qty)
            if not ok:
                return False, why
        if qty > 0:
            px = self._data._securities[leg.ticker].price
            need = qty * px * (1.0 + self._fric())
            cash = self._algo.portfolio.cash
            pend = self._buy_commitments()
            avail = cash - pend
            # S4+P0-C: NaN/+/-inf funding fail closed
            if not (isfinite(need) and isfinite(avail)):
                fr = "funding_nonfinite"
            elif need > avail:
                fr = "insufficient_confirmed_cash"
            else:
                fr = "ok"
            if self._obs is not None:
                self._obs.funding(leg.ticker, cash, pend, need, avail, fr)
            if fr != "ok":
                return False, fr
        if RebalanceController._invalid_unauthorized(leg):
            return False, f"invalid_unauthorized:{leg.ticker}"
        for a in leg.attempts:
            if a["status"] is None or not _is_terminal(a["status"]):
                return False, f"leg_outstanding:{leg.ticker}"
        if b.current_round > 0 and b.charged_round != b.current_round \
                and b.budget <= 0:
            return False, "replacement_budget_exhausted"
        return True, "ok"

    def _fric(self):
        return (float(getattr(self._algo, "_fee_bps", FEE_BPS))
                + float(getattr(self._algo, "_slip_bps",
                                SLIPPAGE_BPS))) / 1e4

    def _buy_commitments(self):
        total = 0.0
        for ob in self._batches:
            for leg in ob.legs:
                if leg.planned_qty <= 0:
                    continue
                o = self._data.px_observation(leg.ticker,
                                              self._algo.time)
                px = o["price"] if o and o["finite_positive"] else float("inf")
                for a in leg.unresolved():
                    res = a["qty"] - a["filled"]
                    if res == 0:
                        continue  # S4: 0*inf would be NaN
                    total += res * px
        if total != total or total == float("inf"):
            return float("inf")
        return total * (1.0 + self._fric())

    def _foreign_holdings(self):
        if self._algo is None:
            return []
        out = []
        keys = self._algo.portfolio.keys
        for sym in keys() if callable(keys) else keys:
            q = self._algo.portfolio[sym].quantity
            if q and getattr(sym, "value", None) \
                    not in self._data._securities:
                out.append(getattr(sym, "value", str(sym)))
        return sorted(set(out))

    def _cross_conflict(self, b):
        return cross_conflict(self._batches, b)

    def _conflicts(self, new, old):
        out = []
        for leg in old.legs:
            if leg.ticker not in new.desired:
                continue
            for a in leg.unresolved():
                out.append(a["id"] if a["id"] is not None
                           else "unknown:" + leg.ticker)
        return out

    def _still_blocked(self, b):
        if b.block_reason == "superseded_conflict":
            for ob in self._batches:
                if ob is b:
                    continue
                for leg in ob.legs:
                    if leg.ticker in b.desired and leg.unresolved():
                        return True
        if self._foreign_open \
                or (b.block_reason and b.block_reason.startswith(
                    "foreign_holdings") and self._foreign_holdings()):
            return True
        for leg in b.legs:
            if RebalanceController._invalid_unauthorized(leg):
                return True
        return False

    def _reconcile(self):
        for oid, (b, leg) in list(self._owned.items()):
            t = self._algo.transactions.get_order_ticket(oid)
            if t is None:
                continue
            for a in leg.attempts:
                if a["id"] == oid:
                    a["status"] = t.status
                    a["filled"] = t.quantity_filled
        for leg in {id(l): l for b_, l in self._owned.values()}.values():
            leg.filled_total = sum(a["filled"] for a in leg.attempts)

    def _cancel_open_owned(self, b):
        for leg in b.legs:
            for a in leg.unresolved():
                if a["id"] is None:
                    continue
                t = self._algo.transactions.get_order_ticket(a["id"])
                if t is not None:
                    t.cancel()
                    a["cancel_requested"] = True

    @staticmethod
    def _completion(b, quantities, cash=None, hist=None, foreign=None):
        return completion(b, quantities, cash, hist, foreign)

    def _check(self, b):
        return self._completion(b, self._quantities(b),
                                self._algo.portfolio.cash,
                                hist_conflict(self._batches, b),
                                self._foreign_open)

    def _quantities(self, b):
        out = {l.ticker: self._qty(l.symbol) for l in b.legs}
        for t, q in self._held_book().items():
            if t not in out:
                out[t] = q
        return out

    def _complete(self, b):
        b.phase = COMPLETE
        b.block_reason = b.incomplete_reason = None
        self._log(f"CAT300_EXEC_COMPLETE sig={b.sig} prio={b.priority}")
        self._obs_ev(EV_COMP)
        if b.priority == "monthly":
            self._signals.mark_executed(b.desired, self._actual_book())
            self._signals.confirm(b.sig, b.info)

    def _actual_book(self):
        tpv = self._algo.portfolio.total_portfolio_value
        out = {}
        if not (tpv and isfinite(tpv) and tpv > 0):  # P0-C
            return out
        for t, sec in self._data._securities.items():
            v = self._algo.portfolio[sec.symbol].holdings_value
            if abs(v) > 0:
                out[t] = v / tpv
        return out

    def _book_values(self):
        tpv = self._algo.portfolio.total_portfolio_value
        out = {}
        if not (tpv and isfinite(tpv) and tpv > 0):  # P0-C
            return out
        for t, sec in self._data._securities.items():
            v = self._algo.portfolio[sec.symbol].holdings_value
            if abs(v) > 0:
                out[t] = abs(v)
        return out

    def _px_ok(self, ticker):
        obs = self._data.px_observation(ticker, self._algo.time)
        if not (obs["finite_positive"] and obs["fresh"]):
            return False
        return self._data.px_consistent(
            ticker, self._data._securities[ticker].price)

    def _held_book(self):
        return held_book_finite(self)

    def _plan_block(self, b, reason):
        b.phase = BLOCKED
        b.block_reason = reason
        self._log(f"CAT300_EXEC_PLAN_BLOCKED {reason}")
        self._obs_ev(EV_PLANBLK)
        return False

    def _plan_sells(self, b):
        _tpv = self._algo.portfolio.total_portfolio_value
        if not (isfinite(self._algo.portfolio.cash)
                and _tpv is not None and isfinite(_tpv)):
            return self._plan_block(b, "nonfinite_account")
        if not ensure_snapshot(self, b):
            return False
        held = self._held_book()
        legs = []
        for t in sorted(set(b.desired) | set(held)):
            obs = self._data.px_observation(t, self._algo.time)
            if not self._px_ok(t):
                sp = self._data._securities[t].price
                return self._plan_block(b, "px_unverified:%s obs=%s"
                                        " sp=%r" % (t, dict(obs), sp))
            sec = self._data._securities[t]
            base = held.get(t, 0)
            if base < 0:
                return self._plan_block(b, f"short_holdings:{t}")
            w = float(b.desired.get(t, 0.0))
            if w <= 0.0:
                if base > 0:
                    legs.append(ExecutionLeg(sec.symbol, t, -base,
                                             "zero", base))
                continue
            if base <= 0:
                continue
            delta = int(round(self._algo.calculate_order_quantity(
                sec.symbol, w)))
            if delta < 0:
                # s6 clamp
                pend = pending_sells(self, b, t)
                if -delta + pend <= SHARE_TOL:
                    continue
                if -delta + pend > base + SHARE_TOL:
                    return self._plan_block(
                        b, f"reduction_exceeds_holdings:{t}")
                legs.append(ExecutionLeg(sec.symbol, t, delta - pend,
                                         "sell", base))
        b.legs.extend(legs)
        b.sells_planned = True
        return True

    def _plan_buys(self, b):
        # sec7: predicates
        return plan_buys(self, b, ExecutionLeg)

    def on_recovery_start(self):
        self.advance()

    def on_stop_submissions(self):
        # log-only (s1)
        self._log("CAT300_EXEC_MORNING_STOP")

    def on_outstanding_review(self):
        self._reconcile()
        b = self._active()
        if b is not None:
            self._cancel_open_owned(b)

    def on_final_reconciliation(self):
        self._reconcile_needed = True
        self.advance()

    def on_t2_review(self):
        if self._algo is None or not self._regular_open():
            return
        if self._secs_to_close() <= T_REVIEW_S:
            self._reconcile()
            b = self._active()
            if b is not None:
                self._cancel_open_owned(b)

    def on_order_event(self, order_event):
        if order_event is None:
            return
        oid = order_event.order_id
        if oid in self._owned:
            self._reconcile_needed = True
            return
        for ob in self._batches:
            for leg in ob.legs:
                if any(a["id"] == oid for a in leg.attempts):
                    self._reconcile_needed = True
                    return
