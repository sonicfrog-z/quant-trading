"""Phase 3C E2: lightweight sell-then-confirm batch execution on top
of the E1 architecture (reviewer directive Phase 3C E1 Review /
Lightweight E2 Authorization, sections 4-6).

Design: decisions register a BatchIntent at 09:45 (markers advance at
decision time, exactly once, exactly as E1). Stage A (T-5 minutes
before the actual exchange close, same handler cadence as E1) checks
the fail-closed pre-submission gate, computes sell/buy legs from
NATIVE sizing (calculate_order_quantity) and submits ONLY sells.
Stage B (T-3 minutes before close) confirms every sell filled at full
intended quantity via native order tickets, reconciles native state
(open orders), re-sizes buys FRESH from current TPV/prices, verifies
funding (actual confirmed cash minus modeled transaction costs; the
buffer is enforced ONCE inside native sizing via
free_portfolio_value_percentage on calculate_order_quantity;
pending sell proceeds are NOT confirmed cash; margin buying power is
NOT own funds) and only then submits buys. If any condition fails the
batch stays ACTIVE and INCOMPLETE is reported - it never silently
modifies the allocation and never submits dependent buys.

Fault/scenario injection is controller-level and disclosed (e2_scen
param): hang / partial / rejected / late / dupcb / nocash / block.
No custom fill engine: scenarios either use native mechanics
(partial = real half-quantity sells; hang = real 5x-price resting
limits; nocash/block = one-time synthetic gate failure; dupcb =
re-invoked duplicate order-event) or inject synthetic pending-ticket
records at the confirmation layer (rejected, late).
"""
from AlgorithmImports import *

from catalyst300_e1 import E1Controller


# 3D-2R R12: unique batch-id sequence (never re-used across batches).
_BID_SEQ = [0]


class BatchIntent:
    """Directive-required DTO for the intended reduction batch."""

    def __init__(self, tag, sig, targets, date):
        self.tag = tag
        self.sig = sig
        self.targets = dict(targets)
        # 3D-2R P0-3/R8/R12: append-only native submission registry
        # (ticker, submitted_qty, ticket, tag) - the controller's own
        # record of every submission ATTEMPT including replacements;
        # per-batch recovery-day counter (bounded MANUAL horizon);
        # unique batch id (native event association, never re-used).
        self.orders = []
        self.rec_days = 0
        _BID_SEQ[0] += 1
        self.bid = "B%06d" % _BID_SEQ[0]
        # 3D-2R P0-5: replacement budget is charged on the FIRST actual
        # submission attempt of a round (inside the submission choke
        # point), never refunded for gate-blocked legs.
        # 3D-2R FIX: the counter is initialized here - _recover's
        # budget-gate log reads it directly, and a first-session
        # recovery of a fresh batch crashed on the missing attribute
        # (R-D4R-TESTS-1 fd19ecdb runtime error 2023-11-02).
        self.replacements = 0
        self.pending_round = False
        self.date = date
        self.stage = "A"      # A -> B -> (B_DONE) -> done/cleared
        self.reason = ""
        self.sells = []       # (ticker, intended_qty, order_ticket)
        self.buy_orders = []  # (ticker, intended_qty, order_ticket)


class E2Controller(E1Controller):

    def __init__(self, a):
        super().__init__(a)
        self._scen = str(a.get_parameter("e2_scen", ""))
        self._late_days = int(a.get_parameter("e2_late_days", "4"))
        self._need_mult = float(a.get_parameter("e2_need_mult", "0.5"))
        self._active = None   # BatchIntent or None
        self._seen = set()    # order ids whose FILLED was consumed
        self._rej_id = 0      # synthetic rejected-record ticket id
        self._dup_left = 1 if self._scen == "dupcb" else 0
        self._gate_block_done = self._scen != "block"
        self._nocash_done = self._scen != "nocash"
        self._n_int = 0
        self._n_done = 0
        # e2_quiet=1 drops verbose per-batch lines (INTENT/NOSELL/
        # RETRY/STAGEA/RESIDUAL/CONFIRMED/BUYS) for dense-log navlog
        # runs; default "" preserves full logging for all prior runs.
        self._q = str(a.get_parameter("e2_quiet", "")) == "1"
        db = max(self._delay - 2, 1)
        q = a._securities["QQQ"].symbol
        a.schedule.on(a.date_rules.every_day(q),
                      a.time_rules.before_market_close(q, db),
                      self._stage_b)
        a.log(f"CAT300_E2_INIT scen={self._scen} delay={self._delay} "
              f"stageA=bmc_{self._delay} stageB=bmc_{db} "
              f"buffer={a.get_parameter('buffer_pct', '0.01')}")

    # ------------------------------------------------------- execution
    def execute(self, targets, tag):
        """Deferral choke point: register a BatchIntent (decision
        consumed once). While a batch is active no new intent is
        registered and False is returned, so _live_decision does not
        advance any marker and retries with the stored decision
        inputs (no evolved-data substitution)."""
        a = self._a
        if self._active is not None:
            if tag.startswith("CAT300_CB_"):
                act = "trip" if "TRIP" in tag else "recover"
                a._cb_queued = act
                a.log(f"CAT300_E2_CB_DEFER {a.time:%Y-%m-%d} {act} "
                      f"batch={self._active.tag}")
            elif tag != self._active.tag or \
                    dict(targets) != self._active.targets:
                a.log(f"CAT300_E2_BUSY {a.time:%Y-%m-%d} new={tag} "
                      f"active={self._active.tag} "
                      f"stage={self._active.stage}")
            return False
        self._queue.append((dict(targets), tag, a._live_sig_done))
        a._desired = dict(targets)
        a._live_exec_day = a.time.date()
        self._dec.append((a.time, tag))
        if not self._quiet:
            a.log(f"CAT300_E1_DEC {a.time:%Y-%m-%d %H:%M} {tag}")
        return True

    # --------------------------------------------------- stage A (T-5)
    def _submit_due(self):
        a = self._a
        self._cash_min = min(self._cash_min, a.portfolio.cash)
        if not self._queue or self._active is not None:
            return   # an incomplete batch owns the book
        targets, tag, snap = self._queue.pop(0)
        ts0 = a.time
        it = BatchIntent(tag, snap, targets, a.time.date())
        self._active = it
        self._n_int += 1
        if self._cs:
            self._cs.pre(tag, targets)
        if self._cs and self._cs.should_hang(tag):
            # preserved E1 PROBE-4 mechanism (legacy dedicated run)
            self._cs.hang(targets, tag)
            it.stage = "HANG"
            self._sub.append((a.time, tag, True))
            a.log(f"CAT300_E1_SUB {ts0:%Y-%m-%d %H:%M} {tag} ok=True")
            return
        if not self._gate_block_done:
            self._gate_block_done = True
            self._rollback(it, "synthetic_gate_block", snap)
            return
        ok, why = a._live_allow_execution()
        if not ok:
            self._rollback(it, why, snap)
            return
        sells, buys = self._compute_legs(a, targets)
        it.sells = sells
        if not self._q:
            a.log(f"CAT300_E2_INTENT {a.time:%Y-%m-%d %H:%M} {tag} "
                  f"sig={snap} sells={[(t, q) for t, q, _ in sells]} "
                  f"buys={buys}")
        if not sells:
            if not self._q:
                a.log(f"CAT300_E2_NOSELL {a.time:%Y-%m-%d %H:%M} {tag} "
                      f"no-sell path: fresh sizing + funding only")
            self._stage_buys(it)
            if self._active is it and it.stage == "A":
                # Retry-not-lose: a no-sell batch that failed funding
                # (or developed a residual sell) must be retried by the
                # scheduled Stage B handler, which only processes
                # stage-B batches - without this the batch would sit
                # at stage A forever (S6 nocash defect).
                it.stage = "B"
                if not self._q:
                    a.log(f"CAT300_E2_RETRY {a.time:%Y-%m-%d %H:%M} {tag} "
                          f"stage A->B for daily Stage B retry")
            return
        self._submit_sells(it)
        if not self._q:
            a.log(f"CAT300_E2_STAGEA {a.time:%Y-%m-%d %H:%M} {tag} "
                  f"legs={len(it.sells)} stage={it.stage}")

    def _submit_sells(self, it):
        """Submit ONLY sell legs; record intent tickets BEFORE any
        buy exists (register-then-confirm lifecycle)."""
        a = self._a
        first = True
        for t, qty, _tk in it.sells:
            sec = a._securities[t]
            sub = max(qty // 2, 1) if self._scen == "partial" else qty
            if self._scen == "hang":
                tk = a.limit_order(sec.symbol, -sub,
                                   round(sec.price * 5.0, 2),
                                   tag="E2_HANG_SELL")
            else:
                tk = a.market_order(sec.symbol, -sub, tag="E2_SELL")
            it.sells = [(t2, q2, tk if t2 == t else k2)
                        for (t2, q2, k2) in it.sells]
            if first and self._scen == "rejected":
                first = False
                self._rej_id = tk.order_id
                a.log(f"CAT300_E2_SYNTH injected rejected sell record "
                      f"{t} intended={qty} (the real market sell "
                      f"actually fills; the confirmation layer treats "
                      f"it as unresolved) - disclosed synthetic record")
        it.stage = "B"
        self._sub.append((a.time, it.tag, True))
        if not self._quiet:
            a.log(f"CAT300_E1_SUB {a.time:%Y-%m-%d %H:%M} {it.tag} "
                  f"ok=True stageA")

    # --------------------------------------------------- stage B (T-3)
    def _stage_b(self):
        a = self._a
        self._cash_min = min(self._cash_min, a.portfolio.cash)
        it = self._active
        if it is None or it.stage not in ("B", "B_DONE"):
            return
        res = self._sell_residue(it)
        if res:
            a.log(f"CAT300_E2_INCOMPLETE {a.time:%Y-%m-%d %H:%M} "
                  f"{it.tag} stage={it.stage} unresolved_sells={res}")
            return
        oo = len(a.transactions.get_open_orders())
        if oo:
            a.log(f"CAT300_E2_BLOCK {a.time:%Y-%m-%d %H:%M} {it.tag} "
                  f"open_orders={oo} buys withheld")
            return
        if it.stage == "B":
            sells, _buys = self._compute_legs(a, it.targets)
            if sells:
                # fresh residual reductions (reductions first); they
                # fill synchronously in backtest, else the batch waits.
                if not self._q:
                    a.log(f"CAT300_E2_RESIDUAL {a.time:%Y-%m-%d %H:%M} "
                          f"{it.tag} extra_sells="
                          f"{[(t, q) for t, q, _k in sells]}")
                for t, qty, _k in sells:
                    tk = a.market_order(a._securities[t].symbol, -qty,
                                        tag="E2_SELL")
                    it.sells.append((t, qty, tk))
                res2 = self._sell_residue(it)
                if res2:
                    a.log(f"CAT300_E2_INCOMPLETE {a.time:%Y-%m-%d %H:%M} "
                          f"{it.tag} unresolved_residual={res2}")
                    return
            if not self._q:
                a.log(f"CAT300_E2_CONFIRMED {a.time:%Y-%m-%d %H:%M} {it.tag} "
                      f"all sells filled cash={a.portfolio.cash:.2f} "
                      f"tpv={a.portfolio.total_portfolio_value:.2f}")
        self._stage_buys(it)

    def _stage_buys(self, it):
        """Fresh sizing + funding verification + buy submission."""
        a = self._a
        sells, buys = self._compute_legs(a, it.targets)
        if sells:
            a.log(f"CAT300_E2_INCOMPLETE {a.time:%Y-%m-%d %H:%M} {it.tag} "
                  f"reason=residual_sell_needed "
                  f"{[(t, q) for t, q, _k in sells]}")
            return
        if not buys:
            self._complete(it)
            return
        # Buffer enforced ONCE inside native sizing: settings.
        # free_portfolio_value_percentage applies to
        # calculate_order_quantity (3B-2A fact), so subtracting a
        # buffer reserve here too double-counts and a full-weight
        # buy could NEVER pass (need exceeds avail by the friction
        # term). Gate checks actual confirmed cash (pending
        # proceeds are not in cash; margin is not own funds)
        # against sized cost + modeled friction.
        reserve = 0.0
        cost = 0.0
        for t, qty in buys:
            cost += abs(qty) * a._securities[t].price
        fric = (float(a._fee_bps) + float(a._slip_bps)) / 1.0e4
        need = cost * (1.0 + fric)
        avail = a.portfolio.cash
        forced = ""
        if self._scen == "nocash" and not self._nocash_done:
            self._nocash_done = True
            avail = avail * self._need_mult
            forced = " forced=true"
        if need > avail:
            it.reason = "insufficient_funding"
            a.log(f"CAT300_E2_INCOMPLETE {a.time:%Y-%m-%d %H:%M} {it.tag} "
                  f"reason=insufficient_funding need={need:.2f} "
                  f"avail={avail:.2f} cash={a.portfolio.cash:.2f} "
                  f"reserve={reserve:.2f}{forced} buys withheld "
                  f"(pending proceeds NOT counted; margin NOT own funds)")
            return
        for t, qty in buys:
            tk = a.market_order(a._securities[t].symbol, qty,
                                tag="E2_BUY")
            it.buy_orders.append((t, qty, tk))
        it.stage = "B_DONE"
        if not self._q:
            a.log(f"CAT300_E2_BUYS {a.time:%Y-%m-%d %H:%M} {it.tag} "
                  f"submitted={buys} need={need:.2f} avail={avail:.2f}")
        res = self._buy_residue(it)
        if not res:
            self._complete(it)
        else:
            a.log(f"CAT300_E2_INCOMPLETE {a.time:%Y-%m-%d %H:%M} {it.tag} "
                  f"buys_pending={res}")

    def _complete(self, it):
        a = self._a
        a._executed = dict(it.targets)
        if self._cs:
            self._cs.post(it.tag, it.targets)
        self._sub.append((a.time, it.tag, True))
        self._n_done += 1
        a.log(f"CAT300_E2_COMPLETE {a.time:%Y-%m-%d %H:%M} {it.tag} "
              f"sig={it.sig}")
        self._active = None

    def _rollback(self, it, why, snap):
        a = self._a
        a._live_sig_done = snap
        self._active = None
        self._sub.append((a.time, it.tag, False))
        a.log(f"CAT300_E2_BLOCK {a.time:%Y-%m-%d %H:%M} {it.tag} "
              f"reason={why} sig rolled back to {snap}")

    # ------------------------------------------------------- leg math
    def _compute_legs(self, a, targets):
        """Native deltas: calculate_order_quantity minus current
        holdings; missing target = full liquidation. Sells first
        (reductions first), deterministic ticker order."""
        sells = []
        buys = []
        for t in sorted(a._securities):
            sec = a._securities[t]
            cur = a.portfolio[sec.symbol].quantity
            w = targets.get(t)
            if w is None:
                dq = -cur
            else:
                dq = int(a.calculate_order_quantity(sec.symbol,
                                                    float(w)))
            if dq < 0:
                sells.append((t, -dq, None))
            elif dq > 0:
                buys.append((t, dq))
        return sells, buys

    def _sell_residue(self, it):
        """Remaining (unfilled) sell quantity per native order
        tickets, with the disclosed synthetic-record scenarios."""
        a = self._a
        out = []
        for (t, intended, tk) in it.sells:
            if tk is None:
                out.append(f"{t}:{intended}")
                continue
            if self._scen == "rejected" and tk.order_id == self._rej_id:
                out.append(f"{t}:synthetic_rejected_record")
                continue
            if self._scen == "late" and \
                    (a.time.date() - it.date).days < self._late_days:
                out.append(f"{t}:synthetic_late_unresolved")
                continue
            rem = intended - abs(tk.quantity_filled)
            if rem > 0:
                out.append(f"{t}:{rem}")
        return out

    def _buy_residue(self, it):
        out = []
        for (t, qty, tk) in it.buy_orders:
            rem = qty - abs(tk.quantity_filled)
            if rem > 0:
                out.append(f"{t}:{rem}")
        return out

    # --------------------------------------------------- fill tracking
    def oev(self, oev):
        if oev.status == OrderStatus.FILLED:
            if oev.order_id in self._seen:
                if self._scen == "dupcb":
                    self._a.log("CAT300_E2_DUPCB suppressed "
                                f"order={oev.order_id} duplicate "
                                f"callback deduped by order id")
                return
            self._seen.add(oev.order_id)
        super().oev(oev)
        if self._scen == "dupcb" and oev.status == OrderStatus.FILLED \
                and self._dup_left > 0:
            self._dup_left -= 1
            self.oev(oev)

    # ---------------------------------------------------------- report
    def report(self):
        super().report()
        a = self._a
        it = self._active
        pend = ""
        if it is not None:
            pend = (f" active={it.tag} stage={it.stage} "
                    f"reason={it.reason}")
        a.log(f"CAT300_E2_END intents={self._n_int} "
              f"completed={self._n_done} incomplete:{pend}")
