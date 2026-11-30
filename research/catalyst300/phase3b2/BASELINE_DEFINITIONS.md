# Baselines (do not mix windows)

| ID | Backtest | Ending equity | Orders | DD | LEAN Sharpe | p-value |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| B0 historical RQ3 GATE7 | bc7f3067595b840d9b7585d9107d785e | 251675.96 | 52 | 13.600% (reported) | not supplied | not supplied |
| B1 frozen-native | 52574ad44f334cdfb0ebc04c9151b94e | 254400.06 | 52 | 13.600% | 1.095 | 0.06547523334049876 |
| B2 live A4/R1 E0 candidate | 59c9efaaa486d757b134e29bf6216151 / 9b0362d4 / c088ae52 | 257208.02 | 52 | 13.600% | 1.114 | 0.065244 |

B1/B2 reported same tail 2026-08-31; B0 distinct historical window, attribution B0→B1 unverified. B1 first entry MOO, B2 next-session MOC (2456 XLE shares; 38.4456 vs 38.003). Reported delta $2,807.96 attributed to fill routing and sizing propagation; not independently isolated. Order-count/structure parity not exact shares or times across B1/B2. R1 vs A4 reported bit-identical order book. Net Profit excludes unrealized; B2 realized $146,847.34 and unrealized $10,360.68; B1 realized $144,148.48 and implied unrealized $10,251.58. Starting equity $100,000. Both p > .05 under reported test; not proof of statistically significant excess performance. GATE5 1.5321/1.2886 standardized Sharpe figures are different run, not B1/B2. Phase 3B-3 must compute both Sharpe(rf=0,daily) and Sharpe(historical rf,daily) from complete common-window daily NAV; document rf source, alignment, formula and annualization, compare QQQ, QC Sharpe auxiliary. B2 candidate E0 only after regression acceptance, 5% buffer unchanged.
