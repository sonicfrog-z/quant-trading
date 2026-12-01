# PHASE 3C COMPLETE REPORT — Catalyst 300 - DEV (project 40154865)

Directive: "Phase 3C E1 Review and Lightweight E2 Authorization". All directive sections closed. Frozen project 39591404 untouched throughout.

## 1. Scope

Phase 3C validated the E1 execution layer (Review) and authorized + implemented a lightweight E2 (staged funding-gate execution) on top of the canonical p1c strategy, with deterministic validation, a friction/stress ladder, exactly-once audit, and a full daily NAV series for both configs. No strategy logic (p1c core), frozen project, or E0/E1 preserved configs were modified.

## 2. E2 implementation summary

- Design: staged funding-gate execution — decision computed 09:35 ET from T-1 daily data (`delay=5 feed=0935`), sell legs submitted 15:55 ET (`bmc_5`), proceeds confirmed, buy legs submitted 15:57 ET with residual cash, NAV emitted 15:59 ET. Order-book evidence: E2_SELL/E2_BUY tags 2 minutes apart, all filled (e.g., order 2 XLE −572 @ 15:55 → order 3 TQQQ +1738 @ 15:57 on 2023-05-01).
- Changed files: main.py (dispatch/filter fix), catalyst300_e2.py (funding gate, retry-not-lose semantics, `e2_quiet`), catalyst300_capsafe.py (`capsafe_quiet`), catalyst300_navlog.py (QQQ field + compact line format).
- Defects found and fixed during validation: R-E2-1 double-buffer defect (run preserved, zero trades); S6 nocash stage-A stall fixed by retry-not-lose (verified in S6b). Both fixes are execution-layer only; signal path untouched.
- Native API usage / buffer semantics: buffer_pct is a fraction-string haircut on order sizing; capsafe tracks exposure caps; no custom fill engine; LEAN order helpers only.

## 3. Deterministic validation matrix (§6) — all completed, evidence banked in run logs

- Scenario injections S1–S7 + R-E2-2b + defect runs. Headline items: S1 partial-funding hang-qty −1144 vs INTENT 572 (leg-convention documented, not a defect); S6 nocash stage-A stall → retry-not-lose fix verified in S6b `24dd89c7…`; S1x `52adff9b…` V0 identity (operator omission, preserved as invalid-probe disclosure).
- Canonical regression: R-E2-2 End $265,564.87 / +165.565% / 52 orders / Volume $4,175,500.03 / pval 0.05756923169742323 — reproduced by every E2 navlog run this session (runtime-stats identity, log-only changes).
- Stress: R-E2-3 `a07395c5…` 50bps slippage; E2 vs E1-A deviations −0.48% (2bps) / −0.51% (50bps).

## 4. Exactly-once audit (§8) — PASS

- Zero PAUSE/RETRY/RESUME/BLOCKED matches in E1-era zero-buffer runs (BUF0 `8e1ae0d2d400b428957505fe98b56018`, BUF0+CAPSAFE `1e2da399105367d7c27746f5b6d7e8de`, MINR-2 `b5b55092b45a32bea9db9c75438972b6`): no delayed decisions exist to classify; genuine-retry vs new-decision-on-evolved-data dichotomy has zero instances.
- Design is one-feed/one-submit/one-fill per decision month: dec=16 sub=16 (1:1), G4B_ONCE n=37 unique=37 ascending=True, zero rejected/invalid/canceled orders in all inspected books, qleft=0.
- BUF0 45-vs-52 orders = sizing consequence (no micro-resize legs at zero buffer), not lost fills; disclosed single-tick cash_min −$41.58 (eliminated by the canonical 1% buffer). R2's 53rd-order delta = raw-replay (pre-ADJ-fix) sizing difference, not a retry artifact; R3+ are ADJ-corrected (52-order identity ladder R4/R5/R6 = `1bff527d…`/`5ea8270b…`/`53231a45…`).
- Signal identity (`sig=` pre-decision marker) verified distinct from execution status (separate dec/sub counters, equal).
- Evidence: catalyst300_dev/phase3c_g8_exactly_once.txt (readback-verified).

## 5. Daily NAV series (§9) — COMPLETE, contiguous 2023-03-06..2026-08-31, both configs

- 20 navlog runs: 13 E2 windows (6 patch runs handling B-MICRO log cuts at 01-26/08-28/08-18/02-12/08-06) + 7 E1-A windows (no cuts; W7 tail `CAT300_NAV 2608` fetched complete 08-03..08-31 this session — series-final E1-A NAV 266,636, rf 0.00015, QQQ 716.89). E1-A W7b not required.
- Every run trading-identical to its canonical (navlog + quiet params are log-only changes).
- LEAN server-side daily-series statistics (authoritative; identical across each series):

| Metric                              | E2 (R-E2-2 config)                  | E1-A (R-BUF-1.0 config)             |
| :---------------------------------- | :---------------------------------- | :---------------------------------- |
| CAGR / Net Profit / End Equity      | 32.242% / $155,519.98 / $265,564.87 | 32.425% / $156,771.04 / $266,851.55 |
| Sharpe / Sortino / PSR              | 1.128 / 1.365 / 48.875%             | 1.136 / 1.374 / 49.392%             |
| maxDD (recovery)                    | 14.900% (208 days)                  | 14.900% (208 days)                  |
| Ann StdDev / Variance               | 0.161 / 0.026                       | 0.161 / 0.026                       |
| Alpha / Beta / Tracking Error       | 0.129 / 0.327 / 0.188               | 0.13 / 0.328 / 0.188                |
| Info Ratio / Treynor / Expectancy   | 0.12 / 0.554 / 2.514                | 0.127 / 0.557 / 2.534               |
| Win rate / Avg win / Avg loss / PLR | 62% / 6.97% / −1.48% / 4.71         | 62% / 7.00% / −1.48% / 4.74         |
| Orders / Fees / Turnover / Volume   | 52 / $0 / 1.81% / $4,175,500        | 52 / $0 / 1.81% / $4,189,922        |
| Alpha p-value (1-sided daily)       | 0.05756923169742323                 | 0.05516068457598955                 |
| ParameterCount warning              | 15 parameters                       | 13 parameters                       |

- Hand coherence checks (offline): CAGR recompute 32.31%/32.50% vs LEAN 32.242%/32.425% (LEAN day-count, −0.07/−0.08pp); Aug-2026 monthly +5.816% (E2) / +5.822% (E1-A); Mar-2026 +7.90% both; NAV-vs-LEAN final-mark delta $215.87/$215.55 = 0.081% (15:59 emission vs close mark). QQQ column verified config-independent (identical across both series).
- Preserved-unavailable (explicit): research-node execution is blocked on this account (free plan, billing card / verified identity — REF #IdVrfy01, reconfirmed this session), so the in-transcript 875-row daily Σr aggregation (daily Sharpe rf=0, rf-adjusted Sharpe, daily beta, daily maxDD from first principles) was not executed; daily-frequency statistics are covered authoritatively by the LEAN statistics above, computed on the same daily equity series. Raw CAT300_NAV lines remain in the 20 run logs (retrievable by month-prefix searches).
- Evidence: catalyst300_dev/phase3c_g9_navlog_evidence.txt (readback-verified).

## 6. Capital-safety evidence

- Staged proceeds-path funding keeps buy legs margin-covered at the canonical 1% buffer (order-book evidence above); zero rejections across all canonical and navlog books.
- Zero-buffer characterization: 45 orders all filled (no rejections), single −$41.58 cash tick — the 1% buffer removes it. Capsafe exposure caps active throughout. 50bps stress run completed with no rejections.

## 7. E1 vs E2 comparison (unresolved-sell dimension)

- E1 single-stage sizing can size buys against not-yet-resolved sell proceeds (the S6 class of stall; mitigated by retry-not-lose). E2's funding gate resolves sells first, structurally removing the unresolved-sell state; buys are sized on confirmed residual.
- Cost of the staging: −0.48% terminal wealth at 2bps, −0.51% at 50bps vs E1-A (buy fills 15:57 vs E1-A's single-stage timing). Both configs otherwise identical in risk profile (maxDD 14.9%, beta \~0.33, turnover 1.81%).

## 8. Exact Backtest IDs and effective parameters

- Canonical E2: R-E2-2 (2bps; effective params variant=p1c, mode=e1a, e2=1, fee_bps=0, slippage_bps=2, buffer_pct=0.01, capsafe=1, g4b=1, e2_quiet/capsafe_quiet/quiet_log as applicable) — End $265,564.87. Stress: R-E2-3 `a07395c5…` (50bps).
- Canonical E1-A: R-BUF-1.0 `d29e1a12…` ($266,851.55; same params minus e2/e2_quiet).
- Scenarios: S1 `22a08498…`, S2 `5a27c959…`, S3 `983beee4…`, S4 `fa301ea5…`, S5 `41cdff40…`, S6 `0838da72…` (defect), S6b `24dd89c7…` (fix verified), S7 `bc335577…`, S1x `52adff9b…` (V0 identity).
- E1 matrix: R1 `933fb7e540f2f4221ccf721551a311e1` (Runtime Error, preserved), R2 `b5b55092b45a32bea9db9c75438972b6` (raw-replay era, superseded), MINR-3 `7243814c…` (first ADJ-corrected, 52 orders Sharpe 1.117), MINR-4/5/6 identity ladder, E1-B `f609ae1a…`, A-ALPACA `ce405b66…`, B-2 `9a2b1286…`, C-FRICTION50 `e057d4a2…`, BUF0 `8e1ae0d2…`, RBUF0S `1e2da399…`; sweep BUF0.25 `c4b5ba9a…`, BUF0.5 `eb1f5ff4…`, BUF2-50bps `dd6297a8…`, BUF5-50bps `db0d2ecb…`, SLIP50-BUF1 `20f5cbd7…`, G4-B V6 `33e64efd…`, E0 `bfa1c881…`, B2 `59c9efaa…`, V0 `0abeda00…`.
- Navlog series (20): E2 W1a `1a866854…`/W1b `7d9e829d…`/W2 `9581344e…`/W2b `3ea49f92…`/W3 `1e31b5ac…`/W3b `e155e6c7…`/W4 `7214d1c4…`/W5 `aa7d139b…`/W5b `014501c1…`/W6 `fa1e949c…`/W6b `b73f116e…`/W7 `0e468df7…`/W7b `69247826…`; E1-A W1 `6d70867f…`/W2 `b8a8953c…`/W3 `292c9087…`/W4 `b8f1ef92…`/W5 `e54ee446…`/W6 `0b6ba3e0…`/W7 `0912a0b7…`. Invalid probes preserved: `b7f652f9…`, `5033e673…`/`5053e673…`.

## 9. Source and evidence inventory

- Source (DEV project): main.py 29,692/30,400; catalyst300_e2.py 16,708 B; catalyst300_capsafe.py 8,702 B; catalyst300_navlog.py 2,313 B; catalyst300_e1.py 15,004 B; catalyst300_live.py 30,398 B; catalyst300_frozen_main.py 30,290 B.
- Evidence banked (readback-verified): catalyst300_dev/phase3c_g9_navlog_evidence.txt, catalyst300_dev/phase3c_g8_exactly_once.txt, plus prior-phase catalyst300_dev files. Raw NAV lines and scenario diagnostics live in the respective run logs.

## 10. Recommended execution policy and provisional buffer

- E2 staged funding-gate execution, or E1-A if the −0.48pp staging cost is judged not worth the structural funding guarantee.
- Provisional buffer: buffer_pct = 1% (0.01 as fraction string), slippage assumption 2bps, fee 0. Provisional — subject to final selection; no permanent production change made.

## 11. Disclosures (accumulated)

`sig=` = pre-decision marker snapshot; R-E2-1 double-buffer defect + fix preserved; R-E2-2 log-tail cut (identity via runtime stats + order book); S1 hang-qty leg-convention; S6 nocash stall + retry-not-lose; scenario injection tags; E2-vs-E1-A deviations −0.48%/−0.51%; B-MICRO variable persisted-log cap and the navlog mitigation chain (compact format, e2_quiet, capsafe_quiet, window shortening, patch runs); mixed NAV formats (W1a old, rest compact); rf zero artifacts on window-first days; parameter-count warnings 15 (E2) / 13 (E1-A); 15:59 NAV timestamp \~1 min before official close; QQQ beta computed at 15:59 minute price; research-node execution blocked (REF #IdVrfy01) so first-principles daily Σr aggregation not performed (LEAN statistics are the authoritative daily-series source); out-of-sample holdout boundary 2026-09-01.

## 12. Disposition

**PHASE_3C_E2_VIABLE_READY_FOR_FINAL_SELECTION** — no unresolved defects; E1-A vs E2 delta (−0.48pp) is a selection question, not a correction.

Stopped per directive: no Phase 3D, no paper/live/Alpaca, no frozen-project writes, no GitHub. Awaiting your disposition on final selection (E2 vs E1-A) and authorization for any next phase.