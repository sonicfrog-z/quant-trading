"""Phase 3D-1: Safe Execution Core (D0-A..D0-F + D2 event-driven
sequencing) as D3Controller(E2Controller).

Dispatch: main.py (mode e1a) instantiates D3Controller when d3=1.
Archived Phase 3C files are NOT modified.

Run modes (param d3_mode):
  r0: corrected historical E2 control - fixed Stage B window at T-3
      (bmc_{delay-2}) with all D0 corrections.
  r1: event-driven T-5 - Stage A sells at bmc_{delay} (15:55 ET
      normal), buys submitted from the fill-confirmation event loop
      as soon as every sell leg is FILLED (single-owner drain; no
      recursion inside OnOrderEvent).
  r2: event-driven T-10 (param e1_delay=10): Stage A at 15:50 ET
      normal, event-driven buys, provisional new-order cutoff at T-3.

D0 corrections implemented here:
  D0-A centralized pre-submission gate (_gate) on EVERY new order
      (Stage A sells, sell retries, residual sells, buys) with three
      distinguished classes:
        class 1 global prohibition (hard halt) - never bypassed,
            blocks ALL orders including risk-reducing sells;
        class 2 data/execution eligibility (D0-B sizing-price minute
            freshness, D0-C post-cutoff, foreign unresolved open
            orders);
        class 3 funding restriction on exposure-INCREASING orders
            only - a risk-reducing sell is never funding-gated.
      Mandatory regression d3_scen=halt_b: Stage A succeeds, a hard
      halt fires before Stage B, dependent buys = zero.
  D0-B execution-price freshness: per-ticker last minute-bar end
      time tracked from the RAW minute feed; a sizing price older
      than d3_max_age minutes (default 20) or from another session
      blocks the order (class 2). Submission evidence CAT300_D3_PXAGE
      records the actual timestamp age of the sizing price.
  D0-C provisional new-order cutoff at T-3: a daily cutoff marker is
      registered at bmc_2 (15:58 ET normal / 12:58 early close; one
      minute after the T-3 window event so the scheduled T-3 Stage B
      completes first). New orders at or after the marker block
      (class 2) and the batch finalizes SAFELY INCOMPLETE:
      submission eligibility ends, reconciliation of already
      submitted orders continues; submission eligibility is NOT
      treated as reconciliation.
  D0-D daily signal integrity: _feed override adds
      fill_forward=False to the ADJUSTED daily history request and
      censuses the sig month's FINAL tradeable session (missing
      final session = CAT300_D3_DAILY_INTEGRITY evidence; the
      fail-closed readiness checks keep gating decisions).
  D0-E actual-live entry protection: unchanged - main.py's
      _p3c_live_block runs before every dispatch and the research
      injections are fail-closed in catalyst300_live_tests.py.
      Verified in the report, not modified here.
  D0-F breaker consistency: a pending breaker batch in the queue has
      PRIORITY over registering a new monthly intent (the monthly
      decision is deferred and retries with the STORED decision -
      no signal recomputation, no FSM re-advance); completion and
      finalization log distinct identity records (processed signal,
      desired target, submitted quantities, confirmed holdings,
      completed rebalance).

D2 event-driven sequencing (12-step lifecycle, implemented on the
BatchIntent): register intent -> compute legs fresh -> submit sells
(confirm via authoritative ticket quantity_filled; duplicate FILLED
callbacks deduped by order id while multiple partial fills per id
remain supported) -> reconcile -> fresh buy sizing -> recheck guards
-> aggregate funding vs own funds (confirmed cash; margin is not own
funds) -> submit buys -> reconcile -> complete / safely-incomplete.
Advancement is single-owner: only the outermost frame drains the
advancement queue; nested fill callbacks enqueue only. Market orders
make NO execution-price guarantee (documented; fills are measured,
not assumed).
"""
from collections import deque

from AlgorithmImports import *

from catalyst300_e2 import E2Controller


class D3Controller(E2Controller):

    def __init__(self, algo):
        super().__init__(algo)
        a = self._a
        self._d3_mode = str(a.get_parameter("d3_mode", "r0"))
        self._d3_max_age = float(a.get_parameter("d3_max_age", "20"))
        self._d3_quiet = str(a.get_parameter("d3_quiet", "")) == "1"
        self._d3_scen = str(a.get_parameter("d3_scen", ""))
        self._adv_enabled = self._d3_mode in ("r1", "r2")
        self._px_ts = {}          # t -> datetime of last minute bar end
        self._gate_n = {"c1": 0, "c2": 0, "c3": 0}
        self._gate_eg = []        # first gate-block evidence lines
        self._adv_q = deque()     # advancement events (no recursion)
        self._adv_run = False     # single-owner drain flag
        self._cutoff_ts = None    # daily T-3 cutoff marker (bmc_2)
        self._pxage = []          # (ts, tag, t, age_min) sizing evidence
        self._ff_rej = 0          # missing-final-session census count
        self._haltd = False       # halt_b test fired once
        # test-matrix probe state (all inert unless d3_scen set)
        self._dup_ev = None       # dup_cb: captured sell-fill event
        self._dup_arm = False     # dup_cb: re-dispatch pending
        self._stale_done = False  # stale_px: poison once
        self._pco_done = False    # post_cutoff: poison once
        self._fx_done = False     # foreign_order: injected once
        self._ncs_done = False    # nocash_sell: forced once
        # 3D-2R P0-1: retained-batch registry. An INCOMPLETE/BLOCKED
        # batch keeps its identity, signal, targets, order identities
        # and budget; _d4_morning recovers from this registry when the
        # active slot was released (the lost-batch failure mode).
        self._retained = []
        q = a._securities["QQQ"].symbol
        a.schedule.on(a.date_rules.every_day(q),
                      a.time_rules.before_market_close(q, 2),
                      self._cutoff_fire)
        a.log(f"CAT300_D3_INIT mode={self._d3_mode} "
              f"max_age={self._d3_max_age:g}m scen={self._d3_scen!r} "
              f"delay={self._delay} stageA=bmc_{self._delay} "
              f"cutoff=bmc_2")

    # ------------------------------------------------- D0-B freshness
    def on_data(self, data):
        super().on_data(data)
        a = self._a
        if self._d3_scen == "foreign" and not self._fx_done \
                and a._securities["QQQ"].price > 0:
            self._fx_done = True
            sec = a._securities["QQQ"]
            a.limit_order(sec.symbol, 100,
                          round(sec.price * 0.5, 2), tag="D3_FOREIGN")
            a.log(f"CAT300_D3_TEST {a.time:%Y-%m-%d %H:%M} foreign "
                  f"open order injected (QQQ limit @50% px, never "
                  f"fills) - expect c2 foreign_open_order blocks")
        for t in a._TICKERS:
            sym = a._securities[t].symbol
            if data.bars.contains_key(sym):
                bar = data.bars[sym]
                # 3D-2R P0-6: a fill-forward bar is a subscription-gap
                # artifact carrying the stale consolidated price, not a
                # fresh observation - it must not refresh the
                # sizing-price timestamp (120s observation-age policy).
                if getattr(bar, "is_fill_forward", False):
                    continue
                self._px_ts[t] = bar.end_time

    def _px_fresh(self, t):
        a = self._a
        ts = self._px_ts.get(t)
        if ts is None:
            return False, -1.0
        age = (a.time - ts).total_seconds() / 60.0
        if age < 0.0 or age > self._d3_max_age:
            return False, age
        if ts.date() != a.time.date():
            return False, age
        return True, age

    # ------------------------------------------------------- D0-A gate
    def _gate(self, kind, t, qty, it, reducing):
        """D0-A centralized pre-submission gate. True = allow."""
        a = self._a
        # class 1: global prohibition - never bypassed; blocks every
        # order including risk-reducing sells.
        hr = getattr(a, "_live_hard_halt_reason", "")
        if hr:
            self._block("c1", kind, t, qty, f"hard_halt:{hr}", it)
            return False
        # class 2a: D0-C post-cutoff (submission eligibility). The
        # cutoff is per-batch-session: a batch created today is
        # eligible until today's bmc_2 marker; a batch still pending
        # on a LATER session is past its cutoff (no next-day orders).
        cut_today = (self._cutoff_ts is not None and
                     self._cutoff_ts.date() == a.time.date() and
                     a.time >= self._cutoff_ts)
        if it.date < a.time.date() or cut_today:
            self._block("c2", kind, t, qty, "post_cutoff", it)
            self._finalize(it, "post_cutoff")
            return False
        # class 2b: D0-B sizing-price minute freshness.
        ok, age = self._px_fresh(t)
        self._pxage.append((a.time, it.tag, t, age))
        if not ok:
            self._block("c2", kind, t, qty,
                        f"px_stale age={age:g}m", it)
            return False
        # class 2b-x (3D-2R R11): native exchange-calendar validation -
        # never submit outside the security's actual regular trading
        # session (early closes included). Test-mock securities without
        # an exchange object skip this class.
        ex = getattr(a._securities[t], "exchange", None)
        hours = getattr(ex, "hours", None)
        if hours is not None and not hours.is_open(a.time, False):
            self._block("c2", kind, t, qty,
                        f"exchange_closed {a.time:%H:%M}", it)
            return False
        # class 2c: unresolved open orders NOT owned by this batch.
        own = set()
        for (_t, _q, tk) in it.sells:
            if tk is not None:
                own.add(tk.order_id)
        for (_t, _q, tk) in it.buy_orders:
            if tk is not None:
                own.add(tk.order_id)
        # 3D-2R P0-3: registry-recorded attempts (incl. replacement
        # rounds) are also batch-owned.
        for (_t, _q, tk, _tag) in getattr(it, "orders", []):
            if tk is not None:
                own.add(tk.order_id)
        for o in a.transactions.get_open_orders():
            if o.symbol.value in a._TICKERS and o.id not in own:
                self._block("c2", kind, t, qty,
                            f"foreign_open_order {o.symbol.value}", it)
                return False
        # class 3: funding restriction ONLY on increasing orders.
        if not reducing:
            cost = abs(qty) * a._securities[t].price
            fric = (float(a._fee_bps) + float(a._slip_bps)) / 1.0e4
            need = cost * (1.0 + fric)
            if need > a.portfolio.cash:
                self._block("c3", kind, t, qty,
                            f"funding need={need:.2f} "
                            f"cash={a.portfolio.cash:.2f}", it)
                return False
        return True

    def _block(self, cls, kind, t, qty, why, it):
        self._gate_n[cls] += 1
        line = (f"CAT300_D3_BLOCK class={cls} kind={kind} {t} "
                f"qty={qty} why={why} batch={it.tag} stage={it.stage}")
        if len(self._gate_eg) < 12:
            self._gate_eg.append(line)
        self._a.log(line)

    # --------------------------------------------------- D0-C cutoff
    def _cutoff_fire(self):
        self._cutoff_ts = self._a.time

    def _finalize(self, it, why):
        a = self._a
        if self._active is not it:
            return
        self._active = None
        it.reason = why
        # 3D-2R P0-1: an incomplete batch is retained - identity,
        # signal, targets, order identities and budget survive for the
        # next-session recovery path; the active slot is released.
        self._retain(it)
        a.log(f"CAT300_D3_SAFELY_INCOMPLETE {a.time:%Y-%m-%d %H:%M} "
              f"{it.tag} reason={why} stage={it.stage} "
              f"confirmed={self._holdings_str(a)}")

    def _retain(self, it):
        """3D-2R P0-1: retained-batch registry (idempotent). An
        INCOMPLETE/BLOCKED batch keeps its identity, signal, targets,
        order identities and budget; the registry is the recovery
        source in _d4_morning when the active slot was released."""
        if not any(x is it for x in self._retained):
            self._retained.append(it)

    @staticmethod
    def _holdings_str(a):
        return ",".join(
            f"{t}:{a.portfolio[a._securities[t].symbol].quantity}"
            for t in sorted(a._TICKERS))

    # ---------------------------------------------- D0-F breaker order
    def execute(self, targets, tag):
        a = self._a
        if tag.startswith("CAT300_CB_"):
            return super().execute(targets, tag)
        for _t, tag2, _s in self._queue:
            if tag2.startswith("CAT300_CB_") and \
                    tag == "CAT300_LIVE_MONTHLY":
                a.log(f"CAT300_D3_CB_PRIORITY {a.time:%Y-%m-%d %H:%M} "
                      f"breaker_pending defer={tag}")
                return False
        return super().execute(targets, tag)

    # ------------------------------------- D2 advancement (single owner)
    def _drain(self):
        if self._adv_run:
            return   # nested frame: the owner drains at its level
        self._adv_run = True
        try:
            while self._adv_q:
                tag, kind = self._adv_q.popleft()
                it = self._active
                # 3D-2R R12: queue entries carry the batch's unique id
                # (never re-used across batches), so a late native event
                # can never be attributed to a different batch by tag
                # collision.
                if it is None or it.bid != tag:
                    continue   # stale event from a finished batch
                if kind == "b":
                    self._stage_b()
        finally:
            self._adv_run = False

    def oev(self, oev):
        if self._d3_scen == "dup" and self._dup_arm:
            self._dup_arm = False
            self._a.log(f"CAT300_D3_TEST {self._a.time:%Y-%m-%d %H:%M} "
                        f"dup_cb duplicate callback re-dispatched "
                        f"id={self._dup_ev.order_id} (expect dedupe)")
            self.oev(self._dup_ev)
        fresh = oev.status == OrderStatus.FILLED and \
            oev.order_id not in self._seen
        super().oev(oev)
        if fresh and self._adv_enabled:
            it = self._active
            # Enqueue advancement only for SELL fills of the active
            # batch's sell stage: fill_quantity < 0 excludes nested
            # BUY-fill frames (spurious events), the symbol check
            # excludes foreign fills, and the tag-carrying event lets
            # the drain drop anything stale. Ticket-level residue is
            # rechecked inside _stage_b (tickets lag at event time).
            if it is not None and it.stage == "B" and \
                    oev.fill_quantity < 0 and \
                    any(t == oev.symbol.value
                        for t, _q, _tk in it.sells):
                self._adv_q.append((it.bid, "b"))
                if self._d3_scen == "dup":
                    self._dup_ev = oev
                    self._dup_arm = True
        if not self._adv_run:
            self._drain()

    # ------------------------------------------------- Stage A (T-n)
    def _submit_sells(self, it):
        """D3 Stage A: per-leg D0-A gate; event-driven advancement.
        Stage B state is set BEFORE submission so fill confirmations
        enqueue advancement while the legs are in flight."""
        a = self._a
        first = True
        it.stage = "B"
        self._adv_run = True
        try:
            for t, qty, _tk in it.sells:
                sec = a._securities[t]
                sub = max(qty // 2, 1) if self._scen == "partial" \
                    else qty
                if not self._gate("sell", t, qty, it, reducing=True):
                    return
                if self._scen == "hang":
                    tk = self._submit_leg(a, it, t, -sub,
                                          "E2_HANG_SELL",
                                          limit_price=round(
                                              sec.price * 5.0, 2))
                else:
                    tk = self._submit_leg(a, it, t, -sub, "E2_SELL")
                it.sells = [(t2, q2, tk if t2 == t else k2)
                            for (t2, q2, k2) in it.sells]
                if first and self._scen == "rejected":
                    first = False
                    self._rej_id = tk.order_id
                    a.log(f"CAT300_E2_SYNTH injected rejected sell "
                          f"record {t} intended={qty} (the real "
                          f"market sell actually fills; the "
                          f"confirmation layer treats it as "
                          f"unresolved) - disclosed synthetic record")
            self._sub.append((a.time, it.tag, True))
            if not self._quiet:
                a.log(f"CAT300_E1_SUB {a.time:%Y-%m-%d %H:%M} {it.tag} "
                      f"ok=True stageA")
        finally:
            self._adv_run = False
        if self._adv_enabled:
            # r1/r2: synchronous backtest advancement - all sell
            # tickets are now substituted and filled, so the fresh
            # buy sizing runs in this same event frame (buys at
            # ~15:55, not the scheduled T-3 window). In live, the
            # residue check inside _stage_b defers to the async
            # fill events (oev -> drain).
            self._adv_run = True
            try:
                self._stage_b()
            finally:
                self._adv_run = False

    def _submit_stage_a_gate_blocked(self, it):
        pass

    # ------------------------------------------------- Stage B (T-3)
    def _stage_b(self):
        a = self._a
        self._cash_min = min(self._cash_min, a.portfolio.cash)
        it = self._active
        if it is None or it.stage not in ("A", "B", "B_DONE"):
            return
        if self._d3_scen == "halt_b" and not self._haltd:
            self._haltd = True
            a._live_halt("test: hard halt between stages")
            a.log(f"CAT300_D3_TEST {a.time:%Y-%m-%d %H:%M} halt_b "
                  f"fired batch={it.tag} stage={it.stage}")
            return
        if self._d3_scen == "post_cutoff" and not self._pco_done:
            self._pco_done = True
            self._cutoff_ts = a.time
            a.log(f"CAT300_D3_TEST {a.time:%Y-%m-%d %H:%M} post_cutoff "
                  f"marker forced to now batch={it.tag} "
                  f"stage={it.stage}")
        if it.stage == "A":
            # Stage-A submission was gated (stale px / cutoff); retry
            # the unsubmitted legs (tickets still None).
            self._retry_stage_a(it)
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
                if not self._q:
                    a.log(f"CAT300_E2_RESIDUAL {a.time:%Y-%m-%d %H:%M} "
                          f"{it.tag} extra_sells="
                          f"{[(t, q) for t, q, _k in sells]}")
                self._adv_run = True
                try:
                    for t, qty, _k in sells:
                        if not self._gate("residual_sell", t, qty,
                                          it, reducing=True):
                            return
                        tk = self._submit_leg(a, it, t, -qty,
                                              "E2_SELL")
                        it.sells.append((t, qty, tk))
                    res2 = self._sell_residue(it)
                finally:
                    self._adv_run = False
                self._drain()
                if res2:
                    a.log(f"CAT300_E2_INCOMPLETE "
                          f"{a.time:%Y-%m-%d %H:%M} {it.tag} "
                          f"unresolved_residual={res2}")
                    return
            if not self._q:
                a.log(f"CAT300_E2_CONFIRMED {a.time:%Y-%m-%d %H:%M} "
                      f"{it.tag} all sells filled "
                      f"cash={a.portfolio.cash:.2f} "
                      f"tpv={a.portfolio.total_portfolio_value:.2f}")
        self._stage_buys(it)

    def _retry_stage_a(self, it):
        a = self._a
        done = True
        self._adv_run = True
        try:
            for t, q, tk in list(it.sells):
                if tk is not None:
                    continue
                if not self._gate("sell_retry", t, q, it,
                                  reducing=True):
                    done = False
                    return
                tk = self._submit_leg(a, it, t, -q, "E2_SELL")
                it.sells = [(t2, q2, tk if t2 == t else k2)
                            for (t2, q2, k2) in it.sells]
            if all(tk is not None for _t, _q, tk in it.sells):
                it.stage = "B"
                self._sub.append((a.time, it.tag, True))
                if not self._quiet:
                    a.log(f"CAT300_E1_SUB {a.time:%Y-%m-%d %H:%M} "
                          f"{it.tag} ok=True stageA_retry")
            else:
                done = False
        finally:
            self._adv_run = False
        self._drain()

    # ------------------------------------------------- buys (D0-A gated)
    def _stage_buys(self, it):
        """Fresh sizing + funding verification + gated buy submission."""
        a = self._a
        sells, buys = self._compute_legs(a, it.targets)
        if sells:
            a.log(f"CAT300_E2_INCOMPLETE {a.time:%Y-%m-%d %H:%M} "
                  f"{it.tag} reason=residual_sell_needed "
                  f"{[(t, q) for t, q, _k in sells]}")
            return
        if not buys:
            self._complete(it)
            return
        # Buffer enforced ONCE inside native sizing; the aggregate
        # gate checks actual confirmed cash (pending proceeds are not
        # in cash; margin is not own funds) against sized cost plus
        # modeled friction.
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
        if self._d3_scen == "nocash_sell" and \
                it.tag == "CAT300_LIVE_MONTHLY" and \
                not self._ncs_done:
            self._ncs_done = True
            avail = avail * 0.5
            forced = " forced=true"
        if need > avail:
            it.reason = "insufficient_funding"
            a.log(f"CAT300_E2_INCOMPLETE {a.time:%Y-%m-%d %H:%M} "
                  f"{it.tag} reason=insufficient_funding "
                  f"need={need:.2f} avail={avail:.2f} "
                  f"cash={a.portfolio.cash:.2f} "
                  f"reserve={reserve:.2f}{forced} buys withheld "
                  f"(pending proceeds NOT counted; margin NOT own "
                  f"funds)")
            return
        if self._d3_scen == "stale_px" and it.tag == \
                "CAT300_LIVE_MONTHLY" and not self._stale_done:
            self._stale_done = True
            self._px_ts[buys[0][0]] = a.time - timedelta(minutes=30)
            a.log(f"CAT300_D3_TEST {a.time:%Y-%m-%d %H:%M} stale_px "
                  f"poisoned {buys[0][0]} (age 30m > max) - expect "
                  f"c2 px_stale block")
        self._adv_run = True
        try:
            for t, qty in buys:
                # D0-A class-3 per-order gate on the INCREASING leg
                # (rechecks fresh confirmed cash after each fill).
                if not self._gate("buy", t, qty, it, reducing=False):
                    return
                tk = self._submit_leg(a, it, t, qty, "E2_BUY")
                it.buy_orders.append((t, qty, tk))
            it.stage = "B_DONE"
            if not self._q:
                a.log(f"CAT300_E2_BUYS {a.time:%Y-%m-%d %H:%M} "
                      f"{it.tag} submitted={buys} need={need:.2f} "
                      f"avail={avail:.2f}")
            res = self._buy_residue(it)
        finally:
            self._adv_run = False
        self._drain()
        if not res:
            self._complete(it)
        else:
            a.log(f"CAT300_E2_INCOMPLETE {a.time:%Y-%m-%d %H:%M} "
                  f"{it.tag} buys_pending={res}")

    # ------------------------------------------- D0-D daily integrity
    def _feed(self):
        """09:35 ET: previous session's ADJUSTED closes with
        fill_forward=False (D0-D) + final-session census."""
        a = self._a
        if self._cs:
            self._cs.tick()
        if self._cap_date != a.time.date():
            self._cap_date = a.time.date()
            a._capture_day(a.time.date())
        n = 0
        sample = []
        for t, sec in a._securities.items():
            seen = set()
            last = None
            for bar in a.history[TradeBar](
                    sec.symbol, timedelta(days=5), Resolution.DAILY,
                    data_normalization_mode=DataNormalizationMode.
                    ADJUSTED, fill_forward=False):
                n += 1
                d = bar.end_time.date()
                # 3D-2R R13: a daily bar stamped with the CURRENT
                # session is an intraday partial, not a completed
                # close - it never enters signal state (ADJUSTED
                # closes feed signals, breaker and replay).
                if d == a.time.date():
                    continue
                seen.add(d)
                last = d
                ym = d.year * 100 + d.month
                c = float(bar.close)
                a._me_closes[t][ym] = c
                if d == a._me_last_session(t, ym):
                    a._me_obs[(t, ym)] = d
                a._live_bar_date[t] = d
                if t == "XLE" and (t not in self._fedd or
                                   d > self._fedd[t]):
                    self._fedd[t] = d
                    act = a._cb.on_close(c, a._regime_is_xle_full)
                    a._cb_active = a._cb.active
                    a._cb_act(act)
                if len(sample) < 9:
                    sample.append(f"{t}:{d}={c:.4f}")
            if last is not None and seen:
                ym = last.year * 100 + last.month
                ls = a._me_last_session(t, ym)
                # Census only windows that actually span the month's
                # final tradeable session (a 5-day window usually
                # does not reach month end).
                if ls is not None and ls not in seen and \
                        min(seen) <= ls <= a.time.date():
                    self._ff_rej += 1
                    a.log(f"CAT300_D3_DAILY_INTEGRITY "
                          f"{a.time.date()} {t} missing final "
                          f"session {ls} (no fill-forward)")
        self._feed_n += 1
        if n == 0:
            self._feed_empty += 1
        if self._feed_n == 1:
            a.log("CAT300_E1_FEED1 " + ";".join(sample))

    # -------------------------------------------------------- identity
    def _complete(self, it):
        if self._active is not it:
            return   # idempotence: reentrant frames must not double
        super()._complete(it)
        a = self._a
        sq = ", ".join(
            f"{t}:{sum(q for (t2, q, _k) in it.sells if t2 == t)}|"
            f"{sum(q for (t2, q, _k) in it.buy_orders if t2 == t)}"
            for t in sorted(a._TICKERS))
        a.log(f"CAT300_D3_ID {a.time:%Y-%m-%d %H:%M} {it.tag} "
              f"sig={it.sig} done=complete "
              f"desired={a._alloc_str(it.targets)} "
              f"submitted={sq} confirmed={self._holdings_str(a)}")

    def report(self):
        super().report()
        a = self._a
        a.log(f"CAT300_D3_END mode={self._d3_mode} "
              f"gates={self._gate_n['c1']}/{self._gate_n['c2']}/"
              f"{self._gate_n['c3']} adv_left={len(self._adv_q)} "
              f"ff_rej={self._ff_rej} pxage_n={len(self._pxage)}")
        for line in self._gate_eg:
            a.log(line)
        px = self._pxage
        px = px if len(px) <= 6 else px[:3] + px[-3:]
        for ts, tag, t, age in px:
            a.log(f"CAT300_D3_PXAGE {ts:%Y-%m-%d %H:%M} {tag} {t} "
                  f"age={age:.1f}m")
