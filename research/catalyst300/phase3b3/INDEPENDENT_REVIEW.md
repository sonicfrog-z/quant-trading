# Independent review — source-based acceptance limitations

Disposition: `PHASE_3B3_CONDITIONALLY_ACCEPTED_FOR_CAPITAL_EFFICIENCY_RESEARCH`, approved for archive, not deployment. The final source export was inspected; original Core, frozen base, perf, recon and tests are unchanged. 43/43 original Core tests independently pass, not proof of new live code. No independent LEAN rerun, raw CSV, full G2 ledger or actual broker verification.

| Requirement | Independent finding |
|---|---|
| P1 preboot deadlock | live.py 372–382 clears queued breaker preboot, boot 428 derives latest effective allocation. Accepted. |
| P2 test isolation | Tests separated, but live.py 96 calls parent initialization before guard at 107; nonstrategy modes return first (97–98); deploy_authorized=1 override exists. Hard fail-closed actual-live entry before any parent path required. |
| P3 step-once | live.py 440–451 retains processed signal and pending info; repeated attempts reuse info. Accepted major correction; actual execution completion still needs native-order reconciliation. |
| P4 clock | live.py 96 parent init invokes replay, 211 reads _live_deploy_date in live mode before assignment 102; full timestamp and 09:45 boundary still needed. Static defect, not observed live run. |
| P5 month-end | main.py 103–104 me_validator default off; 352 gate only if check_cache and flag; 357 uses latest bar date < last session, so missing final session followed by next-month bar can pass. Need exact date associated with each month-close cache; reject incomplete/fill-forward data; separate FRED and execution freshness. Census counts deliveries, not genuine bars. |

Other observations: G2 41 dates claimed May 2023–July 2026 (39 months inclusive), sl=armed throughout conflicts with reported deployment episodes; reconcile actual ledger, don't alter core. Continuous counters and 43 core tests do not establish before/after 09:45 replay or actual open-order restart; defer full restart drills to Phase 3D, fix as-of initialization in 3C-0. G4-B means raw minute plus adjusted daily signal parity, not extended synthetic history. G6 simulated same fees/slippage due overrides, not broker identity; Alpaca MOC is documented support subject to actual eligibility. G7 raw rows absent, compare QQQ asset benchmark vs investable B&H separately. R0 reported GATE7 $253,233.92 conflicts with archived $251,675.96; keep records separate. Main.py 146–148 samples total_margin_used and portfolio.cash in OnData, not borrowing/intraday safety. In current C5 code asset QQQ uses common dates while strategy uses full _daily; independently verify actual common dates before using figures. B&H early return vs unconditional _me5_flush may leave attributes uninitialized; review during diagnostics isolation.

Do not add another standalone Live Readiness stage. Carry P2/P4/P5 and data parity into 3C-0; preserve source snapshot as research evidence, not a production release.
