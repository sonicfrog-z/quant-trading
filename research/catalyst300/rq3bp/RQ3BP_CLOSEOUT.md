# RQ3-BP closeout — buying power and capital efficiency

**Decision: FIXED_5PCT_RETAINED. Research CLOSED; evidence PARTIAL.** Accepted for the current historical execution model only; not a trading authorization. Sources: Mia reports and captured text linked in the [index](EVIDENCE_INDEX.md). Findings below are Mia-reported unless expressly identified as local verification. No independent backtest execution or original Object Store download was performed.

## 1. Objective
Explain the May 1, 2026 XLE rejection, trace the 5% reserve, and evaluate lower reserves without changing investment rules or permitting additional unintended account-level borrowing. TQQQ internal leverage is distinct from broker borrowing.

## 2. Root cause
Phase 1 v8 `beb04017c19e61db9ab89b4572d7cdb8` reported a $3,928 shortfall; later RQ3 R0 `2cc4d8af41aafb43572d47f67f72a6de` rejected order 50, 4,564 XLE shares. Paired probes R-A5-R0 `8d5f11e76b483e7997394afaa385a57d` and R-A5-DDT `b34a042363c6ee63f912f28dccba941c` reportedly confirmed: order notional $268,695.63 (not required margin), 50% initial margin ~$134,347.82, free margin $128,958.27, shortfall ~$5,389.55 (rounding to a cent). Cash had drifted to -$10,789.03. Under the observed 2:1 model, free margin = cash + holdings/2, and full-notional buy margin = NAV/2; deficit = -cash/2. Pending same-batch MOC sales do not release margin at submission. Prior-close sizing versus actual close and 2bp friction can create negative cash, even if the target is not levered at account level. These identities are case-specific, not universally applicable to Alpaca or all ETFs.

## 3. Reserve provenance
The 5% setting was adopted in v8→v9 (`4f0416efda68c657910540ef08b4881d`) from QC error-analysis guidance, not DMS allocation rules; no original quantitative minimum study. `free_portfolio_value_percentage` is a sizing haircut (1-reserve), not a permanently rebalanced cash bucket. Actual cash drifts.

## 4. Reserve sensitivity and borrowing
Initial bps grid was misread as percentages (2.5–50% rather than 0.25–5%). Retain as superseded exploratory evidence. Corrected grid (Mia report, 875 observations / 874 returns; final valuation Fri 2026-08-28; Aug 29 UTC boundary):

| Reserve | End NAV | Orders | Rejections | Min cash (approx USD) | Negative sampled days |
|---:|---:|---:|---:|---:|---:|
| 0% | 269,657.79 | 53 | 1 | -10,789 | 506 |
| 0.25% | 269,091.18 | 53 | 1 | -10,087 | 380 |
| 0.5% | 268,444.53 | 53 | 1 | -9,350 | 316 |
| 1% | 267,233.23 | 53 | 1 | -7,887 | 213 |
| 1.5% | 265,968.10 | 53 | 1 | -6,463.68 | 107 |
| 2% | 258,534.50 | 52 | 0 | -5,036 | 86 |
| 2.5% | 257,320.38 | 52 | 0 | -3,665 | 21 |
| 3% | 256,212.00 | 52 | 0 | -2,250 | 21 |
| 5% | 251,675.96 | 52 | 0 | +3,166 | 0 |

Rejection threshold bracket 1.5–2%; 1.5% shortfall ~$1,243 is not min cash. Zero-rejection does not imply zero borrowing. Earlier $7,020 rejected-path benefit was superseded by Mia's $11,493 (+4.30% NAV) non-executable estimate, with May XLE return -4.36%; prior RQ3 report described defensive holdings whereas later Mia reports describe cash after sales. Full original order/holding ledger and attribution calculation are not archived here; treat as reported, not independently reconciled. Do not select rejected paths by return.

C1 ladder (2bp, different initialization one-shot reserve event Mar 7 09:31; same 5% end as GATE7 but not proof of all lower-reserve path identity): 3% min cash -$2,263.98, 3.5% -$902.92, 4% +$456.23, 4.5% +$1,833.66, 5% +$3,166.41. No-negative-cash threshold bracket 3.5–4% under C1 conditions; ~3.83% interpolation is not a tested point. Reserve opportunity cost ~0.17 percentage points of CAGR per 50bp in this sample, not the retracted 1.1pp.

## 5. Late sizing and dynamic execution
B/C used 09:45 signal, 15:44 ET minute price sizing, MOC before 15:44:30, 16:00 fill. Initial entry changed from open to close; early closes untested. B2 `37dbac9c2ceed39c65c21af537ae5be5` had two rejections. C `2902afb021fb09136a194984af3250e4` passed reported 2bp checks but S50 `ccaa55b3f9ae30a2a769f0a44397aa30` failed no-borrow: min cash -$426.66; 396/875 sampled negative days, longest 166. Buy-only cap omitted adverse fill allowance; 0.099 vs 0.10 drift-band skip reflects actual execution-path difference, not changed intended signal. D4 six-state lifecycle is design only. No dynamic candidate accepted. A buffered buy-only cap, conservative sale estimates and separate submission-margin/post-fill-cash constraints are future designs; same-close sequencing must respect MOC deadlines.

## 6. Final stress decision
Final matched stress runs use fixed daily execution at 50bp per side (0.005, verified from reported fill prices); prior slip5/slip10 runs were actually 5/10bp, not 50bp. Initial capital $100k, fee 0. Same final valuation convention for these four strategy rows (C1 caveat above).

| Metric | 4% / 2bp | 5% / 2bp | 4% / 50bp | 5% / 50bp |
|---|---:|---:|---:|---:|
| End NAV | 253,942.64 | 251,675.96 | 228,736.13 | 226,941.88 |
| CAGR % (LEAN reported) | 30.660 | 30.324 | 26.799 | 26.512 |
| Daily MaxDD % (loss magnitude) | 13.7 | 13.6 | 15.3 | 15.1 |
| Sharpe (rf=0, daily) | NA | 1.5166 | NA | NA |
| Sharpe (historical rf, daily) | NA | NA | NA | NA |
| QC native Sharpe (auxiliary) | 1.087 | 1.081 | 0.916 | 0.912 |
| Min cash USD | +456.23 | +3,166.41 | -1,811.20 | +757.59 |
| Negative sampled days | 0 | 0 | 21 | 0 |
| Max sampled gross/NAV | .9982 | .9877 | 1.0078 | .9968 |
| Orders (reported) | 52 | 52 | 52 | 52 |

Final BP_400_S50 `38fdbf1da3a9b1af6aa702570ad8f3bc` and BP_500_S50 `1b4e4b6788a497a1853778259554193e`: 52/52 filled, zero rejections; May 1 four legs filled. 4% fails sampled cash safety, 5% passes. 4.5% not tested at 50bp. 5% is retained for tested execution reliability, not optimized on CAGR. No universal safe minimum is established; no proof of continuous intraday zero borrowing. 5% still had only $757.59 minimum cash under stress. Fixed 50bp is a modeled friction scenario, not arbitrary adverse prices/partial fills.

## 7. Reporting limits
Risk metrics follow [project standards](../../../standards/backtest_metrics.md): daily trading-day returns, rf=0 Sharpe = sqrt(252) × mean(r)/sample std(r); historical-rf Sharpe uses daily excess return with FRED DGS3MO available-at-interval-start risk-free series and documented conversion/alignment. Actual historical-rf values and conversion reconciliation for these runs were not banked; do not infer or substitute QC Sharpe. Daily volatility/month-end DD exist for some corrected-grid rows, not final S50; common-window QQQ data not available (earlier tail marks only). Margin interest not modeled in reported runs; only fee=0 and modeled slippage tested. Cash/gross sampled at open+31 minutes; no continuous intra-day validation. C1-500 had end-hook runtime error after statistics per Mia. Exact source for much early experimentation unavailable; capture is partial. Prior reported p-values do not establish statistically significant alpha.

## 8. Restoration and handoff
GATE7 `bc7f3067595b840d9b7585d9107d785e` passed reported trading regression. Independently verified supplied project(5).zip vs project(3).zip: 25/25 byte-identical, 15/15 root match GitHub manifest, 25 AST parses passed. See [verification](provenance/SOURCE_IDENTITY_VERIFICATION.md). The final whitespace correction affected log formatting only. Existing research reports are preserved unmodified, including their incorrect byte-exact-by-size statements. No new version or change to 5% approved.

Phase 3 design priorities: broker-specific buying power and settlement, cash/position reconciliation, order lifecycle and safe bounded retries, no implicit financing, stress and early close handling, actual fill/fee monitoring, paper trading only after separate approval. Preserve intended vs actual allocation distinctly; never declare completion from submission alone. No deployment authorization.
