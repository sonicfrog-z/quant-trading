# Phase 3D-2 Evidence-Closure Addendum

Disposition honored: `PHASE_3D2_CONDITIONALLY_ACCEPTED_PENDING_SOURCE_VERIFICATION`. Evidence only; source untouched; zero new runs this session (one order-book read, source reads, docs).

## 2. Native LEAN Reuse Assessment

Report table (unchanged from item 1), reconciled with actual source:

| Item                        | Detail                                                                                                                                                                                                                                                                                                 |
| :-------------------------- | :----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Native APIs actually used   | `market_order` (d3:304/415/490, e2:172/215), `limit_order` (probes only), `OrderTicket.cancel`, `transactions.get_open_orders()` / `get_order_ticket()`, native `Portfolio`/`Security.price`, `before_market_close`/`after_market_close`/`every_day` schedules, native order dedup via order-id events |
| Custom retained             | centralized D0-A gate (`d3._gate`), native `bar.end_time` freshness (`d3._px_fresh`), single-owner advancement queue (`_adv_q`/`_drain`), breaker priority (`execute`)                                                                                                                                 |
| Removed/simplified          | E1/E2 fixed-time stage events (replaced by T-10 event-driven); frozen `set_holdings` execution path                                                                                                                                                                                                    |
| Custom still required       | D0-A gate, breaker supersession, bounded recovery budget — no native equivalent                                                                                                                                                                                                                        |
| Effective market-order path | see below                                                                                                                                                                                                                                                                                              |

Reconciliation — the reviewer is correct and the report's §7 phrasing ("frozen SetHoldings path") was wrong terminology. D4 does NOT use `set_holdings`. It inherits the E2 staged architecture: explicit `QCAlgorithm.market_order` calls, sells tagged `E2_SELL` (d3 `_submit_sells`:304, `_retry_stage_a`:415) and buys tagged `E2_BUY` (d3 `_stage_buys`:490), submitted via `_submit_due` (e2:105) and staged per batch. `set_holdings` exists only in the frozen engine and is never on the d3/d4 path. Confirmed sell sequencing: `_submit_sells` sets `it.stage="B"` BEFORE submission (d3:295) so each fill's OEV enqueues advancement; `_drain` checks all tickets filled (`_q` check, d3:395) then calls `_stage_buys`.

## 3. Effective Time-in-Force

No `TimeInForce` is configured anywhere (source search: only one mention, d4 docstring line 29). Effective properties of every strategy order: type=market, `time_in_force` = LEAN default **GOOD_TIL_CANCELED** (docs: Order Properties, "Order is valid until filled (default)"), `outside_regular_trading_hours` = default False (regular sessions only), `use_margin` = unset (null → margin buying power on margin accounts; per R1 P5, the Alpaca CASH request silently becomes MARGIN). Extended-hours eligibility: disabled; all submissions occur inside regular hours via `before_market_close` offsets, and early closes are exchange-relative (12:50 on a 13:00 close, verified REG-1 `D4_FOLD 12:45/12:50`).

Concrete QC/Alpaca limitation: **none**. DAY is supported by the default model and by Alpaca; MOO/MOC `good_til_date` conflicts do not apply (these are plain market orders). The omission was rationale-based, not API-blocked: market orders fill immediately and "TIF doesn't apply to market orders" (docs); in the backtest fill model an unfilled market order does not persist. The residual live risk is a lapsed/unfilled market order persisting as GTC — explicit `default_order_properties.time_in_force = TimeInForce.DAY` is the correct hardening and is a one-line candidate for the 3D-FINAL layer. Order policy unchanged per directive. Independently confirming terminal status before recovery already exists (`_recover` reads `get_order_ticket(oid)`; unknown → category C BLOCKED, d4:308–316).

## 4. Foreign-order Cancellation

Exact path: `_d4_review` (d4:237–246). Ownership criterion = membership in the active batch: `own` = order ids in `it.sells + it.buy_orders`; the stale loop cancels ANY open order whose symbol is in `a._TICKERS` and whose id is not in `own`, when a native ticket exists.

Risk assessment — the reviewer's concern is CONFIRMED PRESENT in the current code:

- Current batch-owned: preserved (cancel only if still open past cutoff).
- Earlier Catalyst-owned (superseded batch): cancelled at the next batch's T-2 review (they are not in `own`).
- Manual orders: any open order on the 9 strategy tickers would also be cancelled — no manual-order exclusion exists.
- Other algorithm orders: same — cancelled by symbol membership alone.
- Unknown-ownership: the loop requires a resolvable native ticket (`tk2 is not None`); tickets that cannot be resolved are not cancelled.

Existing evidence: TM-FOREIGN (09d0dcb9) exercised the outer open-orders guard, which blocks batch starts on foreign orders — the c2 `foreign_open_order` branch and this T-2 stale loop are separate. The manual/unknown-order exclusion is missing; the correct criterion (owned-by-any-Catalyst-batch vs foreign-to-Catalyst entirely) is a named 3D-FINAL change. Not modified per directive.

## 5. Asynchronous Advancement

Reconciliation. Both statements are true and complementary:

- T-10 `_d4_start` → `execute` → `_submit_due` → `_submit_sells`: sells submitted with `it.stage="B"` pre-set; each fill's OEV handler enqueues advancement (`_adv_q`).
- The `oev` wrapper (d4:407–414) holds `_adv_run=True` during `super().oev` — **no submission inside OnOrderEvent**; a queue left non-empty sets `_adv_defer`, and the next `on_data` (d4:416–420) drains.

Actual progression when the final sell fill lands minutes later and fresh prices exist before cutoff: (1) fill OEV → enqueue, defer; (2) next minute slice → `on_data` → `_drain` → `_q` confirms all sells filled → `_stage_buys`: residual sell check → fresh sizing at current minute prices → funding gate (confirmed cash) → buys submitted same session. **Buys CAN advance before the T-2 review event** — the T-2 review is a safety net (cancel still-open orders, defer residue), not the advancement trigger. Defer-to-review applies only when the drain occurs after the T-3 cutoff (then `_recover` returns 0 at `_d4_recover` post-cutoff check and next-session recovery owns it).

Recursive submission inside OEV: structurally prevented by the `_adv_run` hold in `oev` + enqueue-only semantics; replacement rounds are only initiated by scheduled events (`_d4_morning`) or the deferred drain.

Test coverage: the mocked suite exercises the synchronous advancement path and queue mechanics (A7/A8, C5). Honest disclosure: no dedicated test currently covers the true cross-event-cycle path (fill event → deferred flag → next `on_data` drain with real-world timing); in backtests all batches complete synchronously so the deferred branch is exercised only structurally. This is a gap for the 3D-FINAL live validation to close.

## 6. Rebalance Completion

Paths that call `_complete` / mark COMPLETE:

1. e2 `_stage_buys` (via d3:447) when no residual sells AND no buy legs are needed → `self._complete(it)` (e2:284).
2. d4 `_d4_final` (T-1, d4:249–264) when every target's holdings fraction is within tolerance → `_complete(it)`.
3. d4 `_complete` (d4:126–130) guards `if self._active is it` before delegating to e2 `_complete` (which sets `a._executed`, posts capsafe, appends `_sub`, clears `_active`).

`_d4_final` DOES perform reconciliation before the first terminal completion transition — it is not a pure audit; it recomputes `frac` from native `Portfolio` per target and either completes or finalizes INCOMPLETE. Preventing COMPLETE:

- Buys submitted not filled: holdings off target → flagged → `_finalize("final_tolerance")`.
- Relevant orders unresolved: T-2 review cancels them; any unfilled leg again shows up as a holdings mismatch at T-1.
- Mandatory order rejected: holdings mismatch → INCOMPLETE (no order-status audit is separate — the holdings check is the single completion gate).
- Native account state: holdings are read from native `Portfolio` directly, so "reconciliation" IS the native state.

Tolerance rationale: `abs(frac - w) > 0.10 * max(w, 0.01)` — the original 10% investment drift band is a MONTHLY allocation-maintenance re-check in the frozen decision layer (skipping a rebalance when holdings are already close); this execution tolerance reuses the same numeric form but is a per-day completion test during the batch only, not an allocation policy. The `max(w, 0.01)` floor gives an absolute 0.1%-of-TPV tolerance for zero/absent targets so roundoff cannot block completion of liquidations. Unchanged per directive.

## 7. Replacement Budget

Current reliance on `_sub` list-length deltas (`_recover`, d4:338–349): the append sites are d3 `_submit_sells` round records and e2 `_complete` records (verified sites d3:315/421, e1:182/188, e2:121/183/289/299). Measured as binary "did a submission round occur."

Behavior per case:

- Explicit rejection: a real native rejection still goes through the submission loop → round appended → attempt charged (correct). Note: backtests produce no native market-order rejections for equity; S3 synthetic-rejection covered the classification path.
- Submission exception: `market_order` raising escapes `_submit_sells` before the append → attempt refunded; the exception propagates to the schedule handler (in live, LEAN surfaces handler exceptions). Fail-closed by accident rather than design — disclosed.
- Unknown outcome: `get_order_ticket(oid) is None` → category C, BLOCKED, no resubmission (d4:308–316) — attempt never charged.
- Multiple legs in one replacement round: counted as 1 (binary), not per-leg — disclosed.
- Duplicate callbacks: deduped at the order-id level (DUPCB probe 41cdff40 PASS); `_sub` counts rounds, not callbacks.
- New-session budget reset: none — `it.replacements` is per-batch-lifetime (budget=2); the per-session counter is `_rec_days` (horizon=2 days → MANUAL).
- Two-session horizon exhaustion: `_d4_morning` `_rec_days > horizon` → state MANUAL, `_active=None` (d4:368–372).

Refund risk honestly stated: a real attempt that submits SOME legs then hits a mid-loop gate block appends nothing → refunded while orders went out. Correct for the all-blocked case (no orders), an edge for the partial case. The authoritative submission-attempt marker ALREADY EXISTS and is native: the per-leg `OrderTicket` returned by `market_order` (order_id + status) — `_sub` is only a round diagnostic. The measurement is consistent with the native marker except the partial-submission edge above.

## 8. Target Validity and Breaker Priority

Exact source paths:

- Processed signal identity: `_live_sig_done` advanced in `_live_decision` (frozen live.py); the snapshot is captured at enqueue (`BatchIntent(tag, snap, targets, date)`, e2:110) and carried on the batch.
- Retained desired allocation: `it.targets` (BatchIntent) — recovery re-derives legs from ACTUAL holdings against the ORIGINAL `it.targets` (`_d4_morning` → `_recover` → `_compute_legs`, d4:313–316), never recomputing the FSM signal.
- Next-session recovery: `_d4_morning` at 09:45 (d4:359–378), horizon=2.
- Superseded batch: `execute()` (d4:384–403) — marks SUPERSEDED, clears its own queue prefix, keeps open orders ("old open orders NOT blindly cancelled; review owns them"), sets `_active=None`.
- Breaker priority: `tag.startswith("CAT300_CB_")` → immediate `super().execute` bypassing supersession (d4:384–386); a queued breaker ahead of a monthly submission defers the monthly (d4:387–391).
- Late events of an older batch: enqueued only for the owning batch tag; supersession pops the old tag's prefix (`while self._adv_q and self._adv_q[0][0] == it.tag`, d4:395–396).

Rollback: e2 `_rollback` (e2:295–300) resets `a._live_sig_done = snap` — but it is called ONLY from `_submit_due` (e2:126/130) BEFORE any submission, i.e., when the batch is refused outright (probe / `_live_allow_execution`). A batch that owns the book mid-flight cannot be rolled back; there is no mid-batch signal reset. So the processed signal cannot be silently reset while orders are outstanding.

Unresolved old buy vs new risk-reducing breaker: supersession deliberately does NOT cancel old open orders; the breaker batch's own reducing orders are submitted immediately, and the stale old buy is cancelled at the breaker batch's T-2 review if still open. Window: old buys are market orders filling same-minute, so exposure risk is near-zero but not contractually zero — disclosed.

Queue-priority tests vs safe execution of the superseding target: C5 proves the priority DECISION (ordering/supersession mechanics); actual safe execution of the superseding target is evidenced at order level only by the canonical 52-order books in normal runs (correct date/asset sequence through all regimes). These are distinct evidence classes as the reviewer notes.

## 9. Test and Regression Evidence

- 28-test suite preserved: source `catalyst300_d4_tests.py` (16,394 B) corresponds to the suite that produced R-D4-TESTS-4-C (784bd4fd, d4_suite=c) + R-D4-TESTS-3 (d5703cb6, full matrix); failed/superseded runs TESTS-1 (c0394b91) and TESTS-2 (1933dd61) preserved.
- Exact effective parameters: REG-1 `374aa12e` = {buffer_pct 0.01, capsafe 1, d3_mode r1, d4 1, e1_quiet 1, fee_bps 0, g4b 1, mode e1a, quiet_log 1, slippage_bps 2, variant p1c}; REG-50BPS `b927920a` = identical except slippage_bps 50 (both read from parameterSets this session).
- 50-bps modeled fill friction: boot order XLE 1154 @ 86.16865 (REG-50BPS, read this session) vs 2bps boot XLE 1154 @ 85.757146 — same quantity, implied RAW base 85.740; 85.740 × 1.005 = 86.16870 vs fill 86.16865 (exact to LEAN fill rounding), and × 1.0002 = 85.757148 vs 85.757146. Fees $0.00 with fee_bps=0; friction is the slippage model only.
- Full-window completion/funding summaries: **NOT AVAILABLE** — `CAT300_D4_END` and per-day funding lines are cut by the \~10 kB B-MICRO head-keeping cap in both runs; zero-recovery-activity is corroborated by the 52-order structure (all month-start, no mid-month/recovery orders, zero invalid). Marked unavailable.
- Per-leg safety evidence: D0-A gate invoked in every submission loop (d3 `_gate` at sells:300, buys:490 path) + suite tests c1/c2/c3 classes; probe evidence stale_px (7b669130), post_cutoff (7761c25b), nocash_sell (c171c7d1), foreign (09d0dcb9), halt_b (a18a525d), dup (c6f2de4b) — all banked in `catalyst300_dev/p3d1_*.txt`.
- Missing/fill-forward Daily data: d3 `_ff_rej` census + `_px_fresh` native bar-end freshness (D0-A), plus banked R-ME-1 and G4B MC/T5 parity (fill-forward cannot register as a delivered final-session bar).
- Unknown submission outcomes: category C BLOCKED path (d4:308–316) + suite coverage.
- Borrowing safety: NOT inferred from margin usage (the LEAN MarginUsageAnalysis advisory 1276-days-below-50% is explicitly not treated as a safety measure); funding is gated on confirmed cash vs sized cost plus friction (`_stage_buys` need/avail, d3:455–474).
- **28 mocked controller tests do not independently verify Alpaca behavior** — they verify controller logic against native-API mocks. Alpaca verification requires the live-init layer.
- Unavailable evidence marked: full-window cash/funding ledgers (log cap), the two standardized daily Sharpe measures (LEAN platform Sharpes reported: 1.136 REG-1 / 0.965 REG-50BPS; the DGS3MO-convention recomputation via the frozen perf module is NOT yet run for D4 and remains mandatory for final integrated acceptance).

## 10. Source and Architecture Inventory

Current DEV project (user ZIP export is the review vehicle; SHA-256 available to the reviewer from the export):

| File                       | Bytes  | Class                                 |
| :------------------------- | :----- | :------------------------------------ |
| main.py                    | 30,321 | entry/dispatch (probe params)         |
| catalyst300_live.py        | 30,398 | live-ready engine (Phase 3B-2B/3)     |
| catalyst300_frozen_main.py | 30,290 | frozen v1.0.0 engine replica          |
| catalyst300_recon.py       | 20,893 | validation only (no trading)          |
| catalyst300_d3.py          | 26,571 | staged execution + D0 gates + probes  |
| catalyst300_d4.py          | 18,797 | rebalance controller                  |
| catalyst300_g4b.py         | 16,943 | parity harness (probe-only)           |
| catalyst300_d4_tests.py    | 16,394 | 28-test suite                         |
| catalyst300_tests.py       | 16,137 | 43-test frozen suite                  |
| catalyst300_e1.py          | 15,004 | minute-R execution layer              |
| catalyst300_e2.py          | 16,708 | batch/rollback/completion layer       |
| catalyst300_core.py        | 10,329 | pure state machines                   |
| catalyst300_perf.py        | 7,143  | standardized perf (frozen convention) |
| catalyst300_minprobe.py    | 6,096  | research-only prerequisite probe      |
| catalyst300_capsafe.py     | 8,702  | capital-safety instrumentation        |
| catalyst300_baseline.py    | 2,823  | regression baseline orders            |
| catalyst300_live_tests.py  | 2,844  | live bootstrap test hooks             |
| catalyst300_navlog.py      | 2,313  | NAV/RF logger                         |
| mia.ipynb / research.ipynb | —      | notebooks                             |

Removable-from-a-consolidated-production-candidate (deferred to 3D-FINAL): research-only injection paths (`d3_scen` probe branches incl. `nocash_sell`/`post_cutoff`/`stale_px`/`foreign`/`hang`/`rejected`, `_scen` e1 branches, `inject_open_order`/`inject_external`/`force_*` hooks), diagnostic-only modules (`catalyst300_g4b.py`, `catalyst300_navlog.py`, `catalyst300_capsafe.py`, `catalyst300_minprobe.py`), `d4_tests`/`d4_suite`/`quiet_log`/`e1_quiet` param gates, duplicate inherited functionality (e1/e2 legacy fixed-time paths subsumed by d3/d4; `_replay`/`e1_replay` duplication; frozen-main replica vs live engine). E3 is CANCELED and removed from all future-work handoffs.

## 11. STOP

No source changes. No reruns. No restart-persistence. No Phase 3D-3. No frozen-project changes. No GitHub writes. No Alpaca connection. No paper or live deployment.

STOP for independent source verification. The exported DEV project ZIP is the verification vehicle; open 3D-FINAL items identified by this addendum: explicit DAY TIF, foreign/manual order-ownership criteria in `_d4_review`, partial-submission budget accounting, cross-event-cycle advancement test, and the two standardized Sharpes.