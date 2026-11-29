# Phase 3B-2 execution engine requirements

The final independent review approved these requirements for handoff. Phase 3B-2 implementation requires separate authorization.

| Area | Requirement from the review |
| --- | --- |
| Execution control | Use Candidate C, Sequential Market, with T−5 from actual exchange close as the initial control. Keep Candidate D, Sequential Marketable Limit, available for comparison. Defer the final timing decision and measure signed price deviation, absolute deviation, both-leg duration and failures separately. |
| Signal timing | Treat today's completed daily close as available only after completion. A decision based on that close is eligible for D+1 execution in this design. Let scheduled callbacks activate intents. Check price freshness and execution eligibility in the execution context after the relevant data arrives. |
| Event ownership | Register the entire planned sell batch and unique local intents before the first sell submission. Capture and enqueue order events, including fills arriving before ticket return. Link them to the resulting order IDs. Drain the queue and apply state transitions from one authoritative execution context. Submit follow-up orders from that context. |
| Sequential sizing | Open the buy step only after all planned sells are fully filled. Reconcile actual positions, usable post-fee proceeds and fresh raw execution prices. Size buys from target deficits using those inputs. |
| Cash and buying power | Retain the 5% cash buffer and the margin-account design with no unintended borrowing. Independently check strategy cash safety, pending-order reservations and order-specific broker buying power without subtracting a reservation twice from the same budget. Model the limit of what market orders can bound before execution. |
| Submission guards | Use actual exchange sessions including early closes and check holidays, allowed trading hours, fresh prices, conflicting orders, funding, and submission deadlines. Evaluate MOC eligibility against the actual close and the applicable cutoff. Keep submission and reconciliation deadlines distinct. |
| Reconciliation | Handle orders according to type, state and expected execution time. Let a valid MOC wait through its expected execution. Bring orders with unknown terminal state into `UNRESOLVED_ORDER` after the applicable deadline. |
| Recovery | Define handling for partial fills, cancel races, late fills, duplicate events, rejections and restarts. Reconcile persistent state against account and broker records before resuming. Cover these paths with targeted fault injection in Phase 3E. |

## Phase 3B-3 signal integration gates

Use one RAW minute subscription per tradable asset and get completed daily inputs through explicit history. Use ADJUSTED daily history as the initial frozen-signal parity control. Keep SCALED_RAW as a research candidate. Where appropriate, use a separate ADJUSTED daily subscription for signal-only symbols.

Validate a consistent basis across history requests and corporate actions, persistent cache adjustments, monthly closes, QQQ ATH, circuit-breaker inputs, restart and replay, and complete signal and state-machine parity. Validate exactly-once processing of completed days and real missing-data and fill-forward behavior using the relevant bar properties.

## Simulation limits and Phase 3F checks

The observed inline fill and asynchronous behavior describe the tested backtests. Capture real event ordering, partial fills, late fills, cancellation, expiry and restart reconciliation in brokerage observation. Confirm actual account type, settlement, spendability, reservations and asset-specific initial and maintenance requirements, including TQQQ. Measure execution latency and recheck cash safety and the proposed execution window under actual broker behavior.
