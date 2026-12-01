# Independent Phase 3D-2R review — corrections still required

The six previously reproduced failures are fixed in the ported test scenarios; deferred advancement still passes. 43/43 original investment core checks and 28/28 D4R tests pass locally under mocks; 8 additional tests fail. See verbatim review_checks.py and review_checks.txt. These targeted tests are not a global pass-rate measure, nor a native LEAN or Alpaca integration test. Some construct intermediate states to isolate invariants.

## Eight additional reproduced failures

1. `outstanding_recovery`: `_unknown_outcomes` rejects only unknown status, not open tickets. With old submitted QQQ buy, `_recover` submits QQQ -460, old_open=1, state SELLING, refs=2. Require terminal/reconciled prior attempts and no conflict, not just known ID.
2. `rejected_replaced`: `_audit_complete` rejects any historical INVALID order permanently, even with successful replacement and target reached. Result `(False, 'rejected_leg QQQ (orders)')`. Terminal rejection should remain historical evidence, not prevent completion once the residual is legitimately resolved.
3. `placeholder`: planned `(QQQ,10,None)` in `it.sells` reported unknown. Distinguish not attempted vs attempted with unknown response. Only actual unknown submission blocks recovery.
4. `blocked_retained`: after unknown buy becomes canceled, next-session selection ignores retained BLOCKED batch, recovery_delta=0. Reconcile and observe blocked attempts within per-intent horizon without automatic clearing of unknown or hard halt.
5. `old_event`: old QQQ sell event enqueues active B000036 instead of owner B000037. D3.oev matches ticker, not native order ID; unique bid alone insufficient. Wrong advancement association reproduced, not a proven duplicate submission.
6. `stale_recovery`: old retained target reselected after newer target marked complete, old_recovered=1. Test isolates selection with constructed newer target. Maintain one current authorized target identity; retained history only for reconciliation.
7. `invalid_price`: actual `_gate` returns True for zero Security.price despite current timestamp. Validate positive finite price and consistency with genuine observation.
8. `morning_window`: 11:00 gate passes with no cutoff marker, despite need for bounded morning recovery. Require actual exchange session plus explicit per-intent recovery deadline.

## Remaining R7–R15

R7 same-session recovery path incomplete; R8 per-batch counters improved but repeated blocked checks need distinct eligible-session accounting; R9 retention improved but supersession/manual need non-executable unresolved identities; R10 message-string INVALID classification needs authoritative rejection and corrected cause, preserve hard halt; R11 native session check improved, morning cutoff absent; R12 order ID event association missing; R13 replay/history lacks comprehensive completed genuine Daily and month-end checks; R14 guard initialization improved in source, real-live remains prohibited; R15 DAY properties added, actual Alpaca propagation unknown.

## Trading identity and completion

Earlier R-D4R-NORMAL and STRESS reported 52-order identity; later NAVR export campaigns report 55 normal and 71 stress orders, $272841.45 and $244785.84, compared to prior D4 $267091.24 and $239620.47 / 52 each. Exact order lists, identical effective configs/source revisions and matched endpoint data not supplied. Do not treat terminal wealth increases as verified improvement. S4 counters states INCOMPLETE 19, COMPLETE 21, MANUAL 1, recover_calls 18, replacements 13; state transitions not unique batches. E1 dec23 sub58 fills71 cash_min561.38 (sampling scope limited), E2 intents23 completed21, retained2. Reported overnight all-cash dates 2023-11-01, 2025-04-01/02. Completion audit recomputes native legs and rejects any residual; plausible ordinary sizing/price/fee rounding churn and rejected-history terminal failure, but attribution of extra orders not proven. Require frozen approved execution plan, terminal/reconciled order checks and economically justified rounding/buffer tolerance; resize residual only for actual unresolved requirement, not continuous micro-rebalance.

## Reported metrics and limitations

15:59 NAVSTAT W4b normal: CAGR33.42%, vol19.29%, Sharpe0 1.592, historical RF 1.355, LEAN Sharpe1.17, daily DD -14.28%, LEAN DD -15%. S4 stress: CAGR29.33%, vol19.48%, Sharpe0 1.418, RF1.184, LEAN0.999, daily DD -16.07%, LEAN DD -17%. 09:35 G7 variants 1.523/1.296 and 1.356/1.132. Formula verified in perf.py: sqrt252 sample std of daily simple returns or excess returns; DGS3MO `(1+y/100)^(1/252)-1`, observation-date alignment/forward fill; missing initial RF branch can use zero, actual use unverified. n=877 returns implies 878 observations. Fixed 15:59 not confirmed actual session-end especially early closes; integer NAV export; raw daily series and common adjusted QQQ not supplied, point-in-time RF unverified. Historical holdout boundary remains 2026-09-01; report changes it to 09-02 without approval. Keep reported values labeled provisional, no independently recomputed Sharpe or benchmark comparison. End-of-run instance monkey patch failure is Mia-reported platform finding, not independently reproduced. Do not repeat broad export campaign.

## Disposition

PHASE_3D2R_SOURCE_VERIFIED_CORRECTIONS_STILL_REQUIRED. No additional inheritance patch round recommended; consolidate research chain while closing remaining safety issues in 3D-3A, then persistence/monitoring only after safety review. No deployment.
