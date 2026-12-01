"""Phase 3D-2: D4Controller - lightweight rebalance controller on
native LEAN order management (reviewer directive Phase 3D-2).

Principle: LEAN manages orders; Catalyst 300 manages rebalance
intent. No custom OMS is built: authoritative order state is the
native OrderTicket (status / quantity_filled / average_fill_price)
and native Transactions lookups; authoritative portfolio state is
Portfolio. Nothing from section 3.2 exists in custom code (verified
by source read).

Architecture (reuse map, directive 3.3):
- RETAIN from D3: centralized D0-A gate (c1/c2/c3), minute-bar
  freshness using the NATIVE bar end_time as the observation
  timestamp (applies to sells AND buys), single-owner advancement
  queue, breaker priority.
- D0-B correction: sizing-price max age default 120 s (was 20 m).
  Boundary inclusive: age == 120.0 s passes, beyond fails.
- REWORK: T-10 exchange-relative schedule via before_market_close
  offsets. Normal close: preflight T-15 (15:45), start T-10
  (15:50, submission begins), checkpoint T-7 (15:53), submission
  cutoff T-3 (15:57), outstanding-order review T-2 (15:58), final
  reconciliation T-1 (15:59), after-close confirm. Early-close
  days: the T-15/T-7 events are skipped and preflight+start fold
  into the T-10 firing (12:50 on a 13:00 close); cutoff/review/
  final stay T-3/T-2/T-1 (12:57/58/59).
- ADOPT native: OrderTicket.cancel (request != confirmation,
  conditional at review), OrderResponse error taxonomy for
  classification, market_order_fill_timeout (settable, disclosed),
  TimeInForce.DAY (evaluated: strategy orders are regular-session
  market orders; DAY expiry is never assumed - the review event
  observes outstanding orders instead).
- NEW: batch lifecycle states PENDING/SELLING/BUYING/COMPLETE/
  INCOMPLETE/BLOCKED/SUPERSEDED/MANUAL; bounded recovery (max 2
  actual replacement submissions per batch per session, budget
  consumed only when an order is actually submitted); next-session
  recovery at 09:45 with a 2-eligible-session horizon then manual
  review; minimal supersession (old batch marked, advancement queue
  dropped, new intent registered; old open orders are NOT blindly
  cancelled - the review event handles warranted cancellation);
  deferred advancement drain (D0-D: no submission inside the
  OnOrderEvent call stack - fills enqueue, on_data drains); final
  completion requires reconciliation within the standing 10%
  tolerance band.

Test scaffolding lives in catalyst300_d4_tests.py (disclosed):
Suites A/B/C run method-level deterministic tests against the live
controller instance with mocked tickets and a stubbed market/limit
order sink (d4_tests=1, zero real orders). The 43 Core Tests
(mode=sl_tests) are untouched.
"""

from AlgorithmImports import *  # noqa: F401,F403
from catalyst300_d3 import D3Controller


class D4Controller(D3Controller):

    def __init__(self, algo):
        super().__init__(algo)
        a = self._a
        # D0-B correction: freshness budget 120 s (was 20 m in D3).
        self._d3_max_age = float(a.get_parameter("d4_max_age", "2"))
        if str(a.get_parameter("d3_mode", "")) == "":
            self._d3_mode = "r1"   # event-driven default under D4
            self._adv_enabled = True
        self._horizon = int(a.get_parameter("d4_horizon", "2"))
        self._budget = 2
        self._tests = str(a.get_parameter("d4_tests", "")) == "1"
        self._states = {"PENDING": 0, "SELLING": 0, "BUYING": 0,
                        "COMPLETE": 0, "INCOMPLETE": 0, "BLOCKED": 0,
                        "SUPERSEDED": 0, "MANUAL": 0}
        self._start_arm = False   # bmc_5 suppression gate
        self._pre_ok = True       # latest preflight verdict
        self._adv_defer = False   # deferred drain pending (D0-D)
        self._rec_days = 0        # next-session recovery counter
        self._t0_done = False     # test harness fired once
        self._rec_n = 0           # recovery attempts
        self._repl_n = 0          # replacement submissions
        self._canc_n = 0          # cancellation requests
        self._defer_n = 0         # deferred drains
        q = a._securities["QQQ"].symbol
        # ---- T-10 schedule (exchange-relative) ----
        a.schedule.on(a.date_rules.every_day(q),
                      a.time_rules.before_market_close(q, 15), self._d4_pre)
        a.schedule.on(a.date_rules.every_day(q),
                      a.time_rules.before_market_close(q, 10), self._d4_start)
        a.schedule.on(a.date_rules.every_day(q),
                      a.time_rules.before_market_close(q, 7), self._d4_chk)
        a.schedule.on(a.date_rules.every_day(q),
                      a.time_rules.before_market_close(q, 3), self._d4_cutoff)
        a.schedule.on(a.date_rules.every_day(q),
                      a.time_rules.before_market_close(q, 2), self._d4_review)
        a.schedule.on(a.date_rules.every_day(q),
                      a.time_rules.before_market_close(q, 1), self._d4_final)
        a.schedule.on(a.date_rules.every_day(q),
                      a.time_rules.after_market_close(q, 5), self._d4_post)
        a.schedule.on(a.date_rules.every_day(q),
                      a.time_rules.at(9, 45), self._d4_morning)
        if self._tests:
            a.schedule.on(a.date_rules.every_day(q),
                          a.time_rules.at(9, 36), self._d4_test_tick)
        a.log(f"CAT300_D4_INIT max_age={self._d3_max_age:g}m "
              f"horizon={self._horizon} budget={self._budget} "
              f"tests={self._tests} T10=pre15/start10/chk7/cut3/"
              f"rev2/final1/post+5")

    # ------------------------------------------------ lifecycle states
    def _state(self, it, s):
        if it is None:
            return
        it.state = s
        self._states[s] = self._states.get(s, 0) + 1
        if s not in ("SELLING", "BUYING", "COMPLETE"):
            self._a.log(f"CAT300_D4_STATE {self._a.time:%Y-%m-%d %H:%M} "
                        f"{it.tag} state={s}")

    def _submit_sells(self, it):
        self._state(it, "SELLING")
        super()._submit_sells(it)

    def _stage_buys(self, it):
        super()._stage_buys(it)
        if it.buy_orders and self._active is it:
            self._state(it, "BUYING")

    def _complete(self, it):
        # 3D-2R P0-2: ONE authoritative completion predicate shared by
        # every completion path (normal completion, buy-residue
        # completion, recovery completion). "COMPLETE" requires every
        # recorded submission attempt authoritatively resolved and
        # holdings reconciled against the desired allocation with
        # native-sizing-aware residuals; otherwise the batch goes to
        # the INCOMPLETE/retained lifecycle, never a silent COMPLETE.
        ok, why = self._audit_complete(it)
        if not ok:
            a = self._a
            a.log(f"CAT300_D4_COMPLETE_REJECTED {a.time:%Y-%m-%d %H:%M} "
                  f"{it.tag} why={why}")
            self._finalize(it, "complete_audit:" + why)
            return
        if self._active is it:
            super()._complete(it)
            self._state(it, "COMPLETE")
            self._release(it)

    # ------------------------------------------------ P0-2 audit (3D-2R)
    @staticmethod
    def _ticket_state(a, tk):
        """Native ticket status resolution. Unknown when the ticket
        cannot be resolved through native transactions (P0-3)."""
        if tk is None:
            return "unknown"
        oid = getattr(tk, "order_id", None)
        if oid is None:
            return "unknown"
        tk2 = a.transactions.get_order_ticket(oid)
        if tk2 is None:
            return "unknown"
        st = getattr(tk2, "status", None)
        if st == OrderStatus.FILLED:
            return "filled"
        if st in (OrderStatus.SUBMITTED, OrderStatus.PARTIALLY_FILLED,
                  OrderStatus.CANCEL_PENDING):
            return "open"
        if st == OrderStatus.CANCELED:
            return "canceled"
        if st == OrderStatus.INVALID:
            return "rejected"
        return "unknown"

    @classmethod
    def _attempts(cls, it):
        """Deduplicated union of every submission attempt of the
        batch: legacy leg tuples AND append-only registry entries."""
        seen = set()
        recs = []
        for src, lst in (("sells", list(it.sells)),
                         ("buys", list(it.buy_orders)),
                         ("orders", list(getattr(it, "orders", [])))):
            for rec in lst:
                t = rec[0]
                tk = rec[2] if len(rec) >= 3 else None
                oid = getattr(tk, "order_id", None)
                if oid in seen:
                    continue
                seen.add(oid)
                recs.append((t, tk, src))
        return recs

    def _unknown_outcomes(self, it):
        """3D-2R P0-3: tickets whose outcome cannot be authoritatively
        resolved from native transactions."""
        a = self._a
        out = []
        for (t, tk, src) in self._attempts(it):
            if self._ticket_state(a, tk) == "unknown":
                out.append(f"{t}:{src}:unknown_outcome")
        return out

    def _audit_complete(self, it):
        """3D-2R P0-2: returns (ok, why). COMPLETE requires:
        (1) every recorded submission attempt resolved - no open, no
        unknown-outcome, no rejected leg; (2) holdings reconciled
        against the desired allocation via _compute_legs - the
        native-sizing-aware residual test (a delta that native
        calculate_order_quantity rounds to zero shares is not a
        residual); (3) zero-target positions audited because
        _compute_legs covers the union of targets and subscribed
        tickers (missing target -> full liquidation leg)."""
        a = self._a
        for (t, tk, src) in self._attempts(it):
            st = self._ticket_state(a, tk)
            if st == "unknown":
                return False, f"unknown_outcome {t} ({src})"
            if st == "open":
                return False, f"unresolved_open_order {t} ({src})"
            if st == "rejected":
                return False, f"rejected_leg {t} ({src})"
        sells, buys = self._compute_legs(a, it.targets)
        if sells:
            return False, ("residual_sell "
                           + str([(t, q) for t, q, _k in sells][:3]))
        if buys:
            return False, "residual_buy " + str(buys[:3])
        return True, ""

    def _release(self, it):
        """3D-2R P0-1: a terminal (completed) batch leaves the
        retained registry."""
        self._retained = [x for x in self._retained if x is not it]

    def _finalize(self, it, why):
        if self._active is it:
            self._state(it, "INCOMPLETE")
        super()._finalize(it, why)

    def _block(self, cls, kind, t, qty, why, it):
        super()._block(cls, kind, t, qty, why, it)
        if cls == "c1" and it is not None and self._active is it:
            self._state(it, "BLOCKED")

    # -------------------------------------------------- T-10 schedule
    def _d4_pre(self):
        a = self._a
        fold = a.time.hour <= 12
        oo = len(a.transactions.get_open_orders())
        hr = getattr(a, "_live_hard_halt_reason", "")
        px_ok = all(self._px_ts.get(t) is not None for t in a._TICKERS)
        self._pre_ok = (not hr) and oo == 0 and px_ok
        if fold:
            a.log(f"CAT300_D4_FOLD {a.time:%Y-%m-%d %H:%M} early close: "
                  f"preflight+start fold at T-10, chk skipped")
        if not self._pre_ok:
            a.log(f"CAT300_D4_PRE {a.time:%H:%M} FAIL halt={hr or 'none'} "
                  f"open_orders={oo} px_ready={px_ok}")

    def _d4_start(self):
        a = self._a
        # submission cutoff marker: T-3 = start + 7 min (identical on
        # a normal 16:00 close and a folded 13:00 close)
        self._cutoff_ts = a.time + timedelta(minutes=7)
        busy = bool(self._queue) or self._active is not None
        if not self._pre_ok:
            if busy:
                a.log(f"CAT300_D4_START {a.time:%H:%M} preflight_failed "
                      f"category C: no submission; recovery owns it")
            else:
                a.log(f"CAT300_D4_START {a.time:%H:%M} preflight_failed "
                      f"(decision pending, deferred)")
            return
        if not busy:
            return
        a.log(f"CAT300_D4_START {a.time:%H:%M} batch="
              f"{self._active.tag if self._active else self._queue[0][1]}")
        self._start_arm = True
        self._submit_due()

    def _submit_due(self):
        # the inherited bmc_5 Stage A is suppressed; the T-10 start
        # event (and only it) arms submission
        if not self._start_arm:
            return
        self._start_arm = False
        super()._submit_due()

    def _d4_chk(self):
        a = self._a
        if a.time.hour <= 12:
            return  # early-close day: checkpoint skipped
        it = self._active
        if it is None:
            return
        res = self._sell_residue(it)
        oo = len(a.transactions.get_open_orders())
        cat = "A" if (res and oo) else ("B" if res else "on-track")
        a.log(f"CAT300_D4_CHK {a.time:%H:%M} {it.tag} state={it.state} "
              f"stage={it.stage} residue={';'.join(res) if res else 'none'} "
              f"open_orders={oo} exception_class={cat}")

    def _d4_cutoff(self):
        a = self._a
        cut = self._cutoff_ts
        if cut is None or cut.date() != a.time.date() or cut < a.time:
            self._cutoff_ts = a.time  # backstop marker

    def _d4_review(self):
        a = self._a
        it = self._active
        if it is None:
            return
        own = set()
        for (_t, _q, tk) in list(it.sells) + list(it.buy_orders):
            if tk is not None:
                own.add(tk.order_id)
        acts = []
        # batch-owned still-open orders past cutoff: request
        # cancellation (request != confirmation; a late fill is
        # still legitimately observed and reconciled)
        for (t, _q, tk) in list(it.sells) + list(it.buy_orders):
            if tk is None:
                continue
            tk2 = self._ticket(tk.order_id)
            if tk2 is None:
                acts.append(f"{t}:unknown_state")
                continue
            if tk2.status in (OrderStatus.CANCELED, OrderStatus.INVALID):
                acts.append(f"{t}:{tk2.status}")
                continue
            if any(o.id == tk2.order_id
                   for o in a.transactions.get_open_orders()):
                resp = tk2.cancel()
                self._canc_n += 1
                okc = resp is not None and resp.is_success
                acts.append(f"{t}:cancel_requested:"
                            f"{'ok' if okc else 'refused'}")
        # 3D-2R P0-4: the former symbol-keyed "stale order" cancel
        # loop is REMOVED. Catalyst only ever cancels orders it can
        # positively associate with its own batches (native order ids
        # recorded in the batch registries). Foreign, manual or
        # unknown-ownership orders on the same tickers are NEVER
        # cancelled by this controller; they are observed here and the
        # submission gate blocks on them (class 2c).
        res = self._sell_residue(it)
        a.log(f"CAT300_D4_REVIEW {a.time:%H:%M} {it.tag} state={it.state} "
              f"acts={';'.join(acts) if acts else 'none'} "
              f"residue={';'.join(res) if res else 'none'}")
        if res:
            # past T-3: no same-session submission; classify and let
            # next-session recovery own the residual
            a.log(f"CAT300_D4_REVIEW {a.time:%H:%M} {it.tag} residual "
                  f"deferred to next-session recovery")
            self._finalize(it, "review_residual")

    def _d4_final(self):
        a = self._a
        it = self._active
        if it is None:
            return
        tpv = a.portfolio.total_portfolio_value
        bad = []
        for t, w in (it.targets or {}).items():
            sec = a._securities[t]
            frac = (a.portfolio[sec.symbol].holdings_value / tpv
                    if tpv else 0.0)
            tol = 0.10 * max(w, 0.01)
            if abs(frac - w) > tol:
                bad.append(f"{t}:want={w:.2%} got={frac:.2%}")
        if not bad:
            a.log(f"CAT300_D4_FINAL {a.time:%H:%M} {it.tag} COMPLETE "
                  f"(reconciled within tolerance)")
            self._complete(it)
        else:
            a.log(f"CAT300_D4_FINAL {a.time:%H:%M} {it.tag} INCOMPLETE "
                  f"tolerance={';'.join(bad[:3])}")
            self._finalize(it, "final_tolerance")

    def _d4_post(self):
        a = self._a
        it = self._active
        if it is None:
            return
        a.log(f"CAT300_D4_POST {a.time:%Y-%m-%d %H:%M} {it.tag} "
              f"state={it.state} stage={it.stage} "
              f"holdings={self._holdings_str(a)}")

    # --------------------------------------------------- recovery
    def _ticket(self, oid):
        return self._a.transactions.get_order_ticket(oid)

    # --------------------------------------- P0-3/P0-5/R15 submission
    def _day_props(self):
        """3D-2R R15: explicit TimeInForce.DAY order properties for
        every regular-session market/limit submission (no MOC/MOO
        semantics; the frozen MOC research decision is NOT reopened)."""
        p = OrderProperties()
        p.time_in_force = TimeInForce.DAY
        return p

    def _submit_leg(self, a, it, t, sub, tag, limit_price=None):
        """3D-2R P0-3/P0-5: the SINGLE native submission entry point
        for every leg of a batch.

        P0-5: the pending replacement round is charged immediately
        BEFORE the first actual submission attempt (never refunded
        for gate-blocked legs; a round whose legs are all gate-blocked
        consumes no budget). Buys submitted later in the same round's
        drain consume no extra charge because the flag is cleared.
        P0-3: every attempt - ticket or unresolved intent - is
        recorded in the batch's append-only order registry.
        R15: order_properties request TimeInForce.DAY."""
        sym = a._securities[t].symbol
        if getattr(it, "pending_round", False):
            it.replacements = getattr(it, "replacements", 0) + 1
            it.pending_round = False
            a.log(f"CAT300_D4_BUDGET {a.time:%Y-%m-%d %H:%M} {it.tag} "
                  f"replacement_round={it.replacements} charged")
        props = self._day_props()
        try:
            if limit_price is not None:
                tk = a.limit_order(sym, sub, limit_price, tag=tag,
                                   order_properties=props)
            else:
                tk = a.market_order(sym, sub, tag=tag,
                                    order_properties=props)
        except Exception:
            it.orders.append((t, sub, None, tag))
            raise
        it.orders.append((t, sub, tk, tag))
        # 3D-2R R15: verify the native ticket actually carries DAY.
        tif = getattr(getattr(tk, "order_properties", None),
                      "time_in_force", None)
        if tif is not None:
            a.log(f"CAT300_D4_TIF {a.time:%H:%M} {it.tag} {t} "
                  f"{tag} tif={tif}")
        return tk

    # ------------------------------------------------- legacy stubs
    def _submit_stage_a_gate_blocked(self, it):
        pass

    def _recover(self, it, why):
        """Category-aware recovery: authoritative state read, native
        re-derivation of legs from ACTUAL holdings, per-leg D0-A
        gate, bounded budget. Returns orders submitted.

        3D-2R P0-3: ALL historical submission attempts (sells AND
        buys, original and replacement) are reconciled before any
        replacement decision; unknown outcomes are Category C (block,
        no resubmission against unknown state). The replacement
        round's legs are re-derived from actual holdings so a
        resolved original target is recovered without disturbing
        completed legs (R9: target recovery, minimal supersession).
        3D-2R P0-5: the budget is charged inside the submission
        choke point on the FIRST actual submission attempt of the
        round - never refunded for gate-blocked legs, never debited
        by a submission-record-count heuristic."""
        a = self._a
        self._rec_n += 1
        unknown = self._unknown_outcomes(it)
        if unknown:
            a.log(f"CAT300_D4_CATC {a.time:%Y-%m-%d %H:%M} {it.tag} "
                  f"unknown={';'.join(unknown)} category C: "
                  f"no resubmission against unknown state")
            self._state(it, "BLOCKED")
            self._retain(it)
            self._active = None
            return 0
        cut = self._cutoff_ts
        if cut is not None and cut.date() == a.time.date() \
                and a.time >= cut:
            a.log(f"CAT300_D4_RECOVER_DEFER {a.time:%H:%M} {it.tag} "
                  f"post_cutoff -> next-session recovery")
            return 0
        if getattr(it, "replacements", 0) >= self._budget:
            a.log(f"CAT300_D4_BUDGET {a.time:%H:%M} {it.tag} "
                  f"replacements={it.replacements} exhausted -> "
                  f"manual review")
            self._state(it, "MANUAL")
            self._active = None
            return 0
        it.pending_round = True
        sells, _buys = self._compute_legs(a, it.targets)
        it.sells = sells  # fresh legs from ACTUAL holdings
        it.buy_orders = []
        a.log(f"CAT300_D4_RECOVER {a.time:%Y-%m-%d %H:%M} {it.tag} "
              f"why={why} replacement={it.replacements} "
              f"legs={[(t, q) for t, q, _k in sells]}")
        self._submit_sells(it)
        self._drain()
        # 3D-2R P0-5: round accounting is evidence-based, not a
        # record-count heuristic. A round is "submitted" iff at least
        # one actual native submission attempt was charged (it.orders
        # registered a real ticket in this round).
        submitted = 1 if any(tk is not None
                             for _t, _q, tk in it.sells) else 0
        self._repl_n += submitted
        return submitted

    def _d4_morning(self):
        a = self._a
        it = self._active
        if it is None:
            # 3D-2R P0-1: recovery target = the latest retained
            # INCOMPLETE batch. A completed batch is released from the
            # registry, so a retained INCOMPLETE batch here means the
            # previous session ended without full completion (or a
            # BLOCKED batch whose tickets have since resolved).
            for cand in reversed(self._retained):
                if cand.state == "INCOMPLETE":
                    it = cand
                    # 3D-2R P0-1: RECLAIM the active slot. Without this,
                    # oev advancement (it = self._active), the drain and
                    # the review/final checkpoints would all skip the
                    # recovered batch: sells could submit but buys could
                    # never be placed and the batch would silently stall
                    # (residual lost-batch failure mode).
                    self._active = it
                    a.log(f"CAT300_D4_MORNING {a.time:%Y-%m-%d %H:%M} "
                          f"{it.tag} retained batch -> recovery target "
                          f"(active slot was released)")
                    break
        if it is None or it.date == a.time.date():
            return
        if it.state in ("COMPLETE", "SUPERSEDED", "MANUAL"):
            self._active = None
            return
        fresh = it.state != "BLOCKED"
        if it.state == "BLOCKED":
            # 3D-2R Category C: a blocked batch is NEVER auto-
            # resubmitted while any outcome is unknown; it is
            # re-observed each morning and escalates at the horizon.
            it.rec_days = getattr(it, "rec_days", 0) + 1
            self._rec_days += 1  # legacy global counter (report parity)
            if self._unknown_outcomes(it):
                if it.rec_days > self._horizon:
                    a.log(f"CAT300_D4_MORNING {a.time:%Y-%m-%d %H:%M} "
                          f"{it.tag} blocked horizon exceeded -> "
                          f"manual review")
                    self._state(it, "MANUAL")
                    self._active = None
                else:
                    a.log(f"CAT300_D4_MORNING {a.time:%Y-%m-%d %H:%M} "
                          f"{it.tag} blocked observed rec_days="
                          f"{it.rec_days} (no auto-resubmission)")
                return
            self._state(it, "INCOMPLETE")  # resolved: recoverable
        hr = getattr(a, "_live_hard_halt_reason", "")
        if hr:
            a.log(f"CAT300_D4_MORNING {a.time:%Y-%m-%d %H:%M} {it.tag} "
                  f"hard halt active, recovery withheld")
            return
        # 3D-2R R8: per-batch horizon, ONE increment per morning
        # (FIX: resolved-blocked path double-counted -> spurious
        # MANUAL at the horizon; B5, R-D4R-TESTS-2).
        if fresh:
            it.rec_days = getattr(it, "rec_days", 0) + 1
            self._rec_days += 1
        if it.rec_days > self._horizon:
            a.log(f"CAT300_D4_MORNING {a.time:%Y-%m-%d %H:%M} {it.tag} "
                  f"horizon {self._horizon} exceeded -> manual review")
            self._state(it, "MANUAL")
            self._active = None
            return
        # newer decisions already ran (09:45 _live_tick fires first);
        # if the batch survived them it still holds the ORIGINAL target
        it.date = a.time.date()  # fresh session context (disclosed)
        a.log(f"CAT300_D4_MORNING {a.time:%Y-%m-%d %H:%M} {it.tag} "
              f"recovery day {self._rec_days}/{self._horizon} "
              f"reason={it.reason}")
        submitted = self._recover(it, "next_session")
        if submitted == 0:
            a.log(f"CAT300_D4_MORNING {a.time:%Y-%m-%d %H:%M} {it.tag} "
                  f"no submission (see gate/category log)")

    # ------------------------------------------ supersession / priority
    def execute(self, targets, tag):
        a = self._a
        if tag.startswith("CAT300_CB_"):
            return super().execute(targets, tag)
        for (_t, tag2, _s) in self._queue:
            if tag2.startswith("CAT300_CB_") and \
                    tag == "CAT300_LIVE_MONTHLY":
                return super().execute(targets, tag)  # breaker priority
        it = self._active
        if it is not None and dict(targets) != dict(it.targets):
            while self._adv_q and self._adv_q[0][0] == it.bid:
                self._adv_q.popleft()
            self._state(it, "SUPERSEDED")
            it.reason = f"superseded_by_{tag}"
            self._active = None
            # 3D-2R P0-1/R9: a superseded batch is retained - its
            # identity and order registries stay attributable and its
            # open orders are NEVER blindly cancelled.
            self._retain(it)
            a.log(f"CAT300_D4_SUPERSEDE {a.time:%Y-%m-%d %H:%M} "
                  f"old={it.tag} new={tag} (old open orders NOT "
                  f"blindly cancelled; review owns them)")
        return super().execute(targets, tag)

    # ------------------------------------------ D0-D deferred drain
    def oev(self, oev):
        # 3D-2R R9: native events for retained (non-active) batches
        # are observable and attributable through the batch registries;
        # they are logged, never advanced (the drain only advances the
        # active batch, keyed on the unique batch id).
        self._retained_event(oev)
        run = self._adv_run
        self._adv_run = True  # no submission inside OnOrderEvent
        try:
            super().oev(oev)
        finally:
            self._adv_run = run
        if self._adv_q and not self._adv_run:
            self._adv_defer = True
            self._defer_n += 1

    def _retained_event(self, oev):
        """3D-2R R9: attribute a native order event to a retained
        (superseded/incomplete) batch when the active batch is not the
        owner. Log-only observability - no lifecycle advancement."""
        it = self._active
        if it is not None:
            for (_t, _q, tk) in it.sells:
                if tk is not None and tk.order_id == oev.order_id:
                    return  # active batch owns it
            for (_t, _q, tk) in it.buy_orders:
                if tk is not None and tk.order_id == oev.order_id:
                    return
        for cand in self._retained:
            if cand is it:
                continue
            for (_t, _q, tk, _tag) in getattr(cand, "orders", []):
                if tk is not None and tk.order_id == oev.order_id:
                    self._a.log(f"CAT300_D4_RETAINED_EVENT "
                                f"{self._a.time:%Y-%m-%d %H:%M} "
                                f"batch={cand.tag} state={cand.state} "
                                f"order_id={oev.order_id} "
                                f"status={oev.status}")
                    return

    def on_data(self, data):
        super().on_data(data)
        if self._adv_defer and not self._adv_run:
            self._adv_defer = False
            self._drain()

    # ------------------------------------------------------- reporting
    def report(self):
        super().report()
        a = self._a
        a.log("CAT300_D4_END states=" +
              ",".join(f"{k}:{v}" for k, v in self._states.items()) +
              f" recover_calls={self._rec_n} "
              f"replacements={self._repl_n} cancels={self._canc_n} "
              f"deferred_drains={self._defer_n} "
              f"retained={len(self._retained)}")

    def _d4_test_tick(self):
        if self._tests and not self._t0_done:
            self._t0_done = True
            # 3D-2R: d4r_tests=1 routes to the Phase 3D-2R suite
            # (port of the 7 archived checks + lifecycle/safety
            # suites); otherwise the Phase 3D-2 core suite runs.
            if str(self._a.get_parameter("d4r_tests", "")) == "1":
                from catalyst300_d4r_tests import run_tests as _rt
                _rt(self)
            else:
                from catalyst300_d4_tests import run_tests as _rt0
                _rt0(self)
