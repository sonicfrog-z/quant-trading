# Reported performance (not independently recomputed)

| Cell | Buffer | Slip bp | End NAV | LEAN CAGR | MaxDD | LEAN Sharpe | Orders | Sharpe rf=0 daily | Sharpe historical rf daily |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| E0 corrected |5%|2|257534.29|NA|13.6%|1.115|52|1.553*|1.308*|
| E1-A |5%|2|257268.36|NA|NA|1.117|52|NA|NA|
| E1-A |1%|2|266851.55|32.425%|14.9%|1.136|52|NA|NA|
| E2 |1%|2|265564.87|32.242%|14.9%|1.128|52|NA|NA|
| E1-A |1%|50|239496.34|NA|16.9%|.965|52|NA|NA|
| E2 |1%|50|238267.69|NA|16.9%|.957|52|NA|NA|

*Historical E0 reported standardized values, 877 NAV/876 returns 2023-03-06..2026-09-01, CAGR 31.28% 252/n convention; QQQ adjusted asset CAGR28.75% DD22.77% Sharpe0 1.361 rf1.133. Not mix LEAN CAGR/Sharpe or RAW QQQ series. E1/E2 15:59 NAV series reportedly through Aug31 (875 rows each), tail vs closing marks ~$215.55/215.87. LEAN reported E1/E2 beta .328/.327, std .161 each, p .05516068457598955/.05756923169742323, turnover1.81%, volume4189922/4175500.03, recovery208d. E2 PSR48.875%, E1 49.392%. Stress E2 zero rejection and sampled EODNEG; intraday minimum not supplied. No alpha significance claim. Net profit not total NAV return; normal E2 NP155519.98 vs ending265564.87. E2 stress NP130291.87.

Both standardized Sharpes mandatory in final Phase 3D regression; daily arithmetic r, sample std, sqrt252, DGS3MO `(1+y/100)^(1/252)-1`, prior available observation aligned consistently, document as-of/zero artifacts. Need high precision common NAV, adjusted total-return QQQ, RF observation date/yield and actual cash; exchange-relative close sample. No aggregate reconstruction. Current navlog lacks yield/cash, rounds NAV/RF, RAW QQQ excludes distributions, fixed 15:59. Do not repeat 20 navlog runs solely to fill historical NA.
