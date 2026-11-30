\
Here is the complete Phase 3B-2B report, delivered in chat as requested:

---

```
CATALYST 300 - PHASE 3B-2B REPORT v1 (2026-11-29)
Project: Catalyst 300 - DEV (40154865). Frozen project 39591404 untouched.
Directive: Phase 3B-2B (live-ready path), canonical variant p1c.
STOP after this phase for independent review.

```

## 1. SCOPE EXECUTED

- Implementation of the live-ready path (`catalyst300_live.py`) on top of the frozen algorithm.
- Authorized validations: compilation, 43-test suite, canonical regression, hash probes, dynamic replay/restart tests (Cases A/B/C), small mechanism backtests.
- No investment-rule changes. No GitHub writes. No Alpaca connection. No deployment.

## 2. FILE STATE (byte verification)

```
catalyst300_baseline.py      2,823 B   sha fb89f040...
catalyst300_core.py         10,329 B   sha f3dec66a...
catalyst300_perf.py          7,143 B   sha cca05b2d...
catalyst300_tests.py        16,137 B   sha 5daa311f...
catalyst300_recon.py        20,893 B   sha d33fae30...
catalyst300_frozen_main.py  30,290 B   sha 0958ac62105207a5bd01c1d6
   (byte-exact frozen copy; docstring "Catalyst 300 Quant Strategy - Phase 1B
   (corrected implementation)"; __version__ 1.0.0)
main.py                       536 B   live probe (from catalyst300_live import
   Catalyst300Live; class LiveProbe pass). NOT the frozen content - see §11.
catalyst300_live.py        15,744 B   live-ready path implementation (compile
   clean; benign standing lints only: cross-module subclass "has type Any"
   on live 52:23 and main 15:17).

```

Hash probe backtests (all confirm banked shas): -1 `4050323a16d24dce3fc960aa08efaba7`, -2 `0da738ab583a7b7db7b33229e6da69ca`, -3 `dce2f931ec1637571ebecff217d74d3c`, -4 `b863a52e6b8f5c3713a458878e08a832`, -5 `b3b315840d8da7284ed6d1e6031106c4`, -6 `f6a52b0d685598cf825f03b606d4fbc2`, -7 `acd1d38946cca3562b5b03994e19ca83`.

## 3. CANONICAL REGRESSION (baseline for the live-path comparison)

Run P3B2B-CANONICAL-REG, backtestId `52574ad44f334cdfb0ebc04c9151b94e` (frozen main.py content, variant p1c, compare_with=1).

- 52 orders, order-level identity vs the canonical GATE1/GATE7 sequence verified via the orders API (all marketOnClose, created 09:45 ET, filled 16:00 ET on month-start days; TQQQ SL deployments/exits bit-exact; Jul-3 early close filled 13:00 ET).
- End $254,400.06; Net Profit $144,148.48; MaxDD 13.600% (exact); p-value 0.06547523334049876 (bit-identical).
- Data-tail disclosure: outOfSampleMaxEndDate extended to 2026-08-31; End-delta vs the 2026-08-18 canonical value ($253,087.66 family) is +$2,724.10 of pure mark-to-market over the extra tail sessions. Canonical numbers remain as-run.

## 4. 43-TEST SUITE

Run P3B2B-SLTESTS, backtestId `c0f56c99f0796cba94bddf9e8e5f1289`. CAT300_TEST_SUMMARY total=43 failed=NONE. All tests pass on the frozen code (mode=sl_tests).

## 5. PERF-FIX DISCLOSURE

`catalyst300_perf.py` was byte-verified (7,143 B, sha cca05b2d) against the RQ3-FINAL manifest baseline. The perf module used in this phase is the manifest version; no further fixes were made in 3B-2B. (The perf-fix correction history relative to earlier phases is documented in the 3B-1 archive.)

## 6. LIVE-READY PATH DESIGN (catalyst300_live.py)

`class Catalyst300Live(Catalyst300Algorithm)` — SINGLE inheritance (LEAN forbids multiple inheritance when the chain includes the C# QCAlgorithm class; see §8).

- initialize: super().initialize() first (frozen init runs the \_replay override), then live attrs (\_desired, \_confirmed, \_live_exec_day, \_live_fills, \_live_boot_done, \_live_paused, \_live_recon_count, \_cb_queued), daily 09:45 ET tick \_live_tick, CAT300_LIVE_INIT log, live_start param intercept in set_start_date.
- Dynamic replay horizon: \_live_replay_last() = last month-end strictly before self.start_date; identical frozen seed semantics; gap sweep of XLE dailies between replay end and start_date through \_cb.on_close (restart breaker continuity); CAT300_LIVE_REPLAY_SUMMARY.
- \_execute DELEGATES to frozen super().\_execute(targets, tag): the frozen `set_holdings([PortfolioTarget...], True)` path is preserved exactly — canonical 5% free-portfolio-value buffered sizing and canonical marketOnClose order type (verified against the canonical run's order records).
- \_live_reconcile: structural-only trigger (desired name absent from holdings / non-desired name held), with a same-day gate (skips when an execution was submitted today — MOC orders fill at 16:00; a same-tick reconcile would read a stale book).
- \_monthly_decision: exactly-once signal gate (sig > \_live_sig_done), \_live_data_ready gate (IWB/QQQ/BIL month-end closes, T5YIE through sig_end, tradable prices), then \_live_decision → \_step → frozen compare semantics (\_differs vs \_executed or drift > 0.10).
- on_order_event: INVALID halt (CAT300_LIVE_HALT, \_live_paused) / FILLED book refresh; \_cb_act queues breaker actions to the next tick (post-close MOC past cutoff); \_initial_decision deferred to next 09:45 tick (CAT300_LIVE_ENTRY_DEFER).
- Cold-start: on the start session's 09:45 tick no daily bars have arrived → data-readiness pause → boot executes at the NEXT session's tick. Runtime-verified in all three cases.

## 7. DYNAMIC REPLAY / RESTART TESTS — ALL PASS

**Case A (default start 2023-03-06) — LIVE-A4 `59c9efaaa486d757b134e29bf6216151` PASSED:**

- 52 orders = canonical count EXACTLY; 0 invalid; 0 reconcile orders; all 18 decision dates exact.
- MaxDD 13.600% exact. End $257,208.02 vs canonical $254,400.06 (+$2,807.96) — entirely attributable to the single disclosed entry-timing delta (boot fills at the 2023-03-07 CLOSE vs canonical 2023-03-07 OPEN; identical sizing 2,456 XLE shares both). p 0.06524, Sharpe 1.114.
- Quantity deltas (3,505 vs 3,467 TQQQ; 2,813 vs 2,782; 2,428 vs 2,402; 152 vs 154) all attributable to the entry TPV shift.

**Case B (mid-cycle restart, live_start=20240617) — LIVE-B `9cbb572b088adcce14e5727482f94ca3` PASSED:**

- 34 orders = 1 boot + 33 canonical post-restart orders; 0 invalid.
- Boot 2024-06-18 (cold-start pause on 06-17 = the disclosed one-session delay) deployed the canonical XLE/QQQ 50/50 mix with fresh-$100k-scaled quantities; every subsequent decision date and structure matches canonical.

**Case C (submission-day restart, live_start=20250602) — LIVE-C `9bffd73e65a2ac6ec1e492f30816fc24` PASSED:**

- 18 orders; 0 invalid; zero duplicate orders; zero reconcile interventions.
- Boot 2025-06-03 landed EXACTLY on the canonical June-2025 TQQQ/XLE 50/50 allocation (the reconcile design case), then canonical decisions from 2025-08-01 onward; full order book verified through the final 2026-07-01 orders.

Mechanism coverage: MOC eligibility for all 9 tickers proven across A/B/C (every fill MOC); data-readiness pause runtime-verified (cold-start one-session deferral in all three cases); INVALID halt is code-verified only (never triggers on clean runs — by design; exercising it requires a sabotage probe, not run).

## 8. LEAN FINDINGS (platform mechanics, new)

1. Python algorithm classes CANNOT use multiple inheritance when the chain includes a C# class (QCAlgorithm). LiveReadyMixin multiple-inheritance was rejected at initialize. Fix: single inheritance with super() resolving to the frozen class.
2. `calculate_order_quantity` does NOT replicate set_holdings' 5% free_portfolio_value_percentage buffered sizing and ignores pending same-day MOC sell proceeds. Custom delta sizing produced 4 insufficient-buying-power rejects and quantity divergence (TQQQ +3,505 vs canonical +3,467) in the A3 diagnostic run. Delegation to the frozen set_holdings path removes the question.
3. The frozen set_holdings(pts, True) path on daily resolution empirically produces marketOnClose orders created 09:45 ET, filled 16:00 ET — the canonical execution mechanism. (MOC rejected quietly inside the default 15.5-min SubmissionTimeBuffer; early closes handled.)
4. Both the frozen month-start schedule AND the live daily tick fire at 09:45 on month starts: the exactly-once signal gate prevents double decisions, and the same-day reconcile gate prevents same-tick double execution.

## 9. DISCLOSED EXECUTION-TIMING DELTAS (live vs canonical)

- Entry deferred one session by the cold-start pause: boot fills at T+1 CLOSE vs canonical T+1 OPEN (+$2,807.96 End in Case A).
- Breaker actions queue to the next tick (post-close MOC past cutoff).
- Replay gap-sweep semantics: state-only continuity for restarts (verified in B/C).\
  None of these alter signal dates, allocation targets, or order structures — they are execution-mechanics deltas of the live wrapper, quantified in Case A and bounded elsewhere by case parity.

## 10. DEBUGGING TRAIL (superseded runs, kept as evidence)

- LIVE-A original `d45e56f111a3109088e62900f470fcde`: runtime failure — multiple-inheritance rejection (finding 8.1).
- LIVE-A2 `2336b2697743fb685b74591c6b909a6d`: runtime failure at first fill — \_live_fills uninitialized in on_order_event (fixed; all live attrs enumerated and initialized).
- LIVE-A3 `676eec054cb9f39ab2ba1431142bd294`: divergence run — 64 orders vs 52, duplicate RECONCILE executions on month starts (same-tick reconcile reading a stale pre-fill book), 4 IBP rejects (custom calculate_order_quantity sizing), next-day unwinds. Root-caused and fixed by (a) delegating \_execute to the frozen set_holdings path and (b) the same-day reconcile gate. Retained as the diagnostic evidence for findings 8.2 and the reconcile lesson.

## 11. MAIN.PY STATE AND RESTORE PATH (open item)

main.py currently holds the 536-B live probe (compile clean; all live-path runs executed through it). The frozen canonical content is byte-exact in `catalyst300_frozen_main.py` (30,290 B, sha 0958ac62105207a5bd01c1d6). An in-agent transcription restore was NOT performed: the file-read tool's context caps fragment a 30 kB readback at unpredictable seams, and stitched transcription is the documented failure mode of two prior restore incidents. Proven user-side restore path: open the code snapshot of canonical-regression run `52574ad44f334cdfb0ebc04c9151b94e` (which executed the byte-exact frozen main.py) and copy its main.py into the project; after restore, one identity-gate rerun (compare_with=1, variant=p1c, fee 0, slip 2) should reproduce the canonical order book (52 orders) and stats.

## 12. VERIFICATION-CLASS SUMMARY

- RUNTIME-VERIFIED: canonical regression order-level identity; 43/43 tests; Cases A4/B/C full order books; MOC eligibility (9 tickers); data-readiness pause; replay restart-by-re-derivation; breaker gap-sweep continuity (implicit in B/C parity).
- CODE-VERIFIED ONLY: INVALID halt (never triggers on clean data); drift rule (frozen, exercised via canonical parity).
- DISCLOSED DIVERGENCES: entry-timing (+$2,807.96 End, Case A), breaker queue-to-next-tick, quantity scaling on restarts with fresh $100k.

## 13. STOP

Phase 3B-2B COMPLETE. Awaiting independent review. Not started and not authorized without explicit direction: Phase 3B-3, 3C (strict sequential execution), deployment, Alpaca connection, GitHub writes.

---

The report is also banked at `catalyst300_dev/phase3b2b_report_v1.txt` in the Object Store (readback-verified). Note the earlier banked copy had one editing artifact in §7 ("Boot 2024?? no -"); the rewrite above is the clean version — if you download from the Object Store, verify §7 Case C reads "Boot 2025-06-03 landed EXACTLY...".

Memory is updated with the full phase record. Stopped for independent review — no further 3B-2B work required.