# Catalyst 300 — RQ3 Research Close-out (reported findings)

**Research status:** `CONDITIONAL_PAPER_CANDIDATE`  
**Source archiving:** `SOURCE_FROZEN / RAW_EVIDENCE_PENDING`  
**QuantConnect project:** `39591404`  
**Snapshot:** `strategies/catalyst300/snapshots/qc-39591404-2026-11-24-rq3-final/`  
**Report assembled:** 2026-11-24 from Mia's phase reports communicated to the project owner. **The underlying Object Store logs were not supplied in `project(3).zip` and have not been independently re-audited from raw bytes for this commit.**

## Verdict lineage

| Stage | Accepted research assessment | Boundary |
|---|---|---|
| RQ2B historical asset proxy study | `FRAGILE` | Earlier historical CAOS substitutions materially affected proxy returns; does not imply every historical NAV observation is fabricated |
| RQ3 Part 1 — PIT / signal timing | `PIT_CONDITIONAL` | T5YIE historical publication timing/vintages not byte-verified |
| RQ3 Part 2 — real-ETF execution | `EXECUTION_CONDITIONAL` | Historical LEAN fill behavior is not broker execution assurance |
| RQ3 Part 3 — investment value | `CONDITIONAL_PAPER_CANDIDATE` | Lower observed daily drawdown, but excess return small and statistically unproven |

These verdicts are distinct. Part 3 does **not** upgrade RQ2B or PIT to PASS and does **not** authorize deployment.

## Reported quantitative findings

The following values are transcribed from Mia's supplied summaries and **await raw-log archival/verification**.

### PIT timing (Part 1)

Run `R-P3-PIT-2` (`59cfaed4eef7d8400dde22b3d86071ed`); discarded first run (`842f8721f9cda91fd06bca31455cbdc7`) had a reported probe initialization defect. Historical Mode B signals matched 279/279 official decisions. Delayed-availability sensitivity, based on DMS proxy returns: 1-business-day lag 10 decision changes, CAGR 39.99%; 2-business-day lag 14 changes, CAGR 38.12%; theoretical REF 40.59%. This is not a real-order execution test. `PIT_CONDITIONAL` was retained because historical T5YIE publication/vintage evidence was incomplete.

### Same-window real-ETF reconciliation (Part 2)

Reported study window: 2023-03-06 through 2026-07-31, with a distinct 2023-03-31 NAV anchoring convention for L3. L1 DMS official-weight window: ~2.6897× / 33.59% CAGR; L2 real-QC-ETF shadow: ~2.6907× / 33.60%; L3 LEAN as-run from Mar-31 base: ~2.4931× / 30.76%. These raw headline CAGRs are not strictly comparable until date/NAV anchors are normalized. Reported actual LEAN execution: 52 orders, zero rejections, 2bp modeled slippage, ~5% buying-power reserve. Frozen engine was left unchanged. This remains `EXECUTION_CONDITIONAL`.

### Normalized LEAN versus QQQ (Part 3)

Mia reported a common 872-row daily evaluation sample, approximately 2023-03-31 through 2026-07-31. See raw evidence for exact first and last valid return observations and their NAV bases.

| Metric | Catalyst 300 as-run | QQQ Buy & Hold | Notes |
|---|---:|---:|---|
| CAGR | **30.09%** | 28.88% | Reported common-window calculation |
| Maximum daily drawdown | **−13.60%** | −22.76% | Daily, same sample |
| Maximum month-end drawdown | −10.42% | −10.08% | Month-end, same sample; no improvement in this metric |
| Beta relative to QQQ | 0.319 | 1.000 | Reported daily beta |
| Calmar | 2.23 | 1.28 | As reported; denominator convention should be verified in raw evidence |
| Terminal-wealth advantage | +3.33% | — | Catalyst relative to QQQ, reported |
| Paired daily outperformance test | one-sided p=0.0655 | — | Does not reach 5%; serial dependence may make daily p optimistic |
| Monthly-bound test | p≈0.35–0.38 | — | n≈40, reported approximate range |

The only stand-alone Sharpe number in the supplied Part 3 summary is LEAN built-in Sharpe **1.07** (auxiliary, not the project-standard daily Sharpe). Two **required standardized metrics remain pending confirmation** from raw returns for both Catalyst and QQQ: `Sharpe (rf=0, daily)` and `Sharpe (historical rf, daily)` using documented DGS3MO alignment, annualization and calculation formula. Do not substitute LEAN Sharpe for either.

### Execution gap (Part 3)

Reported normalized shadow vs executable multiples: L2 2.6907×; L3 2.4931×. When expressed relative to L2, the terminal shortfall is approximately **−7.34%**; expressed as the extra wealth needed relative to L3, the ratio is approximately **+7.93%**. Do not call both conventions the same percentage gap.

Mia's approximate attribution: timing −4.45%; 5% reserve −4.35% (analytic, engine-measured bound roughly −7.1%); 2bp modeled slippage −0.43% (engine check roughly −0.42%). Components do not exactly close to the observed terminal difference because of interactions and a T2 constant-factor approximation. **This is an approximate, disclosed attribution, not an exact additive causal decomposition.** April 2026 was the largest timing-related monthly discrepancy: reported theoretical +2.29%, timing-split −1.62%, as-run −1.63%; reconcile the reported −3.92pp vs prior RECON −3.83pp under matching dates before quoting an exact monthly contribution.

Stress results reported: slippage sensitivity roughly −0.21% of terminal wealth per bp (within the probed region); 0% reserve caused one XLE insufficient-buying-power rejection in May 2026; baseline 5% reserve is operationally material. A simulated next-open fill case changed performance by about −0.26% under its stated convention. None of this proves Alpaca acceptance/fills.

## Outstanding research/operational conditions

1. **Thin excess return:** the edge over QQQ is not statistically established in the tested sample. QQQ remains the primary benchmark.
2. **Sample limitation:** only a short actual-CAOS period; no independently observed 2008-style CAOS crisis behavior. The 2003–2026 Mode B 40.59% CAGR is a historical/proxy reference, not executable history.
3. **PIT uncertainty:** historical T5YIE intraday publication/vintages remain conditional; real-time pipelines must log arrival times.
4. **Execution:** LEAN MOC fills, 5% reserve and 2bp slippage are backtest assumptions; broker constraints and reliability require forward testing.
5. **Residual attribution and baseline:** exact, order-invariant causal decomposition has not been established; a risk-matched QQQ/BIL benchmark was suggested but not completed.
6. **Metric standardization:** both project-standard daily Sharpe definitions and any supporting risk-free series alignment should be independently verified from banked daily returns.
7. **Raw evidence pending:** RQ3 Part 1/2/3 Object Store logs are not present in source ZIP; see `EVIDENCE_INDEX.md`.

## Research disposition

Retain the frozen strategy and proceed, if separately approved, to **paper-trading design** as a low-cost forward operational study. No actual paper orders, live orders, deployment or optimization is authorized by this source freeze. The case for further research is the observed **daily risk reduction**, not proven long-term alpha.
