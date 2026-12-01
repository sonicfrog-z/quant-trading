# Independent review — corrections required

Source ZIP SHA256 ca421983f5696a6b31f759491c950b258ae74c34dcf3e651203675f4048e63bd. 20 files; 18 Python AST checks and 43 investment core tests passed in independent review. E1/E2/live/core/frozen base unchanged from 3C. No LEAN rerun. Seven focused mock tests in independent_checks.py / .txt exercise archived controller class bodies. Six safety failures and one deferred advancement pass (not overall system pass rate).

## Reproduced P0 defects

1. D4 `_finalize` (131–134) marks INCOMPLETE, then D3 `_finalize` (209–217) clears `_active`. D4 morning recovery (343–347) returns on None. Output `lost_incomplete`: active None, recovery_calls 0. C3 manually creates active incomplete intent and misses real transition.
2. D4 `_d4_final` (256–277) uses target weights and 10% relative tolerance; no independent terminal-ticket audit. `false_complete`: submitted buy with zero fill, open_orders=1, COMPLETE/active None. Missing check of non-target holdings. Keep original monthly drift distinct from execution completion.
3. D4 `_recover` (299–304, 326–328) checks only old sells; clears buy_orders. `unknown_buy`: unresolved prior buy lost, new XLE sell submitted, COMPLETE. Require all historical associated buy/sell attempts and unknown submission references reconciled. Empty open-order list insufficient.
4. D4 `_d4_review` (235–244) cancels any non-current-batch order on strategy tickers if ticket exists. `foreign_cancel`: cancel(9). Never cancel unrelated/unknown-owned orders; use affirmative ownership.
5. D4 `_recover` (324–339) refunds replacement budget based on `_sub` diagnostic delta. `budget_refund`: first QQQ sell submitted, second blocked, replacements=0. Consume before first native submission of replacement round, no refund after partial or unknown submission. Direct exception may bypass refund, contrary to addendum's unconditional description; explicitly handle unknown outcomes.
6. D3 `on_data` (127–130) advances `_px_ts` on any bar, including current fill-forward. `fill_forward`: (True,0.0). B5 only tests yesterday's timestamp. Reject genuine fill-forward and ensure sizing price corresponds to genuine observation.

## Additional source risks (not all independently simulated)

R7 same-session recovery incomplete, `_recover` scheduled via morning; R8 global `_rec_days` not reset per batch; R9 MANUAL/SUPERSEDED clear active without retaining unresolved identity; R10 Live INVALID event triggers hard halt before recovery policy; R11 D3 gate relies on cutoff timestamp rather than independent regular session; R12 repeated tag/symbol association risks late event crossing batches; R13 E1 bootstrap history lacks explicit fill-forward protection despite corrected normal feed; R14 actual-live guard logger may touch uninitialized attributes; R15 DAY not configured. Breaker priority tests only establish queue ordering, not safe supersession with old unresolved buy.

Exactly-once clarification: E2 rollback resets `_live_sig_done`, but Live 440–451 `_live_sig_processed` and `_live_pending_info` protect repeated FSM processing. Preserve guard; separate processed signal from execution target and completion, verify blocked/cross-month paths. Do not claim every rollback repeats FSM.

## Passed evidence

`deferred_advance`: no submission during OEV; next OnData submitted XLE buy. Keep deferred single-owner path; real concurrency, accounting synchronization and actual brokerage remain untested. Source and mocked checks do not prove actual Alpaca fills, settlement, DAY or cancellation. 50bps model arithmetic disclosed in addendum. Normal D4 end 267091.24 equals D-R2 T-10; stress 239620.47; 52 orders each. LEAN Sharpe 1.136/0.965; DD 15/17%. Full-window min cash, actual borrowing, completion counts, standardized Sharpes unavailable. Do not infer from margin or order count. Endpoint/OOS comparison needs common dates.

## Test coverage limits

Mia's A6 no active batch, B5 prior-day timestamp, B10 cutoff not retained intent, C1 direct recovery not inherited INVALID event, C3 manually sets active, C5/C6 queue priority not late-fill conflict. 28 logical subitems/24 records reported; mocked native tickets. Prefer end-to-end lifecycle deterministic tests, not more isolated pass counts.
