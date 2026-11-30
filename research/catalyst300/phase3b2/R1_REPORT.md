# PHASE 3B-2B-R1 REPORT — Catalyst 300 DEV (project 40154865)

Source: Mia's chat delivery (not the missing original Object Store file). Transcribed from the user-provided report. Original claims preserved; see independent review for qualifications.

## A. Corrections

C1–C7 verified from in-code markers: C1 replay/signal fail-safe (missing replay month blocks bootstrap); C2 hard halt + pure pre-submission gate; C3 blocked submissions not recorded as positions; C4 confirmed weights = actual MV/portfolio; C5 bar-delivery tracking + data-readiness gate; C6 frozen E0 control preserved; C7 fail-closed config guard (p1c only).

R1-discovered fixes: F1 bar-freshness = 7-calendar-day policy (calendar-month-end comparison wrongly delayed May-2023 → parity bug); F2 gate blocks on ANY unresolved open order (T4 v1: the boot's liquidate path silently canceled a resting foreign order with tag "Liquidated"); F3 circuit-breaker actions held pre-boot (T8 v1: frozen intraday breaker executed pre-boot); F4 test-injection rework (SPY subscribed in initialize, injected in on_data).

Changed: `catalyst300_live.py` only (30,320/30,400) + main.py LiveProbe (536 B). Frozen files untouched.

## B. Validation matrix — ALL PASS (reported)

| Case | Run | Result |
| --- | --- | --- |
| T1 forced halt | `336ad172` | halt logged, 0 orders |
| T2 foreign open order | `3c0f21c8` | blocked daily, 0 strategy orders |
| T4 foreign holding | `5c8505e7` | blocked (order resting, then holding) |
| T8 stale T5YIE | `cfc6a34b` | paused every session, 0 orders |
| SYNTH | `c1de3028` | 10/10 checks ok |
| PARITY vs A4 | `9b0362d4` | End $257,208.02 EXACT, 52 orders, order book bit-identical |
| CANON-EXP (new) | `c088ae52` | third identical live-path run |

## C. §11 reconciliation — CORRECTED

The equity-ladder "data-tail MTM" interpretation is retracted. There are two code paths:

- CANONICAL-REG `52574ad4` ($254,400.06, Sharpe 1.095, p 0.065475, RECON 41/41) = frozen-native engine (no live logs; marketOnOpen start-capture 2456 @ 38.4456 + 51 MOC — matches frozen-project canonical structure).
- A4 = PARITY = CANON-EXP ($257,208.02, Sharpe 1.114, p 0.065244) = live-harness path (deferred boot → MOC @ 38.003 close).
- Delta $2,807.96 = boot fill routing (open vs close, $1,087.64 entry delta compounded) + sizing propagation. Same data tail (2026-08-31) on both — not a data artifact; `compare_with`/`exports` verified reporting-only by code read.
- GATE7 ($251,675.96): ID unrecoverable — the 70-entry backtest list window reaches only to 03:01 today; stats retained from ledger, attribution disclosed unverified.
- LIVE-B/C reclassified cold-bootstrap simulations (Sharpe 0.849 / 1.325).
- Sharpe variants: frozen-engine daily sharpe0 1.5321 / sharpe_rf 1.2886 / dil 1.0665 (banked GATE5); both DEV paths' daily excess p > 0.05 — significance status unchanged.

## D–E. Classification & limitations

In-run verified: T1/T2/T4/T8/SYNTH/PARITY paths, C7. Code-verified only: C1 INVALID→halt. Limitations disclosed: synthetic injections; pre-boot FSM desync caveat; post-boot cb doesn't re-check T5YIE staleness; GATE7 ID gap; CANON-EXP daily-series tail lines cap-cut on B-MICRO; DEV recon.py differs from frozen (20,893 vs 18,069 B); holdout boundary is dynamic — equity levels comparable only intra-era.

## F. Inventory

main 536 / live 30,320 / frozen_main 30,290 / core 10,329 / baseline 2,823 / perf 7,143 / recon 20,893 / tests 16,137 + 2 notebooks = 10 files. Compile clean (benign lint set only). Full run ledger with all 25 IDs in the banked report.

## G. Handoff

3B-3 regression target: live-path identity triple ($257,208.02 / 52 orders / p 0.065244, tail 2026-08-31 era) + frozen-native reference ($254,400.06). Open for 3C: execution policy (C6), INVALID→halt end-to-end test, post-boot cb staleness re-check.

**STATUS: R1 COMPLETE — STOPPING for independent review.** Not authorized without explicit direction: Phase 3B-3, 3C, deployment, Alpaca, GitHub writes, main.py restoration, execution-timing changes, buffer changes, frozen-project edits.
