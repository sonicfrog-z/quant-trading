"""Independent mocked LEAN source review; no historical execution. Fee-model module stub only for importing main (not exercising fee models)."""
import sys,types,enum,pathlib
from datetime import date,datetime,timedelta
from types import SimpleNamespace as N
sys.path.insert(0,str(pathlib.Path(__file__).parent/'project'))
class OrderStatus(enum.Enum):
    Filled=1;Canceled=2;Invalid=3;Submitted=4;PartiallyFilled=5;CancelPending=6
class Time:
    @staticmethod
    def each_tradeable_day(sec,start,end):
        a=start.date() if isinstance(start,datetime) else start; b=end.date() if isinstance(end,datetime) else end
        return [datetime.combine(a+timedelta(days=i),datetime.min.time()) for i in range((b-a).days+1) if (a+timedelta(days=i)).weekday()<5]
class OrderProperties: pass
m=types.ModuleType('AlgorithmImports'); m.datetime=datetime;m.date=date;m.timedelta=timedelta;m.OrderStatus=OrderStatus;m.Time=Time;m.TradeBar=type('TradeBar',(),{});m.Resolution=N(DAILY='daily');m.DataNormalizationMode=N(ADJUSTED='adjusted',RAW='raw');m.OrderProperties=OrderProperties;m.TimeInForce=N(DAY='day');m.QCAlgorithm=object;sys.modules[m.__name__]=m
m.OrderFee=type('OrderFee',(),{});m.CashAmount=type('CashAmount',(),{})
import catalyst300_exec_tests as t
import catalyst300_execution as e
import catalyst300_exec_predicates as p
from catalyst300_data import DataLayer
from catalyst300_tests import run_all_tests
from main import Catalyst300Composition as M,run_boundary_tests
r=run_all_tests();print('CORE',sum(x[3] for x in r),len(r))
for name,fn in [('SUITE',t.run_all),('BOUNDARY',run_boundary_tests)]:
    rows=fn();print(name,len(rows),sum(bool(x[1]) for x in rows),[x for x in rows if not x[1]])
from catalyst300_tests import r_fix_tests
r=r_fix_tests();print('R9',sum(x[1] for x in r),len(r),[x for x in r if not x[1]])

from catalyst300_integration_tests import r2_tests
r=r2_tests(M);print('R2',sum(x[1] for x in r),len(r),[x for x in r if not x[1]])
from datetime import datetime as DT
SB=e.RebalanceController
def H(**kw):
    a,d,s,_=t._harness(**kw);c=SB(a,d,s,d._securities['QQQ']);return a,d,s,c
class Slice:
    def contains_key(self,k):return False
class Shell(N):
    def _sync_px(self):pass
    def log(self,x):pass

def chk(name,actual,expected):
    print('EXTRA',name,'PASS' if actual==expected else 'FAIL',repr(actual),'expected',repr(expected))
def sigs(**kw):
    defaults=dict(replay_ok=lambda:True,drain_breaker_queue=lambda:None,latest_signal_ym=lambda x:202303,needs_processing=lambda x:False)
    defaults.update(kw);return N(**defaults)
def shell(a,d,c,s=None):
    return Shell(_exec=c,_data=d,_signals=s or sigs(),time=a.time,_halted=False,_booted=True,_last_dec_log_sig=None,TICKERS=(),_syms={},_t5yie='t5',_dgs3mo='rf')
# actual previous day authority, fresh date at 09:45
A,D,S,C=H(now=DT(2023,4,3,9,45),px={'QQQ':100.,'XLE':50.});b=t._reg(C,{'QQQ':.5});m=shell(A,D,C);M._decision_tick(m);A.time=m.time=DT(2023,4,4,9,45);t._seed_px(D,A.time);M.on_data(m,Slice());chk('previous_session_authority_expiry_at_0945',A._oid,0);M._decision_tick(m);chk('fresh_authority_recovery',A._oid,1)
# missing data blocks monthly recovery; actual latest None and needs=true/missing
A,D,S,C=H(now=DT(2023,4,3,15,50));b=t._reg(C,{'QQQ':.5},sig=202302);C.authorize('all');A.time=DT(2023,4,4,9,45);t._seed_px(D,A.time);m=shell(A,D,C,sigs(needs_processing=lambda x:True));m._data=N(data_ready=lambda *a,**kw:(['missing'],[]));M._decision_tick(m);chk('missing_data_no_old_monthly_recovery',A._oid,0)
# expired breaker: final recon at 09:55 (still breaker time window)
A,D,S,C=H(now=DT(2023,4,3,15,50));b=C.register_breaker({'QQQ':.5},event_key='old');C.authorize('all');A.time=DT(2023,4,4,9,55);t._seed_px(D,A.time);C.on_final_reconciliation();chk('expired_breaker_final_recon',A._oid,0)
# actual native fill revision vs unexplained mutation, with production subtype
for mutate in (False,True):
    A,D,S,C=H(held={'XLE':400},sync_fill=False,px={'QQQ':100.,'XLE':50.});b=t._reg(C,{'XLE':.02});C.authorize('all');C.advance();t._fill_owned(C,A)
    if mutate:A.portfolio.apply_fill('XLE',100,50.)
    else:A.portfolio.total_portfolio_value=50000
    C.advance();print('revision trace',mutate,'orders',A._oid,'budget',b.budget,[(l.baseline_qty,l.planned_qty,l.revision) for l in b.legs]);t._fill_owned(C,A);C.advance();chk('revision_completion' if not mutate else 'unexplained_mutation_no_complete',b.phase==e.COMPLETE,not mutate)
    if mutate:chk('unexplained_mutation_no_new_order',A._oid,1)
# account finite census in actual drive
for f in ('nan','inf'):
    A,D,S,C=H(cash=float(f));b=t._reg(C,{'QQQ':.5});C.authorize('all');C.advance();chk(f+' cash no submission',A._oid,0)
A,D,S,C=H(held={'XLE':float('nan')});b=t._reg(C,{'QQQ':1});C.authorize('all');l=e.ExecutionLeg(D._securities['XLE'].symbol,'XLE',-10,'sell',10);chk('nonfinite_sell_gate',C._gate(b,l,-10)[0],False);C.advance();chk('nan_holdings_no_order',A._oid,0);b.sells_planned=b.buys_planned=True;C.advance();chk('nonleg_nan_not_complete',b.phase==e.COMPLETE,False)
# HOLD cancels? If an active old target differs from newly confirmed effective, evaluate_action returns hold when old confirmed target equal new desired.
A,D,S,C=H(now=DT(2023,4,3,15,50),px={'QQQ':100.,'XLE':50.});b=t._reg(C,{'QQQ':.5},sig=202302);A.time=DT(2023,4,4,9,45);t._seed_px(D,A.time)
m=shell(A,D,C,sigs(needs_processing=lambda x:True,resolve_decision=lambda x:({'effective':{'XLE':1.},'cell':'x','sl_state':'idle'},False),evaluate_action=lambda x:(False,.01,'hold drift=0.010'),confirm=lambda *x:None));m._data=N(data_ready=lambda *a,**kw:([],[]));M._decision_tick(m);chk('new_incompatible_hold_no_old_recovery',A._oid,0)
# register_adjustment accepts arbitrary empty reason, no evidence: test actual API
A,D,S,C=H();b=t._reg(C,{'QQQ':.5});chk('empty_reason_adjustment_rejected',C.register_adjustment('QQQ',100),False)
# Use actual SignalEngine.evaluate_action with a known confirmed target and consistent portfolio.
from catalyst300_signals import SignalEngine
A,D,S,C=H(now=DT(2023,4,28,15,50),held={'XLE':1980},cash=1000,px={'XLE':50.,'QQQ':100.});b=t._reg(C,{'QQQ':1.},sig=202303);A.time=DT(2023,5,1,9,45);t._seed_px(D,A.time)
D._symbols={k:v.symbol for k,v in D._securities.items()};se=SignalEngine(A,D);se.mark_executed({'XLE':1.});print('real evaluate_action',se.evaluate_action({'XLE':1.}));m=shell(A,D,C,sigs(latest_signal_ym=lambda x:202304,needs_processing=lambda x:True,resolve_decision=lambda x:({'effective':{'XLE':1.},'cell':'x','sl_state':'idle'},False),evaluate_action=se.evaluate_action,confirm=se.confirm));m._data=N(data_ready=lambda *a,**kw:([],[]));M._decision_tick(m);chk('real_hold_different_old_target',A._oid,0)
# Account continuity for a symbol outside existing plan legs; no external order known.
A,D,S,C=H(held={'XLE':400},sync_fill=False,px={'XLE':50.,'QQQ':100.});b=t._reg(C,{'XLE':.02});C.authorize('all');C.advance();t._fill_owned(C,A);A.portfolio.apply_fill('QQQ',10,100.);C.advance();chk('unexplained_nonleg_holding_blocks_completion',b.phase==e.COMPLETE,False)
# Adjustment API accepts no reason, and can make an unexplained mutation look reconciled.
A,D,S,C=H(held={'XLE':400},sync_fill=False,px={'XLE':50.,'QQQ':100.});b=t._reg(C,{'XLE':.02});C.authorize('all');C.advance();t._fill_owned(C,A);A.portfolio.apply_fill('XLE',100,50.);C.register_adjustment('XLE',100);C.advance();t._fill_owned(C,A);C.advance();chk('unsupported_adjustment_no_false_complete',b.phase==e.COMPLETE,False)
# Further checks tied to previously mandated account reconciliation, not new strategy features.
# A desired ticker with no stage-one leg can mutate before buy planning; it must not silently become an approved baseline.
A,D,S,C=t._harness(held={'XLE':400},sync_fill=False,px={'XLE':50.,'QQQ':100.});b=t._reg(C,{'XLE':.02,'QQQ':.5});C.advance();t._fill_owned(C,A);A.portfolio.apply_fill('QQQ',50,100.);C.advance();print('TRACE desired-nonleg mutation',[(l.ticker,l.baseline_qty,l.planned_qty) for l in b.legs],A._oid);chk('desired_nonleg_mutation_blocks_new_order',A._oid,1);t._fill_owned(C,A);C.advance();chk('desired_nonleg_mutation_blocks_complete',b.phase==e.COMPLETE,False)
# Non-target position injected while a required sale is open. Operator declaration must not turn an absent target into an approved position.
A,D,S,C=t._harness(held={'XLE':400},sync_fill=False,px={'XLE':50.,'QQQ':100.});b=t._reg(C,{'XLE':.02});C.advance();A.portfolio.apply_fill('QQQ',50,100.);t._fill_owned(C,A);C.advance();print('TRACE before declaration',b.phase,b.block_reason);chk('unverified_reason_only_adjustment_rejected',C.register_adjustment('QQQ',50.,reason='verified transfer'),False);C.advance();print('TRACE declared non-target position',b.phase,A.portfolio.held);chk('declared_non_target_nonzero_blocks_complete',b.phase==e.COMPLETE,False)
# A fabricated adjustment when no corresponding account change has happened should be rejected.
A,D,S,C=t._harness(held={'XLE':400},sync_fill=False,px={'XLE':50.,'QQQ':100.});b=t._reg(C,{'XLE':.02});C.advance();t._fill_owned(C,A);chk('adjustment_without_observed_change_rejected',C.register_adjustment('XLE',100.,reason='verified transfer'),False)
