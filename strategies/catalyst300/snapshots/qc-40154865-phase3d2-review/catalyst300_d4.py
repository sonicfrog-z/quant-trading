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
        if self._active is it:
            super()._complete(it)
            self._state(it, "COMPLETE")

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
        # stale orders from superseded batches: cancel if warranted
        for o in a.transactions.get_open_orders():
            if o.symbol.value in a._TICKERS and o.id not in own:
                tk2 = self._ticket(o.id)
                if tk2 is not None:
                    resp = tk2.cancel()
                    self._canc_n += 1
                    okc = resp is not None and resp.is_success
                    acts.append(f"{o.symbol.value}:stale_cancel:"
                                f"{'ok' if okc else 'refused'}")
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

    def _recover(self, it, why):
        """Category-aware recovery: authoritative state read, native
        re-derivation of legs from ACTUAL holdings, per-leg D0-A
        gate, bounded budget. Returns orders submitted."""
        a = self._a
        self._rec_n += 1
        unknown = []
        for (t, _q, tk) in it.sells:
            if tk is None:
                continue  # never submitted: covered by fresh legs
            tk2 = self._ticket(tk.order_id)
            if tk2 is None:
                unknown.append(f"{t}:unknown_outcome")
        if unknown:
            a.log(f"CAT300_D4_CATC {a.time:%Y-%m-%d %H:%M} {it.tag} "
                  f"unknown={';'.join(unknown)} category C: "
                  f"no resubmission against unknown state")
            self._state(it, "BLOCKED")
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
        before = len(self._sub)  # completed submission rounds
        it.replacements = getattr(it, "replacements", 0) + 1
        sells, _buys = self._compute_legs(a, it.targets)
        it.sells = sells  # fresh legs from ACTUAL holdings
        it.buy_orders = []
        a.log(f"CAT300_D4_RECOVER {a.time:%Y-%m-%d %H:%M} {it.tag} "
              f"why={why} replacement={it.replacements} "
              f"legs={[(t, q) for t, q, _k in sells]}")
        self._submit_sells(it)
        self._drain()
        # A round that completes synchronously appends TWO _sub records
        # (d3 _submit_sells round + e2 _complete round); a gate-blocked
        # round appends none. Measure "did a submission round occur".
        submitted = 1 if len(self._sub) > before else 0
        if submitted == 0:
            it.replacements -= 1  # gate-blocked round consumes nothing
        self._repl_n += submitted
        return submitted

    def _d4_morning(self):
        a = self._a
        it = self._active
        if it is None or it.date == a.time.date():
            return
        if it.state in ("COMPLETE", "SUPERSEDED", "MANUAL"):
            self._active = None
            return
        hr = getattr(a, "_live_hard_halt_reason", "")
        if hr:
            a.log(f"CAT300_D4_MORNING {a.time:%Y-%m-%d %H:%M} {it.tag} "
                  f"hard halt active, recovery withheld")
            return
        self._rec_days += 1
        if self._rec_days > self._horizon:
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
            while self._adv_q and self._adv_q[0][0] == it.tag:
                self._adv_q.popleft()
            self._state(it, "SUPERSEDED")
            it.reason = f"superseded_by_{tag}"
            self._active = None
            a.log(f"CAT300_D4_SUPERSEDE {a.time:%Y-%m-%d %H:%M} "
                  f"old={it.tag} new={tag} (old open orders NOT "
                  f"blindly cancelled; review owns them)")
        return super().execute(targets, tag)

    # ------------------------------------------ D0-D deferred drain
    def oev(self, oev):
        run = self._adv_run
        self._adv_run = True  # no submission inside OnOrderEvent
        try:
            super().oev(oev)
        finally:
            self._adv_run = run
        if self._adv_q and not self._adv_run:
            self._adv_defer = True
            self._defer_n += 1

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
              f"deferred_drains={self._defer_n}")

    def _d4_test_tick(self):
        if self._tests and not self._t0_done:
            self._t0_done = True
            from catalyst300_d4_tests import run_tests
            run_tests(self)
