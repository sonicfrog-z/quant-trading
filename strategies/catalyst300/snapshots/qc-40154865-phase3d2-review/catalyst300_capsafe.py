"""Phase 3C E1 capital-safety instrumentation (reviewer directive
sections 4-6). Observational only: no order, sizing, or timing
changes. Activated by capsafe=1; owned by E1Controller. All lines
carry the CAPSAFE_ prefix - the quiet_log filter drops CAT300_LIVE_*
and CAT300_ORDER* but never CAPSAFE_.

Sampling bases (disclosed in the report):
- TICK (09:35 ET feed): samples the pure pre-submission check
  _live_allow_execution() and logs CAPSAFE_BLOCK only when blocked;
  surfaces the daily pause reasons that quiet_log suppresses.
- PRE/POST (T-delay submission handler, per queued entry): cash /
  TPV / margin used / open orders before and after the batch; POST
  verifies post-accounting sync (cash equal to the last fill's
  cash, ImmediateSettlement backtest).
- FILL (per FILLED OrderEvent, which fires synchronously inside the
  submission call - P3B-1 P4 fact).
- EOD (15:59 ET): daily snapshot; per-day lines only when cash<0;
  summary in report(). Early-close days mark after the 13:00 close
  (scheduled events are not market-hours-guarded - P3B-1 fact).

sell_hang probe (sell_hang=1, single use, DEDICATED run): replaces
the first batch on/after hang_date with sell legs as far-below-
market resting limit orders (never fill) and buy legs through the
native frozen sizing with liquidate=False. Reveals what native
sizing does when a required sell is unresolved (rejected vs
borrowed vs shrunk) and the fail-closed consequence of the resting
limits on subsequent submissions. This run deliberately diverges
from the canonical book.
"""
from AlgorithmImports import *
from datetime import datetime


class CapSafe:

    def __init__(self, a):
        self._a = a
        self._blocks = 0
        self._runs = []      # contiguous (start, end, reason, min_cash)
        self._fill = 0
        self._oe = 0
        self._last_oe_cash = None
        self._sync_ok = 0
        self._sync_bad = 0
        self._neg_eod = []
        self._eod_min = float("inf")
        self._margin_peak = 0.0
        self._shorts_max = 0
        self._oo_max = 0
        self._devs = []
        self._hang = str(a.get_parameter("sell_hang", "")) == "1"
        # capsafe_quiet=1 drops per-fill/per-batch lines (FILL/OE/
        # PRE/POST) for dense-log navlog runs; default preserves
        # full logging for all prior runs.
        self._q = str(a.get_parameter("capsafe_quiet", "")) == "1"
        self._hung = False
        self._hang_on = str(a.get_parameter("hang_date", "2025-06-02"))
        q = a._securities["QQQ"].symbol
        a.schedule.on(a.date_rules.every_day(q),
                      a.time_rules.at(15, 59), self._eod)
        a.log(f"CAT300_CAPSAFE_INIT hang={self._hang} hang_on={self._hang_on}")

    # ------------------------------------------------ 09:35 sample
    def tick(self):
        a = self._a
        ok, reason = a._live_allow_execution()
        if ok:
            return
        self._blocks += 1
        d = a.time.date()
        if self._runs and self._runs[-1][2] == reason \
                and (d - self._runs[-1][0]).days <= 40:
            s, e, r, mc = self._runs[-1]
            self._runs[-1] = (s, d, r, min(mc, a.portfolio.cash))
        else:
            self._runs.append((d, d, reason, a.portfolio.cash))
        a.log(f"CAPSAFE_BLOCK {a.time:%Y-%m-%d %H:%M} {reason} "
              f"cash={a.portfolio.cash:.2f}")

    # -------------------------------------------- submission hooks
    def pre(self, tag, targets):
        a = self._a
        oo = len(a.transactions.get_open_orders())
        self._oo_max = max(self._oo_max, oo)
        if self._q:
            return
        a.log(f"CAPSAFE_PRE {a.time:%Y-%m-%d %H:%M} {tag} "
              f"cash={a.portfolio.cash:.2f} "
              f"tpv={a.portfolio.total_portfolio_value:.2f} "
              f"margin={a.portfolio.total_margin_used:.2f} oo={oo}")

    def post(self, tag, targets):
        a = self._a
        oo = len(a.transactions.get_open_orders())
        tpv = a.portfolio.total_portfolio_value
        dev = 0.0
        for t, w in targets.items():
            hv = a.portfolio[a._securities[t].symbol].holdings_value
            aw = hv / tpv if tpv else 0.0
            dev = max(dev, abs(float(w) - aw))
        self._devs.append(dev)
        sync = self._last_oe_cash is not None \
            and abs(a.portfolio.cash - self._last_oe_cash) < 0.01
        self._sync_ok += 1 if sync else 0
        self._sync_bad += 0 if sync else 1
        self._margin_peak = max(self._margin_peak,
                                a.portfolio.total_margin_used)
        if self._q:
            return
        a.log(f"CAPSAFE_POST {a.time:%Y-%m-%d %H:%M} {tag} "
              f"cash={a.portfolio.cash:.2f} "
              f"margin={a.portfolio.total_margin_used:.2f} "
              f"oo={oo} maxdev={dev:.4f} sync={sync}")

    def oev(self, oev):
        if oev.status == OrderStatus.FILLED:
            self._fill += 1
            self._last_oe_cash = self._a.portfolio.cash
            if self._q:
                return
            self._a.log(f"CAPSAFE_FILL {self._a.time:%Y-%m-%d %H:%M} "
                        f"{oev.symbol.value} {oev.fill_quantity} "
                        f"@{oev.fill_price:.4f} "
                        f"cash={self._a.portfolio.cash:.2f} "
                        f"margin={self._a.portfolio.total_margin_used:.2f}")
        else:
            self._oe += 1
            if self._q:
                return
            self._a.log(f"CAPSAFE_OE {self._a.time:%Y-%m-%d %H:%M} "
                        f"{oev.symbol.value} {oev.status}")

    # -------------------------------------------------------- EOD
    def _eod(self):
        a = self._a
        cash = a.portfolio.cash
        self._eod_min = min(self._eod_min, cash)
        self._margin_peak = max(self._margin_peak,
                                a.portfolio.total_margin_used)
        sh = [t.symbol.value for t in a.portfolio.get_values()
              if t.quantity < 0]
        self._shorts_max = max(self._shorts_max, len(sh))
        oo = len(a.transactions.get_open_orders())
        self._oo_max = max(self._oo_max, oo)
        if cash < 0:
            self._neg_eod.append((a.time.date(), cash))
            a.log(f"CAPSAFE_EODNEG {a.time:%Y-%m-%d} cash={cash:.2f} "
                  f"margin={a.portfolio.total_margin_used:.2f} shorts={sh}")

    # ------------------------------------------------- hang probe
    def _d(self, s):
        return datetime.strptime(s, "%Y-%m-%d").date()

    def should_hang(self, tag):
        a = self._a
        return (self._hang and not self._hung
                and a.time.date() >= self._d(self._hang_on))

    def hang(self, targets, tag):
        """Single-use deterministic unresolved-sell probe."""
        a = self._a
        self._hung = True
        tpv = a.portfolio.total_portfolio_value
        buys = []
        for t, w in targets.items():
            sec = a._securities[t]
            s = sec.symbol
            cur = a.portfolio[s].quantity
            dq = int(float(w) * tpv / sec.price) - cur
            if dq > 0:
                buys.append((t, w))
        for t in list(a._securities):
            sec = a._securities[t]
            s = sec.symbol
            cur = a.portfolio[s].quantity
            tgt = targets.get(t)
            dq = (int(float(tgt) * tpv / sec.price) - cur
                  if tgt is not None else -cur)
            if dq < 0:
                lim = round(sec.price * 5, 2)
                a.limit_order(s, dq, lim, tag="HANG_SELL")
                a.log(f"CAPSAFE_HANG {a.time:%Y-%m-%d %H:%M} {tag} "
                      f"{t} sell {dq} resting limit {lim}")
        if buys:
            pts = [PortfolioTarget(a._securities[t].symbol, float(w))
                   for t, w in buys]
            a.set_holdings(pts, False)
        a.log(f"CAPSAFE_HANG_DONE {a.time:%Y-%m-%d %H:%M} {tag} "
              f"buys={[t for t, _ in buys]}")

    # ----------------------------------------------------- report
    def report(self):
        a = self._a
        da = sum(self._devs) / len(self._devs) if self._devs else 0.0
        dm = max(self._devs) if self._devs else 0.0
        a.log(f"CAPSAFE_SUM blocks={self._blocks} fills={self._fill} "
              f"oe_other={self._oe} sync_ok={self._sync_ok} "
              f"sync_bad={self._sync_bad} neg_eod={len(self._neg_eod)} "
              f"eod_min={self._eod_min:.2f} "
              f"margin_peak={self._margin_peak:.2f} "
              f"shorts_max={self._shorts_max} oo_max={self._oo_max} "
              f"dev_avg={da:.4f} dev_max={dm:.4f}")
        for s, e, r, mc in self._runs:
            a.log(f"CAPSAFE_RUN {s}..{e} {r} min_cash={mc:.2f}")
