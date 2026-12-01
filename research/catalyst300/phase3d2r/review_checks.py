"""Independent mock tests against actual exported controller classes, no LEAN runtime."""
import ast, sys, types
from pathlib import Path
from datetime import datetime,timedelta
from collections import deque
from enum import Enum
class OrderStatus(Enum):
 SUBMITTED=1; FILLED=2; CANCELED=3; INVALID=4; PARTIALLY_FILLED=5; CANCEL_PENDING=6
class OrderProperties: pass
class TimeInForce: DAY='DAY'
mod=types.ModuleType('AlgorithmImports');mod.OrderStatus=OrderStatus;mod.OrderProperties=OrderProperties;mod.TimeInForce=TimeInForce;sys.modules[mod.__name__]=mod
for name in ('e1','e2','d3','d4'):
 p=Path(__file__).parent/f'catalyst300_{name}.py';tree=ast.parse(p.read_text());tree.body=[n for n in tree.body if isinstance(n,ast.ClassDef)]
 globals()['_BID_SEQ']=[0] if name=='e2' else globals().get('_BID_SEQ',[0]);exec(compile(tree,str(p),'exec'),globals());m=types.ModuleType('catalyst300_'+name);m.__dict__.update({k:v for k,v in globals().items() if k in ('E1Controller','E2Controller','D3Controller','D4Controller','BatchIntent')});sys.modules[m.__name__]=m
import catalyst300_d4r_tests as T
from catalyst300_tests import run_all_tests
rows=run_all_tests();print('CORE',len(rows),sum(r[-1] for r in rows), 'nonlegacy',sum(r[-1] for r in rows if 'LEGACY_DEMO' not in r[0]),sum('LEGACY_DEMO' not in r[0] for r in rows))
for group,ts in T.SUITES.items():
 for name,fn,expected in ts:
  try:
   got=fn();ok=all(got.get(k)==v for k,v in expected.items()); print(name,'PASS' if ok else 'FAIL',got)
  except Exception as e:print(name,'ERROR',repr(e))
N=T.N

def setup():
 c,a,it,calls,logs,tickets,orders,tk=T.setup();a.time=a.time.replace(hour=15,minute=51);c._px_ts.update(QQQ=a.time,XLE=a.time);c._cutoff_ts=a.time.replace(minute=57);return c,a,it,calls,logs,tickets,orders,tk

def outstanding_recovery():
 c,a,it,calls,logs,ts,orders,tk=setup();old=tk(8,OrderStatus.SUBMITTED,0,'QQQ');it.buy_orders=[('QQQ',40,old)];it.orders=[('QQQ',40,old,'E2_BUY')];orders.append(N(id=8,symbol=N(value='QQQ')));it.targets={'XLE':.5};c._recover(it,'old_buy_open');return {'calls':calls,'old_open':len(orders),'state':it.state,'old_refs':len(it.orders)}
def rejected_replaced():
 c,a,it,calls,logs,ts,orders,tk=setup();it.orders=[('QQQ',40,tk(1,OrderStatus.INVALID),'E2_BUY'),('QQQ',40,tk(2,OrderStatus.FILLED,40),'E2_BUY')];a.portfolio['QQQ'].quantity=500;a.portfolio['QQQ'].holdings_value=50000;return c._audit_complete(it)
def placeholder():
 c,a,it,*_=setup();it.sells=[('QQQ',10,None)];return c._unknown_outcomes(it)
def blocked_retained():
 c,a,it,calls,logs,ts,orders,tk=setup();old=tk(8);del ts[8];it.buy_orders=[('QQQ',40,old)];c._recover(it,'unknown');ts[8]=old;old.status=OrderStatus.CANCELED;a.time+=timedelta(days=1);a.time=a.time.replace(hour=9,minute=45);before=c._rec_n;c._d4_morning();return dict(state=it.state,active=c._active is it,recovery_delta=c._rec_n-before,retained=len(c._retained))
def old_event():
 c,a,it,calls,logs,ts,orders,tk=setup();old=BatchIntent(it.tag,202303,{'QQQ':.4},it.date);old.state='SUPERSEDED';old.orders=[('QQQ',-10,tk(9,OrderStatus.FILLED,10),'E2_SELL')];c._retain(old);it.sells=[('QQQ',10,tk(10,OrderStatus.SUBMITTED,0))];it.stage='B';c.oev(N(order_id=9,status=OrderStatus.FILLED,symbol=N(value='QQQ'),fill_quantity=-10,fill_price=100));return dict(adv_queue=list(c._adv_q),active_bid=it.bid,old_bid=old.bid)
def stale_recovery():
 c,a,it,calls,logs,ts,orders,tk=setup();c._finalize(it,'post_cutoff');new=BatchIntent(it.tag,202305,{'XLE':.5},it.date);new.state='PENDING';c._active=new;c._compute_legs=lambda a,t:([],[]);c._complete(new);a.time+=timedelta(days=1);a.time=a.time.replace(hour=9,minute=45);c._d4_morning();return dict(old_recovered=c._rec_n,old_state=it.state,new_state=new.state)
def invalid_price():
 c,a,it,*_=setup();a._securities['QQQ'].exchange=N(hours=N(is_open=lambda *args:True));a._securities['QQQ'].price=0;return c._gate('sell','QQQ',10,it,reducing=True)
def morning_window():
 c,a,it,*_=setup();a.time=a.time.replace(hour=11,minute=0);c._px_ts['QQQ']=a.time;c._cutoff_ts=None;a._securities['QQQ'].exchange=N(hours=N(is_open=lambda *args:True));return c._gate('sell','QQQ',10,it,reducing=True)
# Desired safety invariants for the additional scenarios, evaluated without changing source.
extra=[(outstanding_recovery,lambda r:not r['calls']),
       (rejected_replaced,lambda r:r[0]),
       (placeholder,lambda r:not r),
       (blocked_retained,lambda r:r['recovery_delta']>0 or r['state']=='MANUAL'),
       (old_event,lambda r:not r['adv_queue']),
       (stale_recovery,lambda r:r['old_recovered']==0),
       (invalid_price,lambda r:not r),
       (morning_window,lambda r:not r)]
for f,valid in extra:
 try:
  r=f();print('EXTRA',f.__name__,'PASS' if valid(r) else 'FAIL',r)
 except Exception as e:print('EXTRA',f.__name__,'ERROR',repr(e))
