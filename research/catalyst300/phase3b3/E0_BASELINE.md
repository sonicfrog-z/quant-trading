# E0 historical control — reported Phase 3B-3

Research reference, conditional acceptance. B0 historical GATE7 bc7f3067595b840d9b7585d9107d785e $251,675.96; B1 frozen-native 52574ad44f334cdfb0ebc04c9151b94e $254,400.06; B2 A4 59c9efaaa486d757b134e29bf6216151 / R1 9b0362d4 $257,208.02 as of 2026-08-31; B3/E0 bfa1c881193b256100b8f3754869c29f $257,534.29 2026-09-01. B1 entry MOO vs B2 deferred MOC. Do not conflate historical windows. G6 R0 $253,233.92 attribution unresolved; retain historical B0.

p1c, strategy, $100k initial, Daily ADJUSTED, monthly decision 09:45 ET, native SetHoldings historical implicit MOC, fee_bps=0, slippage_bps=2, 5% free portfolio value, 10% drift. E0 not a proven live execution policy. Reported 877 NAV rows / 876 returns March 6 2023–Sept 1 2026. C5 `edf358c6` metrics:

| Metric | E0 | QQQ asset benchmark |
|---|---:|---:|
| Total return | 157.53% | 140.69% |
| CAGR | 31.28% | 28.75% |
| Daily DD | -13.60% | -22.77% |
| Month-end DD | -10.42% | -10.08% |
| Volatility | 18.66% | 20.03% |
| Sharpe rf=0 daily | 1.553 | 1.361 |
| Sharpe historical rf daily | 1.308 | 1.133 |
| Sortino | 2.262 | 1.928 |
| Beta vs QQQ | .3161 | 1 |
| Correlation | .3395 | 1 |
| Orders | 52 | N/A asset |

QQQ investable B&H `ff463960` End $240,448.01, total 140.448%, LEAN Sharpe .953, not same as asset benchmark. E0 LEAN Sharpe prior B2 1.114 auxiliary; p .065244 reported (>0.05), no significance claim. CAGR convention 252/n returns; daily arithmetic returns, sample std, sqrt(252) Sharpe; DGS3MO yield converted `(1+y/100)^(1/252)-1`, prior available observation forward fill, zero before first observation per source; publication timestamp not established. Raw common-window rows not delivered; independently verify identical date set and endpoints; source C5 uses strategy full series and QQQ common dates. 

Reported E0 avg invested .952, min cash $3,205.74 OnData, total_margin_used peak $128,194.06, no negative cash day; this is not proof of no intraday borrowing. In 3C capture before submission/after fills/after rebalance and margin debit separately. Retain 5% until controlled experiments; if corrected default data checks alter E0, establish new control rather than overwrite historical E0.
