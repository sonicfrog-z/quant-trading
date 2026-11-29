# Phase 3B-1 initial platform probes

Mia's consolidated report for the initial P0–P9 cycle reported 24 runs and retained failed and invalid attempts. Its visible summary names 22 distinct full IDs or prefixes. See the [ledger](BACKTEST_LEDGER.csv) and [evidence index](EVIDENCE_INDEX.md) for provenance and gaps.

| Probe | Finding reported by Mia |
| --- | --- |
| P0 | A separate DEV project housed the probes. |
| P1 | Session-relative callbacks observed regular and early-close sessions. |
| P2 | Same-day completed daily bars appeared at session close, including the early close. At T−5 the same-day daily bar was unavailable. |
| P3 | Market orders filled at the submission-minute bar price in the tested backtest setup. |
| P4 | Sequential sell, fill, recompute, and buy worked in the reported controls. The report lists cash residuals of $458.16, $37.14 and $289.73, each below one share plus fees. A failed iteration registered pending state after a fill event had already fired. |
| P5 | The default and Alpaca configurations exposed different fee models. The tested settlement and cash buying-power behavior required further review. |
| P6 | The tested same-symbol minute and daily subscriptions did not yield the expected separate daily stream. Dividends appeared at the ex-date midnight slice in the reported configuration. |
| P7 | The tested backtest did not exhibit distinct asynchronous market-order behavior. The report marks A2 and A3 refuted. |
| P8 | The report observed a 15.5-minute MOC submission cutoff, early-close fills and post-early-close spillover. Explicit scheduling and the trade-submission guards received later R1 review. |
| P9 | Cancellation showed a pending-to-canceled sequence. The backtest showed no unresolved-order message at termination. |

The [R1 report](R1_REPORT.md) records refinements to the scheduling and MOC findings. The [requirements register](PHASE3B2_REQUIREMENTS.md) records the independent review's order-lifecycle decisions for the engine.
