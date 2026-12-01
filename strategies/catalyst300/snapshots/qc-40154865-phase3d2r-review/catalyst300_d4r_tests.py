# catalyst300_d4r_tests.py
"""Phase 3D-2R deterministic controller tests (method-level).

Port of the seven archived independent checks (GitHub commit
4b57b5d3 research/catalyst300/phase3d2/independent_checks.py) onto
the corrected 3D-2R code, plus lifecycle (suite B) and safety
(suite C) suites. Harness: __new__-built D4Controller with a
namespace algo; the only LEAN runtime dependency is AlgorithmImports
(OrderStatus / TimeInForce / OrderProperties).

Documented extensions vs the archived setup: _retained=[] injected
(P0-1 retention registry); mo()/lo() accept order_properties= (R15);
a.calculate_order_quantity mock so the REAL _compute_legs sizing
runs; d3 scen attrs (_haltd/_pco_done/_stale_done/_fx_done/
_ncs_done/_dup_arm/_dup_ev/_dup_left/_rej_id/_late_days/_need_mult/
_nocash_done/_cap_date) injected for _stage_b/_stage_buys
compatibility (short-circuit guards reference them).

Dispatch: d4 _d4_test_tick routes d4r_tests=1 -> run_tests(controller).
Windowing param d4r_suite: "" = all, else "a" / "b" / "c".
"""
from collections import deque
from datetime import datetime, timedelta

from AlgorithmImports import OrderStatus, OrderProperties, TimeInForce

from catalyst300_d4 import D4Controller
from catalyst300_e2 import BatchIntent


class N:
    def __init__(self, **kw):
        self.__dict__.update(kw)


class P(dict):
    cash = 50000
    total_portfolio_value = 100000


class Bars(dict):
    def contains_key(self, k):
        return dict.__contains__(self, k)


class _Seq:
    """Stub for _compute_legs: returns queued outputs, then ([], [])."""
    def __init__(self, outs):
        self.outs = list(outs)

    def __call__(self, *args):
        return self.outs.pop(0) if self.outs else ([], [])


def setup():
    tickets = {}
    calls = []
    logs = []

    def tk(i, status=OrderStatus.SUBMITTED, filled=0, t='QQQ'):
        t2 = N(order_id=i, status=status, quantity_filled=filled,
               symbol=N(value=t),
               cancel=lambda: (calls.append(('cancel', i)) or
                               N(is_success=True)))
        tickets[i] = t2
        return t2

    def mo(sym, qty, tag='', order_properties=None):
        calls.append(('market', sym, qty))
        # the fill updates the book so the REAL _compute_legs used
        # by _audit_complete sees post-fill holdings (B1 finding:
        # a fill that leaves holdings unchanged is correctly
        # rejected as a residual by the audit predicate).
        h = a.portfolio[sym]
        h.quantity = h.quantity + qty
        h.holdings_value = h.quantity * 100
        return tk(100 + len(calls), OrderStatus.FILLED, abs(qty), sym)

    def lo(sym, qty, limit_price, tag='', order_properties=None):
        calls.append(('limit', sym, qty))
        return tk(100 + len(calls), OrderStatus.SUBMITTED, 0, sym)

    a = N(time=datetime(2023, 5, 1, 15, 58),
          _TICKERS=['QQQ', 'XLE'],
          _securities={t: N(symbol=t, price=100)
                       for t in ('QQQ', 'XLE')},
          portfolio=P(QQQ=N(quantity=460, holdings_value=46000),
                      XLE=N(quantity=0, holdings_value=0)),
          _live_hard_halt_reason='', _fee_bps=0, _slip_bps=2,
          _t5yie=None, _dgs3mo=None, _test_injected=True,
          _capture_day=lambda d: None,
          market_order=mo, limit_order=lo,
          # LEAN semantics: the quantity that MOVES the holding to
          # the target percent (delta vs current, negative = reduce),
          # at the mock's fixed $100 price (B1 finding: a static
          # target-shares stub never nets holdings).
          calculate_order_quantity=lambda sym, w: int(
              round(float(w) * a.portfolio.total_portfolio_value
                    / 100.0)) - a.portfolio[sym].quantity,
          log=logs.append)
    a._alloc_str = str
    orders = []
    a.transactions = N(get_open_orders=lambda: list(orders),
                       get_order_ticket=lambda i: tickets.get(i))
    c = D4Controller.__new__(D4Controller)
    c.__dict__.update(
        _a=a, _active=None, _states={}, _scen='', _d3_scen='',
        _quiet=True, _q=True, _cs=None, _cash_min=1e9, _sub=[],
        _n_done=0, _adv_q=deque(), _adv_run=False, _adv_defer=False,
        _adv_enabled=True, _seen=set(), _fills=[],
        _gate_n={'c1': 0, 'c2': 0, 'c3': 0}, _gate_eg=[],
        _pxage=[], _px_ts={}, _d3_max_age=2, _cutoff_ts=None,
        _budget=2, _rec_days=0, _horizon=2, _rec_n=0, _repl_n=0,
        _canc_n=0, _defer_n=0, _queue=[], _dec=[],
        # 3D-2R P0-1: retention registry (archived harness predates it)
        _retained=[],
        # d3 scen guards (short-circuited with _d3_scen == '')
        _haltd=False, _pco_done=False, _stale_done=False,
        _fx_done=False, _ncs_done=False, _dup_arm=False,
        _dup_ev=None, _dup_left=0, _rej_id=-1, _late_days=0,
        _need_mult=0.5, _nocash_done=False, _cap_date=None,
        _tests=True, _t0_done=False, _pre_ok=True)
    it = BatchIntent('CAT300_LIVE_MONTHLY', 202304, {'QQQ': 0.5},
                     a.time.date())
    it.state = 'PENDING'
    it.replacements = 0
    c._active = it
    return c, a, it, calls, logs, tickets, orders, tk


# ------------------------------------------------------------ SUITE A
# The seven archived checks, ported with corrected-outcome assertions.
def a_lost():
    c, a, it, calls, logs, tickets, orders, tk = setup()
    c._finalize(it, 'post_cutoff')
    a.time += timedelta(days=1)
    c._d4_morning()
    # d4's _submit_sells override sets the directive lifecycle state
    # SELLING (in-flight) - the archived check's concern (batch not
    # lost: found, reclaimed, recovery attempted) is asserted by
    # rec/owned/retained; state SELLING is the CORRECT outcome.
    return dict(rec=c._rec_n, owned=(c._active is it),
                state=it.state, retained=(it in c._retained))


def a_complete():
    c, a, it, calls, logs, tickets, orders, tk = setup()
    it.buy_orders = [('QQQ', 40, tk(1))]
    orders.append(N(id=1, symbol=N(value='QQQ')))
    c._d4_final()
    return dict(state=it.state, released=(c._active is None),
                open=len(orders),
                filled=it.buy_orders[0][2].quantity_filled,
                audited=it.reason.startswith('complete_audit'))


def a_foreign():
    c, a, it, calls, logs, tickets, orders, tk = setup()
    tk(9)
    orders.append(N(id=9, symbol=N(value='QQQ')))
    c._d4_review()
    return dict(cancels=len(calls))


def a_ff():
    c, a, it, calls, logs, tickets, orders, tk = setup()
    c.on_data(N(bars=Bars(
        QQQ=N(end_time=a.time, is_fill_forward=True))))
    ok, _age = c._px_fresh('QQQ')
    return dict(fresh=ok)


def a_unknownbuy():
    c, a, it, calls, logs, tickets, orders, tk = setup()
    a.time = a.time.replace(hour=9, minute=45)
    old = tk(8)
    del tickets[8]
    it.buy_orders = [('QQQ', 50, old)]
    c._px_ts['QQQ'] = a.time
    c._px_ts['XLE'] = a.time
    c._compute_legs = _Seq([([('XLE', 10, None)], [])])
    c._recover(it, 'unknown_buy')
    return dict(submitted=c._repl_n, calls=len(calls),
                buy_refs=len(it.buy_orders), state=it.state,
                released=(c._active is None))


def a_budget():
    c, a, it, calls, logs, tickets, orders, tk = setup()
    c._px_ts['QQQ'] = a.time
    c._compute_legs = _Seq([([('QQQ', 10, None), ('XLE', 10, None)],
                              [])])
    c._recover(it, 'partial_gate')
    return dict(replacements=it.replacements, calls=len(calls),
                sub=len(c._sub))


def a_event():
    c, a, it, calls, logs, tickets, orders, tk = setup()
    a.time = a.time.replace(hour=15, minute=51)
    c._px_ts['QQQ'] = a.time
    c._px_ts['XLE'] = a.time
    it.stage = 'B'
    it.sells = [('QQQ', 100, tk(7, OrderStatus.FILLED, 100))]
    c._compute_legs = _Seq([([], [('XLE', 10)]), ([], [('XLE', 10)])])
    c.oev(N(order_id=7, status=OrderStatus.FILLED,
            symbol=N(value='QQQ'), fill_quantity=-100,
            fill_price=100))
    during = list(calls)
    a.time += timedelta(minutes=1)
    c.on_data(N(bars=Bars(QQQ=N(end_time=a.time),
                          XLE=N(end_time=a.time))))
    return dict(during=len(during), after=len(calls),
                state=it.state, released=(c._active is None),
                done=c._n_done)


# ------------------------------------------------------------ SUITE B
def b1_fullpath():
    c, a, it, calls, logs, tickets, orders, tk = setup()
    c._px_ts['QQQ'] = a.time
    c._px_ts['XLE'] = a.time
    it.targets = {'QQQ': 0.4}
    c._submit_sells(it)
    return dict(state=it.state, calls=len(calls), done=c._n_done)


def b2_roundcharge():
    c, a, it, calls, logs, tickets, orders, tk = setup()
    it.pending_round = True
    c._submit_leg(a, it, 'QQQ', -10, 'E2_SELL')
    c._submit_leg(a, it, 'XLE', -10, 'E2_SELL')
    return dict(replacements=it.replacements, calls=len(calls),
                pending=it.pending_round, orders=len(it.orders))


def b3_budgetexh():
    c, a, it, calls, logs, tickets, orders, tk = setup()
    it.replacements = 2
    c._compute_legs = _Seq([([('QQQ', 10, None)], [])])
    c._recover(it, 'partial_gate')
    return dict(state=it.state, released=(c._active is None),
                calls=len(calls))


def b4_horizon():
    c, a, it, calls, logs, tickets, orders, tk = setup()
    a.time += timedelta(days=1)
    it.rec_days = 3
    c._d4_morning()
    return dict(state=it.state, released=(c._active is None),
                calls=len(calls))


def b5_blockedresolve():
    c, a, it, calls, logs, tickets, orders, tk = setup()
    old = tk(8)
    del tickets[8]
    it.buy_orders = [('QQQ', 50, old)]
    it.state = 'BLOCKED'
    a.time += timedelta(days=1)
    c._d4_morning()
    s1 = it.state
    tickets[8] = old
    a.time += timedelta(days=1)
    c._d4_morning()
    return dict(state1=s1, state2=it.state, calls=len(calls))


def b6_retainidem():
    c, a, it, calls, logs, tickets, orders, tk = setup()
    c._retain(it)
    c._retain(it)
    return dict(n=len(c._retained))


def b7_release():
    c, a, it, calls, logs, tickets, orders, tk = setup()
    c._retain(it)
    c._release(it)
    return dict(n=len(c._retained))


def b8_supersede():
    import catalyst300_d3 as d3m
    c, a, it, calls, logs, tickets, orders, tk = setup()
    c._adv_q.append((it.bid, 'b'))
    orig = d3m.D3Controller.execute
    d3m.D3Controller.execute = lambda self, tg, tag: None
    try:
        c.execute({'QQQ': 0.6}, 'CAT300_LIVE_MONTHLY')
    finally:
        d3m.D3Controller.execute = orig
    return dict(state=it.state, retained=(it in c._retained),
                q=len(c._adv_q), released=(c._active is None))


def b9_bids():
    out = []
    for i in range(3):
        it = BatchIntent('CAT300_LIVE_MONTHLY', 202304 + i,
                         {'QQQ': 0.5}, datetime(2023, 5, 1).date())
        out.append(it.bid)
    return dict(uniq=len(set(out)), fmt=sum(b.startswith('B')
                                            for b in out))


def b10_stagea():
    c, a, it, calls, logs, tickets, orders, tk = setup()
    c._px_ts['QQQ'] = a.time
    c._px_ts['XLE'] = a.time
    it.stage = 'A'
    it.sells = [('QQQ', 50, None)]
    c._stage_b()
    return dict(calls=len(calls), stage=it.stage, sub=len(c._sub))


# ------------------------------------------------------------ SUITE C
def _stubsell():
    return _Seq([([('QQQ', 10, None)], [])])


def c1_halt():
    c, a, it, calls, logs, tickets, orders, tk = setup()
    a._live_hard_halt_reason = 'test_halt'
    c._px_ts['QQQ'] = a.time
    c._px_ts['XLE'] = a.time
    c._compute_legs = _stubsell()
    c._submit_sells(it)
    return dict(calls=len(calls), state=it.state)


def c2_cutoff():
    c, a, it, calls, logs, tickets, orders, tk = setup()
    c._cutoff_ts = a.time
    a.time += timedelta(minutes=1)
    c._compute_legs = _stubsell()
    c._submit_sells(it)
    return dict(calls=len(calls), state=it.state, reason=it.reason)


def c3_nextday():
    c, a, it, calls, logs, tickets, orders, tk = setup()
    a.time += timedelta(days=1)
    c._compute_legs = _stubsell()
    c._submit_sells(it)
    return dict(calls=len(calls), state=it.state, reason=it.reason)


def c4_pxstale():
    c, a, it, calls, logs, tickets, orders, tk = setup()
    c._compute_legs = _stubsell()
    c._submit_sells(it)
    return dict(calls=len(calls))


def c5_exchclosed():
    c, a, it, calls, logs, tickets, orders, tk = setup()
    for sec in a._securities.values():
        sec.exchange = N(hours=N(is_open=lambda t, ext: False))
    c._px_ts['QQQ'] = a.time
    c._px_ts['XLE'] = a.time
    c._compute_legs = _stubsell()
    c._submit_sells(it)
    return dict(calls=len(calls))


def c6_foreignoo():
    c, a, it, calls, logs, tickets, orders, tk = setup()
    orders.append(N(id=9, symbol=N(value='QQQ')))
    c._px_ts['QQQ'] = a.time
    c._px_ts['XLE'] = a.time
    c._compute_legs = _stubsell()
    c._submit_sells(it)
    return dict(calls=len(calls))


def c7_ownreg():
    c, a, it, calls, logs, tickets, orders, tk = setup()
    it.orders = [('QQQ', -10, tk(101), 'E2_SELL')]
    c._px_ts['QQQ'] = a.time
    c._px_ts['XLE'] = a.time
    c._compute_legs = _stubsell()
    c._submit_sells(it)
    return dict(calls=len(calls))


def c8_funding():
    c, a, it, calls, logs, tickets, orders, tk = setup()
    a.portfolio.cash = 100
    c._px_ts['QQQ'] = a.time
    c._px_ts['XLE'] = a.time
    c._submit_sells(it)
    return dict(calls=len(calls), reason=it.reason,
                state=it.state)


def c9_defer():
    c, a, it, calls, logs, tickets, orders, tk = setup()
    it.stage = 'B'
    it.sells = [('QQQ', 100, tk(7, OrderStatus.FILLED, 100))]
    c.oev(N(order_id=7, status=OrderStatus.FILLED,
            symbol=N(value='QQQ'), fill_quantity=-100,
            fill_price=100))
    return dict(during=len(calls), defer=c._adv_defer,
                defers=c._defer_n, q=len(c._adv_q))


def c10_staleq():
    c, a, it, calls, logs, tickets, orders, tk = setup()
    c._adv_q.append(('B999999', 'b'))
    c._drain()
    return dict(q=len(c._adv_q), calls=len(calls), done=c._n_done)


def c11_retainedev():
    c, a, it, calls, logs, tickets, orders, tk = setup()
    old = BatchIntent('CAT300_LIVE_OLD', 202303, {'QQQ': 0.5},
                      datetime(2023, 4, 1).date())
    old.state = 'INCOMPLETE'
    old.orders = [('QQQ', -100, tk(50, OrderStatus.FILLED, 100),
                   'E2_SELL')]
    c._retain(old)
    c.oev(N(order_id=50, status=OrderStatus.FILLED,
            symbol=N(value='QQQ'), fill_quantity=-100,
            fill_price=100))
    ev = any('RETAINED_EVENT' in ln for ln in logs)
    return dict(ev=ev, calls=len(calls), done=c._n_done)


SUITES = {
    'a': [('A-LOST', a_lost,
           dict(rec=1, owned=True, state='SELLING',
                retained=True)),
          ('A-COMPLETE', a_complete,
           dict(state='INCOMPLETE', released=True, open=1,
                filled=0, audited=True)),
          ('A-FOREIGN', a_foreign, dict(cancels=0)),
          ('A-FF', a_ff, dict(fresh=False)),
          ('A-UNKNOWNBUY', a_unknownbuy,
           dict(submitted=0, calls=0, buy_refs=1, state='BLOCKED',
                released=True)),
          ('A-BUDGET', a_budget,
           dict(replacements=1, calls=1, sub=0)),
          ('A-EVENT', a_event,
           dict(during=0, after=1, state='COMPLETE', released=True,
                done=1))],
    'b': [('B1-FULLPATH', b1_fullpath,
           dict(state='COMPLETE', calls=1, done=1)),
          ('B2-ROUNDCHARGE', b2_roundcharge,
           dict(replacements=1, calls=2, pending=False, orders=2)),
          ('B3-BUDGETEXH', b3_budgetexh,
           dict(state='MANUAL', released=True, calls=0)),
          ('B4-HORIZON', b4_horizon,
           dict(state='MANUAL', released=True, calls=0)),
          ('B5-BLOCKEDRESOLVE', b5_blockedresolve,
           dict(state1='BLOCKED', state2='SELLING', calls=0)),
          ('B6-RETAINIDEM', b6_retainidem, dict(n=1)),
          ('B7-RELEASE', b7_release, dict(n=0)),
          ('B8-SUPERSEDE', b8_supersede,
           dict(state='SUPERSEDED', retained=True, q=0,
                released=True)),
          ('B9-BIDS', b9_bids, dict(uniq=3, fmt=3)),
          ('B10-STAGEA', b10_stagea,
           dict(calls=1, stage='B', sub=1))],
    'c': [('C1-HALT', c1_halt, dict(calls=0, state='BLOCKED')),
          ('C2-CUTOFF', c2_cutoff,
           dict(calls=0, state='INCOMPLETE', reason='post_cutoff')),
          ('C3-NEXTDAY', c3_nextday,
           dict(calls=0, state='INCOMPLETE', reason='post_cutoff')),
          ('C4-PXSTALE', c4_pxstale, dict(calls=0)),
          ('C5-EXCHCLOSED', c5_exchclosed, dict(calls=0)),
          ('C6-FOREIGNOO', c6_foreignoo, dict(calls=0)),
          ('C7-OWNREG', c7_ownreg, dict(calls=1)),
          ('C8-FUNDING', c8_funding,
           dict(calls=0, reason='insufficient_funding')),
          ('C9-DEFER', c9_defer,
           dict(during=0, defer=True, defers=1, q=1)),
          ('C10-STALEQ', c10_staleq, dict(q=0, calls=0, done=0)),
          ('C11-RETAINEDEV', c11_retainedev,
           dict(ev=True, calls=0, done=0))],
}


def run_tests(c):
    a = c._a
    suite = str(a.get_parameter('d4r_suite', ''))
    keys = sorted(SUITES) if not suite else [suite]
    tests = [(k, n, f, e) for k in keys
             for (n, f, e) in SUITES[k]]
    a.log(f'CAT300_D4R_INIT suite={suite or "all"} '
          f'tests={len(tests)}')
    failed = 0
    for k, name, fn, exp in tests:
        try:
            obs = fn()
            bad = [f'{kk}:want={exp[kk]}:got={obs.get(kk)}'
                   for kk in exp if obs.get(kk) != exp[kk]]
            if bad:
                failed += 1
                a.log(f'CAT300_D4R {k} {name} FAIL '
                      f'{";".join(bad)}')
            else:
                a.log(f'CAT300_D4R {k} {name} PASS')
        except Exception as ex:
            failed += 1
            a.log(f'CAT300_D4R {k} {name} FAIL exception={type(ex)}'
                  f'.__name__ ex={ex}')
    a.log(f'CAT300_D4R_DONE a=7 b=10 c=11 failed={failed}')
