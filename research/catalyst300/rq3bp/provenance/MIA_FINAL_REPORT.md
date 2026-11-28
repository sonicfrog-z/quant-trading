RQ3-BP — Final Source Restoration & Minimal Acceptance Tests — COMPLETE REPORT

STATUS: ALL SECTIONS (§1–§8) EXECUTED AND CLOSED. DECISION ENUM: FIXED_5PCT_RETAINED.

1. SCOPE AND DIRECTIVE\
   The directive required: (§1) exact restoration of pre-RQ3-BP source per MANIFEST with verification of all files and no inferred code; (§2) confirmation of the 25-file project inventory; (§3) an acceptance gate regression on the restored source with stop-on-failure; (§4) reuse of the existing C1 reserve-ladder evidence without rerunning it, with a comparability caveat; (§5) exactly two new stress runs (BP_400_S50 and BP_500_S50) using newly implemented, labeled diagnostics with the baseline backed up first; (§6) a common-window performance table; (§7) exactly one decision enum; (§8) banking of two evidence files, a second full restoration, and a stop.
2. SECTION 1-2 — SOURCE RESTORATION (COMPLETE)

- MANIFEST.json (7,333 B) fetched from the rq3-final GitHub snapshot (`strategies/catalyst300/snapshots/qc-39591404-2026-11-24-rq3-final/`, `main` branch; schema `incremental_source_recovery`, status SOURCE_FROZEN, 15 python files). Baseline snapshot = qc-39591404-2026-11-21 (commit fa6fde9).
- catalyst300_p2a3g.py restored to 30,263 chars — the last outstanding file. Method: fetched the manifest's P3P_DV source region verbatim (the delta bank did not quote the wrapped call), then applied ONE atomic reverse edit removing the `pit_dv_from`/`pit_dv_to` parameter block and restoring the manifest's wrapped `log("P3P_DV ...")` call. `search_file_content("pit_dv_from")` now returns zero matches.
- SHA256SUMS.txt discovered in the snapshot — authoritative hashes for the four rq3_current files (catalyst300_p2a2.py, catalyst300_p2a3b.py, catalyst300_p2a3g.py, catalyst300_recon.py). This partially resolves the directive's SHA-256 limitation; the remaining disclosure is documented in the closeout (see section 9).
- All 15 root modules verified byte-exact vs manifest sizes:\
  main.py 30,278 / recon 20,893 / p2a2 30,035 / p2a3 6,550 / p2a3b 29,697 / p2a3g 30,263 / p2b1 27,069 / p2b2a 19,581 / p2b2b 24,732 / baseline 2,823 / core 10,329 / history 15,415 / official_alloc 8,956 / perf 7,143 / tests 16,137.
- `read_open_project` confirms exactly 15 root .py files + versions/ = 25 files; no history_tests.py at root; versions/ untouched.

3. SECTION 3 — ACCEPTANCE GATE: PASS\
   GATE7 run `bc7f3067595b840d9b7585d9107d785e` ("RQ3-Final GATE7 acceptance"), params compare_with=1, exports=1, fee_bps=0, mode=strategy, recon_rows=0, slippage_bps=2, variant=p1c. All seven criteria met:

- Orders: 52 submitted, 52 filled, 0 invalid
- Net Profit $144,148.48 EXACT
- Volume $3,905,772.85 EXACT
- CAT300_RECON_SUMMARY months=41 match=41 lev_mismatch=0 sig_mismatch=0
- Max drawdown 13.600%
- pval 0.06547523334049876 EXACT
- CAT300_COMPARE orders=52 baseline=52 matched=15 diffs=37, first diff order#16 TQQQ 2023-12-01 2782 vs baseline QQQ 154 — the known stale-baseline artifact (baseline book is the v9 replica; p1c legitimately differs on the 3 official SL deployments)\
  End $251,675.96 = 100,000 + 144,148.48 realized + 7,527.48 final unrealized mark (OOS tail 2026-08-29), matching the R-RESTORE-GATE reconciliation. Sharpe 1.081 vs GATE6 1.096 = documented tail-window drift. Compile clean.

4. SECTION 4 — C1 LADDER EVIDENCE REUSED (NO RERUN)\
   From `catalyst300/rq3bp_c1_ladder.txt` (all @2 bps, fee 0, same window and tail mark; comparability caveat below):

| reserve | End $      | min cash            | neg days | max_gross | CAGR % | dd % |
| :------ | :--------- | :------------------ | :------- | :-------- | :----- | :--- |
| 5.0%    | 251,675.96 | +3,166.41 (+1.259%) | 0        | 0.9877    | 30.324 | 13.6 |
| 4.5%    | 252,800.35 | +1,833.66 (+0.726%) | 0        | 0.9929    | 30.491 | 13.7 |
| 4.0%    | 253,942.64 | +456.23 (+0.180%)   | 0        | 0.9982    | 30.660 | 13.7 |
| 3.5%    | 255,159.91 | −902.92 (−0.354%)   | 21       | 1.0036    | 30.839 | 13.8 |
| 3.0%    | 256,312.97 | −2,263.98 (−0.884%) | 21       | 1.0089    | 31.009 | 13.9 |
| 2.5%    | 257,516.03 | −3,631.74 (−1.411%) | 21       | 1.0142    | 31.185 | 13.9 |

Zero-borrow crossing ≈ 3.83% (interpolated); borrowing confined to the Apr-2026 window after the single-to-multi rotation, min day 2026-04-02. Comparability caveat: C1 runs carried xle_probe=1 with a one-shot reserve event at 2023-03-07 09:31 plus rq instrumentation; C1-500 End equals GATE7 End byte-equal (251,675.96), confirming the trading paths are comparable.

5. SECTION 5 — NEW STRESS RUNS (COMPLETE, BOTH VERIFIED)\
   Diagnostics (temporary, labeled RQ3BP-FINAL): pre-modification backup banked to `catalyst300/rq3bp_final_pre_stress_backup.txt`. Three minimal edits to main.py (30,278 → 30,380) wiring cash_diag_setup/cash_diag_end from a block appended to catalyst300_p2a3.py (6,550 → 8,687): applies the reserve_pct parameter at initialize, logs raw=parsed=effective, and captures daily (after market open +31 min) min cash, negative-day counts, and max gross exposure.

- Discarded first attempt `225ad8335a42d1f3d488e014ee4b0105`: diagnostics-only runtime error (`portfolio.holdings` is not a Python property; replaced with `abs(float(portfolio.total_holdings_value))`), died 2023-03-06 at the first capture before any order — no evidence impact.
- BP_400_S50 r2 `38fdbf1da3a9b1af6aa702570ad8f3bc` (reserve 0.040, slippage 50 bps): End $228,736.13 (+128.736%), 52/52 filled, 0 rejections, CAGR 26.799%, Sharpe 0.916, Sortino 1.102, dd 15.3%, beta 0.321, pval 0.1057, Volume $3,767,416.88, fees $0. CAT300_CD: min_cash −1,811.20 (−0.7810% @2026-04-02), neg_days=21, 1 episode, max_gross 1.0078, rows=875. VERDICT: 4% reserve BORROWS under 50 bps stress (Reg-T margin, interest not modeled by LEAN) — but zero rejections.
- BP_500_S50 `1b4e4b6788a497a1853778259554193e` (reserve 0.050, slippage 50 bps): End $226,941.88 (+126.942%), 52/52 filled, 0 rejections, CAGR 26.512%, Sharpe 0.912, Sortino 1.096, dd 15.1%, beta 0.318, pval 0.1104, Volume $3,709,502.06, fees $0. CAT300_CD: min_cash +757.59 (+0.3293% @2026-04-02), neg_days=0, max_gross 0.9968, rows=875. VERDICT: 5% reserve STAYS CLEAN — never negative even at 50 bps.

Parameter audit: raw=parsed=effective on both runs (CAT300_CD_RESERVE raw=0.04/0.05). Slippage audit exact: raw XLE 2026-05-01 close $58.08326; the 2 bps GATE7 fill = raw × 1.0002 = 58.094878; the 50 bps fills = raw × 1.005 = 58.373677 (sells: 30.24012 × 0.995 = 30.088911) — 50 bps = 0.50% per fill confirmed on both sides.

May-1-2026 reconciliation (order id-50, the largest single-leg swap): both S50 runs executed the complete 4-leg rebalance — DBMF/PDBC/SGOL liquidations + XLE buy, all four legs FILLED at the 16:00 ET close, no incomplete rebalances, no rejections anywhere in either run.

6. SECTION 6 — COMMON-WINDOW PERFORMANCE TABLE (2023-03-06..2026-08-29, $100k, fee 0)

| Config                | reserve | slip   | End $              | Net %  | CAGR % | Sharpe | Sortino | dd % | beta  | min cash            | neg d | fees |
| :-------------------- | :------ | :----- | :----------------- | :----- | :----- | :----- | :------ | :--- | :---- | :------------------ | :---- | :--- |
| 4% @ 2bps             | 0.040   | 2 bps  | 253,942.64         | +153.9 | 30.660 | 1.087  | NA      | 13.7 | 0.322 | +456.23 (+0.180%)   | 0     | $0   |
| 5% @ 2bps (canonical) | 0.050   | 2 bps  | 251,675.96         | +151.7 | 30.324 | 1.081  | NA      | 13.6 | 0.319 | +3,166.41 (+1.259%) | 0     | $0   |
| 4% @ 50bps            | 0.040   | 50 bps | 228,736.13         | +128.7 | 26.799 | 0.916  | 1.102   | 15.3 | 0.321 | −1,811.20 (−0.781%) | 21    | $0   |
| 5% @ 50bps            | 0.050   | 50 bps | 226,941.88         | +126.9 | 26.512 | 0.912  | 1.096   | 15.1 | 0.318 | +757.59 (+0.329%)   | 0     | $0   |
| QQQ B&H 100%          | —       | —      | NA (return banked) | +143.3 | NA     | 0.98   | NA      | 22.8 | 0.97  | NA                  | NA    | $0   |
| QQQ B&H 95%           | 0.05    | —      | 234,487.18         | +134.5 | NA     | 0.95   | NA      | 22.1 | 0.968 | NA                  | NA    | $0   |

NA = not banked for that config; benchmark rows marked through different tail dates — directional comparison only.

Sensitivities:

- Slippage (fixed reserve): 2 → 50 bps costs −$24,734 End (−9.83% NAV) / −3.81pp CAGR at 5%; −$25,206 (−9.93%) / −3.86pp at 4%. ≈ $515–525 per basis point.
- Reserve (fixed slip): ≈ +0.17pp CAGR per 50 bps of reserve reduction at 2 bps (C1 4.5 → 4.0: +0.169pp); at 50 bps, 5 → 4% = +0.29pp CAGR but crosses into borrowing (+757.59 → −1,811.20).

7. SECTION 7 — DECISION\
   DECISION ENUM: FIXED_5PCT_RETAINED\
   Basis: (i) 5.0% is the only reserve stress-demonstrated no-borrow at BOTH friction levels (+3,166.41 @2 bps; +757.59 @50 bps, never negative); (ii) 4.0% fails no-borrow under 50 bps stress (−1,811.20, 21-day episode) despite being clean at 2 bps; (iii) 4.5% is unproven at 50 bps (the directive capped stress runs at exactly two) with a thin 2 bps cushion (+0.726%) and a 50 bps extrapolation of roughly −$400 — flagged as inference, not evidence; (iv) the utilization cost of 5% is small (\~0.17pp CAGR per 50 bps of reserve) versus the rejection risk at lower reserves (measured threshold between 1.5% and 2.0%) and unmodeled margin interest. This confirms the prior closeout enum with direct stress evidence.
8. SECTION 8 — BANKING AND SECOND RESTORATION (COMPLETE)

- Banked and readback-verified: `catalyst300/rq3bp_final_stress.txt` (method, param audit, run reports, C1 reuse, §6 table, §7 decision) and `catalyst300/rq3bp_final_closeout.txt` (decision, evidence inventory, revert record, SHA-256 disclosure, stop statement). Pre-stress backup was banked earlier.
- Temporary edits reverted (second restoration): main.py — import line removed, reserve line restored to `self.settings.free_portfolio_value_percentage = 0.05`, cash_diag_end call removed → 30,278 chars exact; catalyst300_p2a3.py — entire RQ3BP-FINAL block deleted → 6,550 chars exact.
- All 15 root modules re-verified byte-exact vs manifest sizes post-revert; compile clean (warnings only, all pre-existing standing mirrors). versions/ untouched. GATE7 stands as the acceptance run of the restored state.

9. DISCLOSURES AND LIMITATIONS

- SHA-256: no independent local hash computation via MCP. Mitigated by SHA256SUMS.txt (4 rq3_current files) + MANIFEST sha256 (all 15); verification here = exact byte-size match, which is strong but not cryptographic proof. User can verify via project export.
- Margin interest is not modeled by LEAN; the 4%@50 bps borrowing episode (max −$1,811, 21 days) would carry small real cost.
- The 50 bps column models slippage only (fee_bps=0 per directive); combined fee+slippage configs were not part of this phase.
- C1 Sortino/pval not banked for the 2 bps rows; available only for the S50 runs.

10. STOP STATEMENT\
    Per directive: stopped. No lower-reserve adoption, no frozen-version changes, no GitHub changes, no further research, and no paper/live deployment without your explicit approval. Frozen canonical remains the p1c engine with GATE6 `b6163f0e15b97c448d45c12e46614bcd` as source of record; the project now sits byte-exact at the restored 15-module manifest state.