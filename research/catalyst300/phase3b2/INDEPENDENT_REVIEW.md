# Independent review — conditional acceptance

Approved for archival and subsequent regression, not deployment. Reuse verified frozen Core and single-inheritance wrapper; do not restore historical main.py. Independent source checks confirm R1 fixes: native get_open_orders gate, foreign holdings/short/negative cash checks, hard halt on normal strategy execution, confirmed market value / NAV, missing replay month halt, bootstrap data gate. Reported R1 A4 parity 52 orders and $257,208.02; no independent QC rerun or raw order series.

Remaining defects (line references in R1 catalyst300_live.py):

- P1 lines 384–386: pre-boot queued breaker returns before bootstrap, potential deadlock; update state without submitting before boot, derive latest effective target.
- P2 lines 94–96, 357–371: research-mode guard occurs after inherited initialization and test injection calls order APIs outside common guard. Isolate synthetic tests and make actual live fail closed before any order path. Deployment flag alone must not bypass approval.
- P3 lines 437–458: _step advances state before a blocked execution; signal marker only advances after submission, permitting repeated FSM transition. Decouple processed signal, desired target and execution confirmation.
- P4 lines 217–231: replay boundary based on self.start_date, not actual live clock and monthly decision cutoff. Validate before/after first session decision and completed daily boundary.
- P5 lines 557–612: monthly key and seven-day freshness do not prove last trading day close; equal dates across symbols do not prove current price. Use exchange-calendar-completed observations and separately validate execution freshness. FRED observation timing and breaker staleness policy remain explicit. Do not suppress risk-reducing actions merely because new macro data are late without approval.

Independent mock tests previously reported reproduced P1, P2, P3 with simulated dependencies, not live broker behavior. Case B/C are cold-start historical simulations, not true restart with existing orders. The native set_holdings historical MOC path is E0 research control, not a guarantee of actual live order type. Native calculate_order_quantity divergence in A3 is configuration-specific, not general API failure. Original R1 report missing from Object Store; preserve chat provenance. Full daily return series and standardized Sharpe still required. GATE7 ID recovered from RQ3BP_CLOSEOUT.md; recon.py 20,893 B is correct archived RQ3-FINAL version. No R2; carry P1–P5 as preconditions into Phase 3B-3.
