"""R2e focused source review. Tests use mocked LEAN from checks.py."""
from checks import *

def trace(label,b,a):
    print(label,'phase',b.phase,'reason',b.block_reason,'orders',a._oid,'held',a.portfolio.held,'legs',[(l.ticker,l.planned_qty,l.filled_total,[(x['id'],x['qty'],x['filled'],str(x['status'])) for x in l.attempts]) for l in b.legs])

# A1/A2 repeated guard failures; no commitments, attempts, or budget usage.
for ticker,initial,change in [('XLE',400,100),('QQQ',0,50)]:
    a,d,s,c=t._harness(held={ticker:initial},sync_fill=False)
    b=t._reg(c,{ticker:.02 if ticker=='XLE' else .5})
    a.portfolio.apply_fill(ticker,change,a.px[ticker])
    for _ in range(3):c.advance()
    trace('PREPLAN '+ticker,b,a)
    chk('A_'+ticker,(a._oid,len(b.legs),b.sells_planned,b.buys_planned,b.phase,b.budget,b.initial_holdings[ticker]),(0,0,False,False,e.BLOCKED,2,initial))

# B1: historical fills cannot explain unexplained same-sized holding change.
a,d,s,c=t._harness(sync_fill=False);b=t._reg(c,{'QQQ':.5});c.advance();t._fill_owned(c,a);c.advance();b2=t._reg(c,{'QQQ':0.},sig=202304);a.portfolio.apply_fill('QQQ',495,a.px['QQQ']);c.advance();trace('HISTORICAL',b2,a);chk('B1',(a._oid,b2.phase,b2.initial_holdings['QQQ']),(1,e.BLOCKED,495))

# B2: Native per-ticket cumulative semantics, explicitly mark PartiallyFilled.
a,d,s,c=t._harness(sync_fill=False);b=t._reg(c,{'QQQ':.5});c.advance();oid=list(c._owned)[0];ticket=a.transactions.tickets[oid];ticket.quantity_filled=200;ticket.status=OrderStatus.PartiallyFilled;a.portfolio.apply_fill('QQQ',200,a.px['QQQ']);c._reconcile();b2=t._reg(c,{'QQQ':0.},sig=202304);c.advance();chk('B2_conflict',a._oid,1);ticket.quantity_filled=495;ticket.status=OrderStatus.Filled;a.portfolio.apply_fill('QQQ',295,a.px['QQQ']);a.transactions.open.remove(ticket);
for _ in range(5):
    c.advance()
    for new in list(a.transactions.open):
        new.status=OrderStatus.Filled;inc=new.quantity-new.quantity_filled;new.quantity_filled=new.quantity;a.portfolio.apply_fill('QQQ',inc,a.px['QQQ']);a.transactions.open.remove(new)
    c._reconcile()
trace('INCREMENTAL',b2,a);chk('B2_complete',(b2.phase,a.portfolio.held['QQQ'],b2.initial_holdings['QQQ']),(e.COMPLETE,0,495))

# Same logical leg across a canceled partial fill and replacement ticket.
for helper in (True,False):
    a,d,s,c=t._harness(sync_fill=False);b=t._reg(c,{'QQQ':.5});c.advance();oid=list(c._owned)[0];ticket=a.transactions.tickets[oid];ticket.quantity_filled=200;ticket.status=OrderStatus.Canceled;a.portfolio.apply_fill('QQQ',200,a.px['QQQ']);a.transactions.open.remove(ticket);c._reconcile();c.advance();trace('REPLACEMENT BEFORE',b,a)
    if helper:
        t._fill_owned(c,a)
    else:
        for new in list(a.transactions.open):
            new.status=OrderStatus.Filled;inc=new.quantity-new.quantity_filled;new.quantity_filled=new.quantity;a.portfolio.apply_fill('QQQ',inc,a.px['QQQ']);a.transactions.open.remove(new)
        c._reconcile()
    c.advance();trace('REPLACEMENT HELPER' if helper else 'REPLACEMENT NATIVE SEMANTICS',b,a)
    chk('replacement_cumulative_'+str(helper),(b.phase,b.legs[0].filled_total,a.portfolio.held['QQQ']), (e.COMPLETE,495,495))
