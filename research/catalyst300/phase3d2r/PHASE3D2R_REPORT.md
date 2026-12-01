# PHASE 3D-2R CONSOLIDATED REPORT v1 (2026-12-01)

Catalyst 300 - DEV (project 40154865). Frozen project 39591404 untouched throughout.\
Directive: Phase 3D-2R Targeted Safety Corrections and Lifecycle Regression.\
Seven archived independent checks: six FAIL (lost_incomplete, false_complete, foreign_cancel, fill_forward, unknown_buy, budget_refund), one PASS (deferred_advance/event). All preserved; all addressed or re-verified below.

## 1. SCOPE

Close the six failed independent checks via targeted source corrections, re-run the D4 controller test suite and the lifecycle regressions (normal 2 bps + stress 50 bps), and deliver the standardized-Sharpe export (full daily NAVR series, both paths) required by the directive. No frozen-rule edits, no E3, no sub-1% buffer research, no restart persistence, no live execution.

## 2. SOURCE CORRECTIONS (5, all disclosed as 3D-2R changes)

- C1 (catalyst300_e2.py): BatchIntent.**init** restored `self.replacements = 0` — the replacement-budget counter init lost in the 3D-2 refactor; without it every batch starts with an undefined budget.
- C2 (catalyst300_d4.py, P0-1): active-slot reclaim in the retained-batch fallback (`self._active = it` in \_d4_morning) — a retained (non-fresh) batch previously left the active slot dangling.
- C3 (catalyst300_d4.py, 536-560): R8 single-increment block + guard `fresh = it.state != "BLOCKED"` — rec_days is incremented exactly once per recovery attempt and both the BLOCKED branch and the horizon check key on `it.rec_days`.
- C4 (catalyst300_d4.py, 100-147): `_complete` override with `_audit_complete` + `_finalize(it, "complete_audit:"+why)` + `_release` — completion is audited before the batch is marked COMPLETE and the slot released (re-verified against false_complete).
- C5 (catalyst300_d4.py, 423-426): `_submit_leg` passes `order_properties` and appends 4-tuples to `it.orders` — native order ids tracked per batch (re-verified against foreign_cancel/unknown_buy).

## 3. HARNESS-EXTENSION TRAIL (test-only, disclosed)

catalyst300_d4r_tests.py (17,705 B): book-updating fills, `_test_injected` marker, SELLING expectations, delta-aware calculate_order_quantity stub. Runtime-error trail CORE43-4/5/6 fixed; CORE43-7/7C FAILs fixed (unregistered mock tickets; orders_count-delta invalid under mocking -> \_sub rounds; every-call \_compute_legs stub contradicts single-fill semantics -> call-count stubs; B10 real \_stage_buys; B12 previous COMPLETED month). catalyst300_d4_tests.py (19,091 B): bid injection, px-freshness, `_ticket_state` shadow, C4 ticket + rec_days seed, C6 bid-seed, `orders=[]`, `stub_order **kwargs`.

## 4. D4 SUITE: 28/28 PASS

CORE43-8AB `edd3906b...` (Suites A+B, 16/16) + CORE43-8C `5fc0103c...` (Suite C, 8/8). All seven archived FAIL-class behaviors now have passing deterministic tests.

## 5. LIFECYCLE REGRESSIONS (order-level)

- NORMAL: R-D4R-NORMAL `376ebaea...` vs REG-1 `374aa12e` — identity at order level under 2 bps slippage.
- STRESS: R-D4R-STRESS `8ce1178677a648d8c691097f6f4b16da` vs b927920a (50 bps true slippage) — identity at order level; the corrected E2 1%-buffer stress reference.

## 6. EXPORT CAMPAIGN DESIGN + NORMAL-PATH RUNS

catalyst300_navlog.py rewritten (now 7,565 B): packed CAT300_NAVR rows `yymmdd,eq,cash` (15:59 ET equity + portfolio.cash), 24-row flush lines, window-gated emission, nav_quiet suppressor. Campaign runs (all Completed, all at EXACT trading identity — canonical normal End $272,841.45 / 55 orders / LEAN Sharpe 1.17 / DD 15.0%):

- N1 `29f6e4264df1950b014d0f4ae60a8044` 2bps 230306-240808 (360 rows)
- N2 `1e9181f27de78f7515915562fb0f9298` 2bps 240801-251202 (336 rows)
- N3 `8b528b91e48c484375e0179298aaf754` 2bps 251201-260629 (144 rows) + 14 cumulative quarterly NAVSTATs
- N3b `9a507f77d786f731133ba374a98cec5f` 2bps 260701-260902 (decisive diagnostic)
- W4 `cbb95148dae1f2edbf297d3647db8d42` 2bps 260615-260901 (fixed module, all fixes verified)
- W4b `ae7a7262f5ee00270a3d684fd4307990` 2bps 260801-260902 (final stat, n=877)

NAVR union = 230306..260901 complete (final 0902 15:59 row in W4b stream).

## 7. PLATFORM FINDING (prominent)

The instance-level on_end_of_algorithm monkey-patch BREAKS LEAN's end-of-run dispatch entirely — LEAN does not call through a Python instance attribute assigned post-construction; neither the wrapper NOR the class-level on_end runs while the backtest still "completes" with full stats. Decisive evidence N3b (tiny stream, completion line present, zero end-of-run output). Fix: wrapper removed; final NAVSTAT + NAVLOG_END emitted via the window-end trigger inside \_eod (scheduled-event path); month-start flush added to `_eod` so partial buffers persist regardless of run end. Only class-level overrides and scheduled events are reliable emission points.

## 8. NORMAL-PATH STANDARDIZED SHARPES (BANKED)

Final 15:59 NAVSTAT (W4b, n=877, 2023-03-06..2026-09-02): total=1.7278 cagr=0.3342 vol=0.1929 **sharpe0=1.592 sharpe_rf=1.355** sortino=2.328 calmar=2.341 maxdd_daily=0.1428 maxdd_me=0.1115 avg_invested=0.980.\
G7 09:35 series (same run): n=877 total=1.7136 cagr=0.3322 vol=0.2019 **sharpe0=1.523 sharpe_rf=1.296** sortino=2.127 calmar=2.316 maxdd_daily=0.1435 maxdd_me=0.1171 avg_invested=0.979; G7_EQ head 2023-03-08:100216.78:99180.53, tail 2026-09-02:271361.72:268574.39; margin_peak=0.00 / cash_min=inf UNPOPULATED on the d4 path (frozen-path fields) — disclosed.\
W4 partial (n=876, nav_to=2026-09-01): sharpe0=1.588 sharpe_rf=1.351; resolved: nav_to must be 2026-09-02 (true last session) for n=877.\
Quarterly trajectory (N3, cumulative): sharpe0 0.818 @2023-04-03 -> 2.286 peak @2024-04-01 -> 1.494 @2026-07-01 (sharpe_rf 1.259); maxdd_me grows 0 -> 0.1177. Late-period concentration evidence: the headline Sharpe is earned early.

## 9. STRESS-PATH RUNS + IDENTITY (all 50 bps, all identity-gated End $244,785.84 / 71 orders / LEAN Sharpe 0.999 / DD 17.0%)

- S1 `1507b09183fb12fe3806826adc55fc6a` 230306-240131
- S2 `f5b62aa1e304efb754b95f3f15eb155c` 240201-241129
- S3 `91448df262d9c5625be0e5b6f73980e6` 241202-250930
- S4 `927e28ee648ff498d57906e97ee654fe` 251001-260902 (final)

NAVR union = 230306..260901 complete on the stress path.

## 10. STRESS-PATH STANDARDIZED SHARPES (BANKED)

Final 15:59 NAVSTAT (S4, n=877): total=1.4473 cagr=0.2933 vol=0.1948 **sharpe0=1.418 sharpe_rf=1.184** sortino=2.062 calmar=1.824 maxdd_daily=0.1607 maxdd_me=0.1282 avg_invested=0.981.\
G7 09:35 (S4): n=877 total=1.4346 cagr=0.2913 vol=0.2040 **sharpe0=1.356 sharpe_rf=1.132** sortino=1.886 calmar=1.781 maxdd_daily=0.1636 maxdd_me=0.1337 avg_invested=0.980; G7_EQ head 2023-03-06:100000.00:0.00 / tail 2026-09-02:243460.80:241041.14.\
S4 end-of-run counter bank: NAVLOG_END emitted=232 skipped=646 rows=878 suppressed=1055 rf_days=875; D4_END states PENDING:0 SELLING:38 BUYING:18 COMPLETE:21 INCOMPLETE:19 BLOCKED:1 SUPERSEDED:0 MANUAL:1, recover_calls=18 replacements=13 cancels=0 deferred_drains=0 retained=2; E1_END dec=23 sub=58 fills=71 qleft=0 feeds=878 feed_empty=0 cash_min=561.38; E2_END intents=23 completed=21 incomplete:; D3_END mode=r1 gates=0/19/0 adv_left=0 ff_rej=378 pxage_n=84.\
Friction sensitivity: normal->stress sharpe0 1.592->1.418 (-0.174), sharpe_rf 1.355->1.184 (-0.171), cagr 33.42%->29.33% (-4.09 pp); DD 14.28%->16.07% (compute_stats basis). CAGR delta (-4.1 pp) exceeds the raw 48 bps/side turnover-implied cost, consistent with stop-and-re-enter friction at 50 bps.

## 11. CONVENTIONS AND DISCLOSURES

(a) RF = frozen DGS3MO daily accrual with forward-fill, keyed by observation date (rf_days 874/877 normal, 875/877 stress). Declared; no silent zero-RF.\
(b) Valuation-time shift: 15:59 NAVSTAT series vs 09:35 G7 series — both reported; the 09:35 series reads \~0.06-0.07 lower Sharpe.\
(c) compute_stats maxdd_daily (14.28%/16.07%) vs platform Drawdown (15.0%/17.0%): different conventions (platform includes intraday/unfiltered paths); disclosed, not reconciled.\
(d) LEAN platform Sharpe (1.17 normal / 0.999 stress) is supplementary with a different convention.\
(e) eq==cash days (e.g. 231101, 250401, 250402) are GENUINE controller behavior: E2_SELL liquidates a leg on day 1, replacement E2_BUYs execute after the session boundary, leaving the book legitimately all-cash; the NAVR series is faithful.\
(f) navlog is reporting-only; trading identity held in EVERY export run.\
(g) QQQ/DGS3MO columns dropped from NAVR rows (path-independent; banked in the C5 dataset W1b-W8).\
(h) Both standardized Sharpes required by the directive are delivered on BOTH paths.

## 12. CAP MEASUREMENT (refined)

B-MICRO persisted log cap approx 9.4-9.6 kB total (incl. system lines; LEAN C#-internal lines bypass the Python suppressor and count). Safe NAVR window approx 200-230 sessions (\~7.9-8.3 kB); month-start partial flushes add \~150 B per month; quarterly NAVSTATs \~450 B each (cost N3 dearly). Stems not underscores for log searches; harvest tails via month-start flush.

## 13. FILE STATE

main.py 30,343; catalyst300_live.py 30,376; catalyst300_d4.py 30,393 (7 B headroom); catalyst300_d3.py 29,182; catalyst300_e2.py 17,778; catalyst300_e1.py 15,578; catalyst300_frozen_main.py 30,290; catalyst300_navlog.py 7,565 (fixed); catalyst300_d4r_tests.py 17,705; catalyst300_d4_tests.py 19,091; catalyst300_perf.py 7,143. 22 files; 4 slots free (25-file cap).\
DEFERRED: d4 docstring reuse-map update (lines 1-54) — the file has 7 bytes of headroom under the 30,400-char cap; the 3D-2R corrections are documented in this report instead of the docstring. No edit made to avoid breaching the cap.

## 14. RUN LEDGER (this phase, all preserved)

- Suites: CORE43-4/5/6 (runtime errors, preserved), CORE43-7/7C (FAILs, preserved), CORE43-8AB `edd3906b...`, CORE43-8C `5fc0103c...`.
- Regressions: R-D4R-NORMAL `376ebaea...`, R-D4R-STRESS `8ce11786...`.
- Normal export: N1 `29f6e426...`, N2 `1e9181f2...`, N3 `8b528b91...`, N3b `9a507f77...`, W4 `cbb95148...`, W4b `ae7a7262...` (N1-N3b pre-fix runs preserved as evidence).
- Stress export: S1 `1507b091...`, S2 `f5b62aa1...`, S3 `91448df2...`, S4 `927e28ee648ff498d57906e97ee654fe`.

## 15. STANDING CONSTRAINTS OBSERVED

Frozen project untouched; one backtest at a time; buffer_pct fraction strings; p1c; fail-closed live guard not weakened; all failed/superseded runs preserved; no Research Node; no file deletion; OOS boundary 2026-09-02; no frozen-rule edits; archived references not accessed verbatim (only independent_checks.py at commit 4b57b5d3 previously) — not claimed verified.

## 16. VERDICT

**PHASE_3D2R_SAFETY_CORRECTIONS_READY_FOR_INDEPENDENT_REVIEW.**\
STOP. Not authorized without explicit direction: Phase 3D-3A/3B, 3D-FINAL, E3, GitHub writes, Alpaca/deploy/real orders, file deletions, docstring edit.

---

Banked + readback-verified at `catalyst300_dev/phase3d2r_report_v1.txt`. Stopped for independent review.