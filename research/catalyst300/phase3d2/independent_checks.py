import ast
from pathlib import Path
from datetime import datetime,timedelta
from types import SimpleNamespace as N
from collections import deque
from enum import Enum
class OrderStatus(Enum):
 SUBMITTED=1; FILLED=2; CANCELED=3; INVALID=4; PARTIALLY_FILLED=5; CANCEL_PENDING=6
# Load unmodified controller class bodies, bypass LEAN-only imports and constructors.
for name in ('e1','e2','d3','d4'):
 p=Path(__file__).parent/f'catalyst300_{name}.py'
 tree=ast.parse(p.read_text()); tree.body=[n for n in tree.body if isinstance(n,ast.ClassDef)]
 exec(compile(tree,str(p),'exec'),globals())
class P(dict):
 cash=50000; total_portfolio_value=100000
 def __init__(self):super().__init__(QQQ=N(quantity=460,holdings_value=46000),XLE=N(quantity=0,holdings_value=0))
class Bars(dict):
 def contains_key(self,k):return k in self

def setup():
 c=D4Controller.__new__(D4Controller); calls=[]; logs=[]; orders=[]; tickets={}
 a=N(time=datetime(2023,5,1,15,58),_TICKERS=['QQQ','XLE'],_securities={t:N(symbol=t,price=100) for t in ('QQQ','XLE')},portfolio=P(),_live_hard_halt_reason='',_fee_bps=0,_slip_bps=2,_t5yie=None,_dgs3mo=None,_test_injected=True,log=logs.append)
 a._alloc_str=str; a.transactions=N(get_open_orders=lambda:list(orders),get_order_ticket=lambda i:tickets.get(i))
 c.__dict__.update(_a=a,_active=None,_states={},_scen='',_d3_scen='',_quiet=True,_q=True,_cs=None,_cash_min=1e9,_sub=[],_n_done=0,_adv_q=deque(),_adv_run=False,_adv_defer=False,_adv_enabled=True,_seen=set(),_fills=[],_gate_n={'c1':0,'c2':0,'c3':0},_gate_eg=[],_pxage=[],_px_ts={},_d3_max_age=2,_cutoff_ts=None,_budget=2,_rec_days=0,_horizon=2,_rec_n=0,_repl_n=0,_canc_n=0,_defer_n=0,_queue=[],_dec=[])
 def ticket(i,status=OrderStatus.SUBMITTED,filled=0,t='QQQ'):
  tk=N(order_id=i,status=status,quantity_filled=filled,symbol=N(value=t),cancel=lambda:(calls.append(('cancel',i)) or N(is_success=True)));tickets[i]=tk;return tk
 def mo(sym,qty,tag=''):
  calls.append(('market',sym,qty));return ticket(100+len(calls),OrderStatus.FILLED,abs(qty),sym)
 a.market_order=mo
 it=BatchIntent('CAT300_LIVE_MONTHLY',202304,{'QQQ':.5},a.time.date());it.state='PENDING';it.replacements=0;c._active=it
 return c,a,it,calls,orders,tickets,ticket

def check(name,test):
 try: print(name,test())
 except Exception as e: print(name,'ERROR',repr(e));raise

def lost():
 c,a,it,*_=setup(); c._finalize(it,'post_cutoff');a.time+=timedelta(days=1); c._d4_morning();return dict(state=it.state,active=c._active,recovery_calls=c._rec_n)
def complete():
 c,a,it,calls,orders,ts,tk=setup(); it.buy_orders=[('QQQ',40,tk(1))];orders.append(N(id=1,symbol=N(value='QQQ')));c._d4_final();return dict(state=it.state,active=c._active,open_orders=len(orders),filled=it.buy_orders[0][2].quantity_filled)
def foreign():
 c,a,it,calls,orders,ts,tk=setup();tk(9);orders.append(N(id=9,symbol=N(value='QQQ')));c._d4_review();return calls
def ff():
 c,a,it,*_=setup();c.on_data(N(bars=Bars(QQQ=N(end_time=a.time,is_fill_forward=True))));return c._px_fresh('QQQ')
def unknownbuy():
 c,a,it,calls,orders,ts,tk=setup(); a.time=a.time.replace(hour=9,minute=45);old=tk(8);del ts[8];it.buy_orders=[('QQQ',50,old)];c._px_ts['XLE']=a.time;c._px_ts['QQQ']=a.time;c._compute_legs=lambda a,t:([('XLE',10,None)],[]) if not calls else ([],[]);c._recover(it,'unknown_buy');return dict(calls=calls,buy_refs=len(it.buy_orders),state=it.state)
def budget():
 c,a,it,calls,orders,ts,tk=setup();c._px_ts['QQQ']=a.time;c._compute_legs=lambda a,t:([('QQQ',10,None),('XLE',10,None)],[]);c._recover(it,'partial_gate');return dict(calls=calls,replacements=it.replacements,round_log_count=len(c._sub))
def event():
 c,a,it,calls,orders,ts,tk=setup();a.time=a.time.replace(hour=15,minute=51);it.stage='B';t= tk(7,OrderStatus.FILLED,100);it.sells=[('QQQ',100,t)];c._compute_legs=lambda a,t:([],[('XLE',10)]) if not calls else ([],[]);c.oev(N(order_id=7,status=OrderStatus.FILLED,symbol=N(value='QQQ'),fill_quantity=-100,fill_price=100));before=list(calls);a.time+=timedelta(minutes=1);c.on_data(N(bars=Bars(QQQ=N(end_time=a.time),XLE=N(end_time=a.time))));return dict(during_callback=before,after_on_data=calls,state=it.state)
for n,f in [('lost_incomplete',lost),('false_complete',complete),('foreign_cancel',foreign),('fill_forward',ff),('unknown_buy',unknownbuy),('budget_refund',budget),('deferred_advance',event)]:check(n,f)
