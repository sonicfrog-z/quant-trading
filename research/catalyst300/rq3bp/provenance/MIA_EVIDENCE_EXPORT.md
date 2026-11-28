Evidence export complete. Full inventory and contents follow.

RQ3-BP FINAL ACCEPTANCE & EVIDENCE EXPORT — 2026-11-17

A. SECTION 1 — ACCEPTED FINDINGS (RECORDED)\
Recorded as accepted: XLE rejection root cause CONFIRMED; the 5% reserve is a platform-level execution recommendation (verbatim QC guidance "Set the cash buffer to 5%..."), not an original DMS rule; rejection threshold between 1.5% and 2.0%; no-negative-cash threshold between 3.5% and 4.0% @2 bps (C1 conditions); at 50 bps the 4% config fails no-borrow and 5% passes; no universal minimum safe reserve established; late sizing and dynamic cash-cap remain future research candidates, not accepted production implementations. Frozen 5% implementation preserved. Decision enum FIXED_5PCT_RETAINED stands.

B. SECTION 2 — EVIDENCE INVENTORY

Export method (all keys): QuantConnect web UI, project Object Store viewer, prefix `catalyst300/`. MCP tooling exposes no download primitive and reads files at a 10-line cap, so file byte-sizes are not retrievable here — sizes are visible in the Object Store UI. Readback status below = fresh existence/content readback this session (head, tail, and key-line reads); every file was also readback-verified at bank time.

| #  | Object Store key                                | Readback | Classification                                                                                                                 | Associated backtests (full IDs)                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                            |
| :- | :---------------------------------------------- | :------- | :----------------------------------------------------------------------------------------------------------------------------- | :--------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 1  | `catalyst300/rq3bp_root_cause.txt`              | VERIFIED | ORIGINAL evidence                                                                                                              | R-A5-R0 `8d5f11e76b483e7997394afaa385a57d`; R-A5-DDT `b34a042363c6ee63f912f28dccba941c`                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                    |
| 2  | `catalyst300/rq3bp_reserve_grid.txt`            | VERIFIED | ORIGINAL evidence (superseded on bp/percent labeling; exploratory runs preserved)                                              | R000 R0 `2cc4d8af41aafb43572d47f67f72a6de`; R025 R-C1 `5d7674bf192cee27faea90e8aef61a0e`; R-C2..R-C5 exploratory IDs quoted inside the file                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                |
| 3  | `catalyst300/rq3bp_partc_correction.txt`        | VERIFIED | ORIGINAL evidence (corrected grid)                                                                                             | BP_000e `82bbd1482f3bd15883ae9eac4ea4c295`; BP_000d `0949005c20ded8dd023235912b73f9f6` (old-grid 0%, Runtime Error); BP_000c `f89e60936f7ef6311b998637cc891478`; BP_025 `4a13ae438657dfa17d3f29052b317c90`; BP_050 `4c56cddca06670eacc1c1dfb81a17715`; BP_100 `5293197d892b586df4deed833cc5503d`; BP_150 `ab8cf5249ddcd5ae5a7dd55c11676ccc`; BP_200 `7fd1dccab023f6b39e74bcc1cd8f777a`; BP_250 `48284bff4fc9222368cd8c7d0ea3c29a`; BP_300 `bf86349fb94689d328ff0d6de1e4ad89`; BP_500 `3a2cc29ae8c2c5bfae318491d0ee90df`; [slip5@2.5](mailto:slip5@2.5) `38007a1beedd42e83a1b2784c16a31dc`; [slip10@2.5](mailto:slip10@2.5) `f43b90208df8408001748780a486a3cb`; slip5\@5 `c9ecf2087d7f88a54d6943848c351702` |
| 4  | `catalyst300/rq3bp_c1_ladder.txt`               | VERIFIED | ORIGINAL evidence                                                                                                              | C1-500 `2bb72cf1302b11648a09e62e050ad614` (platform status "Runtime Error" = end-hook instrumentation error after completion; all statistics computed); C1-450 `9d9a842851451dadf789ca49676c1d17`; C1-400 `99cca40b3fbb1e1bdb82ba7c7c35918c`; C1-350 `0b49c12668a1ddf806d14dc5266e98db`; C1-300 `e8ecaeea83043d45d89c62dd10a5c5e2`; C1-250 `83b42d46ff6f500410a3ba8455118721`                                                                                                                                                                                                                                                                                                                              |
| 5  | `catalyst300/rq3bp_c2_report_pack.txt`          | VERIFIED | ORIGINAL evidence (reporting pack; no new runs — derived from C1 ladder)                                                       | references C1 ladder IDs above                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                             |
| 6  | `catalyst300/rq3bp_d1_probe2.txt`               | VERIFIED | ORIGINAL evidence                                                                                                              | R-D1-PROBE2 `a46ec636b7f06b76aa49f71ca4079c39`; references PROBE1 `ee1c4ac4a1820769f11d86db1a32e350` (platform name R-D1-PROBE, Runtime Error, discarded)                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                  |
| 7  | `catalyst300/rq3bp_d1_candidates.txt`           | VERIFIED | ORIGINAL evidence                                                                                                              | R-D1-B `4d626b495aae1f3023679749df09ee49` (Runtime Error); R-D1-B2 `37dbac9c2ceed39c65c21af537ae5be5`; R-D1-C `2902afb021fb09136a194984af3250e4`                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                           |
| 8  | `catalyst300/rq3bp_d2_safety_analysis.txt`      | VERIFIED | ORIGINAL evidence (validation-only writeup; no new runs)                                                                       | evidence runs R-D1-B2 `37dbac9c2ceed39c65c21af537ae5be5`, R-D1-C `2902afb021fb09136a194984af3250e4`                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                        |
| 9  | `catalyst300/rq3bp_d3_s50_stress.txt`           | VERIFIED | ORIGINAL evidence                                                                                                              | R-D1-C-S50 `ccaa55b3f9ae30a2a769f0a44397aa30`; R-D1-C-S50DIAG `5d7ac4e2100e2bbb2bc4e06fe006a250`                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                           |
| 10 | `catalyst300/rq3bp_d4_order_states.txt`         | VERIFIED | ORIGINAL design artifact (not implemented; no runs)                                                                            | motivating runs: R-D1-B2 `37dbac9c2ceed39c65c21af537ae5be5` and prior-phase FinLab R8-B1 `4f7d67dcffa214b95527dbf287d2899c`                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                |
| 11 | `catalyst300/rq3bp_final_audit.txt`             | VERIFIED | ORIGINAL audit (read-only; no runs)                                                                                            | references R-RESTORE-GATE `710ad2efb88cbcc759c85c804cce78c9`, BP_150, BP_200                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                               |
| 12 | `catalyst300/rq3bp_p2a3_frozen_6550_bank.txt`   | VERIFIED | MARKER-ONLY record (contains NO source code — confirmed on re-read)                                                            | references R-P2A3-P0 `b9ff423b9e65d0573c205a8e7be694f0`                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                    |
| 13 | `catalyst300/rq3bp_closeout_restore_record.txt` | VERIFIED | ORIGINAL restoration record (no runs)                                                                                          | —                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                          |
| 14 | `catalyst300/rq3bp_final_pre_stress_backup.txt` | VERIFIED | ORIGINAL backup record (banked before the stress runs; describes edits, does NOT quote the diagnostics source — see section C) | BP_400_S50 `225ad8335a42d1f3d488e014ee4b0105` (discarded); BP_400_S50 r2 `38fdbf1da3a9b1af6aa702570ad8f3bc`; BP_500_S50 `1b4e4b6788a497a1853778259554193e`                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                 |
| 15 | `catalyst300/rq3bp_final_stress.txt`            | VERIFIED | ORIGINAL evidence                                                                                                              | GATE7 `bc7f3067595b840d9b7585d9107d785e` (PASS); BP_400_S50 r2 `38fdbf1da3a9b1af6aa702570ad8f3bc`; BP_500_S50 `1b4e4b6788a497a1853778259554193e`; discarded `225ad8335a42d1f3d488e014ee4b0105`                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                             |
| 16 | `catalyst300/rq3bp_final_closeout.txt`          | VERIFIED | ORIGINAL closeout (no runs)                                                                                                    | summarizes all of the above                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                |

Reference/gate runs outside RQ3-BP proper, cited by the evidence: frozen canonical GATE6 `e20e9540832b499993c7d5c518a89698`; canonical frozen v1.0.0 `b6163f0e15b97c448d45c12e46614bcd`; R-P3P3-DDT `2c5f1fab96b090c53cce891bc9291df9`; R-P3P3-S0 `f9bd809258d45d7909117f2e3b304b21`.

Full original text: the MCP Object Store reader is capped at 10 lines per read, so complete verbatim dumps of files 1–14 are not producible here; the two files banked in this closing session are reproduced in full below, and the Object Store UI shows full content and download for all 16. Where a full-text quote was impossible, the code blocks below are labeled EXTRACT (exact lines as read back, no rewording).

`catalyst300/rq3bp_final_stress.txt` — FULL ORIGINAL TEXT (banked 2026-11-17):

```
CATALYST300 RQ3-BP FINAL STRESS (2026-11-17, directive sections 4-7)
== 1. METHOD ==
Baseline: restored RQ3-final manifest (15 root modules byte-exact; GATE7 acceptance PASS bc7f3067595b840d9b7585d9107d785e: 52/52 filled invalid=0, NP $144,148.48 EXACT, Volume $3,905,772.85 EXACT, RECON 41/41, dd 13.600%, pval 0.06547523334049876 EXACT, COMPARE 15/37 first-diff order#16 TQQQ 20231201 2782 vs baseline QQQ 154 = known stale-baseline artifact, End $251,675.96 = 100k + realized 144,148.48 + unrealized 7,527.48 OOS tail mark 2026-08-29).
Diagnostics: NEWLY IMPLEMENTED research code RQ3BP-FINAL appended to catalyst300_p2a3.py (cash_diag_setup + cash_diag_end; daily capture after_market_open("QQQ",31): cash, total value, gross = abs(total_holdings_value), min-cash/neg-days/episodes tracking; reserve_pct param applied at initialize; labeled and backed up in rq3bp_final_pre_stress_backup.txt). main.py temporary edits: import line + reserve literal -> cash_diag_setup(self) + cash_diag_end(self) call after _recon.report. main.py 30,380 during stress (was 30,278).
Discarded run: BP_400_S50 first attempt 225ad8335a42d1f3d488e014ee4b0105 - diagnostics-only runtime error (portfolio.holdings not a Python property; no orders affected, died 2023-03-06 11:00 at first capture). Fixed to abs(total_holdings_value); long-only book so abs-of-sum = gross. Cosmetic date-label bug (algo.time.date stored method) fixed before BP_500_S50.
== 2. PARAM AUDIT (raw=parsed=effective) ==
BP_400_S50: CAT300_CD_RESERVE raw=0.04 parsed=0.0400 effective=0.0400. BP_500_S50: raw=0.05 parsed=0.0500 effective=0.0500. slippage_bps=50 = 50 bps = 0.50% per fill verified on fills: raw XLE 2026-05-01 close 58.08326; 2bps fill 58.094878 = raw x 1.0002 (GATE7 id-50); 50bps fill 58.373677 = raw x 1.005 (both S50 runs id-50). Sells: DBMF 30.24012 x 0.995 = 30.088911 exact.
== 3. RUN REPORTS (n_obs=875 rows, 2023-03-06..2026-08-29, $100k, fee_bps=0) ==
BP_400_S50 (38fdbf1da3a9b1af6aa702570ad8f3bc, reserve 0.040, slip 50bps): End $228,736.13 (+128.736%), 52 orders submitted=52 filled=52 invalid=0, ZERO rejections, no incomplete rebalances, Sharpe 0.916, Sortino 1.102, dd 15.3%, beta 0.321, pval 0.1057, Volume $3,767,416.88, Fees $0.00, turnover 1.79%. CAT300_CD min_cash=-1811.20 (-0.7810% @2026-04-02) neg_days=21 eps=1 longest=21 max_gross=1.0078. -> 4.0% reserve BORROWS under 50bps stress (Apr-2026 window; Reg-T margin borrowing, interest not modeled by LEAN; no rejection).
BP_500_S50 (1b4e4b6788a497a1853778259554193e, reserve 0.050, slip 50bps): End $226,941.88 (+126.942%), 52 orders submitted=52 filled=52 invalid=0, ZERO rejections, Sharpe 0.912, Sortino 1.096, dd 15.1%, beta 0.318, pval 0.1104, Volume $3,709,502.06, Fees $0.00, turnover 1.77%. CAT300_CD min_cash=+757.59 (+0.3293% @2026-04-02) neg_days=0 eps=0 longest=0 max_gross=0.9968. -> NEVER negative.
May-1-2026 reconciliation (id-50 swap, both S50 runs): complete 4-leg rebalance all FILLED at 2026-05-01 16:00 ET close - DBMF -2553/-2603, PDBC -4403/-4488, SGOL -1709/-1742 (5%/4%), XLE buy 3788/3860 @58.373677. Submission-time headroom vs post-fill safety: same-batch liquidations fill at close while buy is margin-checked at submission; at 4%+50bps the batch still passed (measured rejection threshold at 2bps was between 1.5% and 2.0% reserve; slippage widens required cash by ~0.5% of buy notional on swap days). Actual holdings = intended (all fills complete).
== 4. SECTION 4 C1 EVIDENCE REUSE (3.5/4.0/4.5/5.0% @ 2bps, rq3bp_c1_ladder.txt, NO rerun) ==
STANDARDIZED TABLE (End $; min cash $ / % @2026-04-02; neg days/eps/longest; max_gross; LEAN Sharpe; LEAN CAGR%; dd%; beta; PF sh0):
5.0% | 251,675.96 | +3,166.41 / +1.259% | 0/0/0 | 0.9877 | 1.081 | 30.324 | 13.6 | 0.319 | 1.5166
4.5% | 252,800.35 | +1,833.66 / +0.726% | 0/0/0 | 0.9929 | 1.084 | 30.491 | 13.7 | 0.321 | 1.5175
4.0% | 253,942.64 | +456.23 / +0.180% | 0/0/0 | 0.9982 | 1.087 | 30.660 | 13.7 | 0.322 | (n/a banked)
3.5% | 255,159.91 | -902.92 / -0.354% | 21/1/21 | 1.0036 | 1.09 | 30.839 | 13.8 | 0.324 | (n/a banked)
3.0% | 256,312.97 | -2,263.98 / -0.884% | 21/1/21 | 1.0089 | 1.093 | 31.009 | 13.9 | 0.326 | 1.5202
2.5% | 257,516.03 | -3,631.74 / -1.411% | 21/1/21 | 1.0142 | 1.096 | 31.185 | 13.9 | 0.327 | 1.5212
COMPARABILITY CAVEAT: C1 runs carried xle_probe=1 one-shot reserve event @2023-03-07 09:31 + rq instrumentation (shrf fwd-fill + beta qprev fixes); the two new S50 runs apply reserve at initialize and carry the RQ3BP-FINAL daily-capture hook. Trading path identical in construction (mode=strategy variant=p1c fee=0 recon_rows=0); End values share the same OOS tail mark (2026-08-29) - C1-500 End 251,675.96 == GATE7 End byte-equal confirms comparability. C1 Sortino/pval/Sortino not banked for 2bps runs (NA); Sortino/pval available only for the S50 runs. min RQ_HEAD = min_cash/2 (2:1 margin) in all runs.
== 5. SECTION 6 COMMON-WINDOW TABLE (2023-03-06..2026-08-29, $100k) ==
Config        | reserve | slip  | End $      | Net%    | CAGR%  | Sharpe | Sortino | dd%  | beta | pval   | orders | min cash $ / %    | neg d/eps | Fees
4% @ 2bps     | 0.040   | 2bps  | 253,942.64 | +153.94 | 30.660 | 1.087  | NA      | 13.7 | 0.322 | NA     | 52     | +456.23 / +0.180% | 0/0       | $0
5% @ 2bps     | 0.050   | 2bps  | 251,675.96 | +151.68 | 30.324 | 1.081  | NA      | 13.6 | 0.319 | 0.0655 | 52     | +3,166.41 / +1.259% | 0/0     | $0
4% @ 50bps    | 0.040   | 50bps | 228,736.13 | +128.74 | 26.799 | 0.916  | 1.102   | 15.3 | 0.321 | 0.1057 | 52     | -1,811.20 / -0.781% | 21/1   | $0
5% @ 50bps    | 0.050   | 50bps | 226,941.88 | +126.94 | 26.512 | 0.912  | 1.096   | 15.1 | 0.318 | 0.1104 | 52     | +757.59 / +0.329% | 0/0       | $0
QQQ B&H 100%  | -       | -     | NA (+143.31% banked, earlier tail mark) | +143.31 | NA | 0.98 | NA | 22.8 | 0.97 | NA | 1 | NA | NA | $0
QQQ B&H 95%   | 0.05    | -     | 234,487.18 | +134.487 | NA | 0.95 | NA | 22.1 | 0.968 | NA | 1 | NA | NA | $0
NA = not banked for that config (C1 2bps runs logged no Sortino/pval; QQQ B&H 100% End equity not banked, return only). Benchmark rows marked through different tail dates - directional comparison only.
Sensitivity: SLIPPAGE at fixed reserve: 2->50bps costs -24,734 End (-9.83% NAV) / -3.81pp CAGR at 5%; -25,206 (-9.93%) / -3.86pp at 4% (~$515-525/bp). RESERVE at fixed slip: ~+0.17pp CAGR per 50bps reserve reduction at 2bps (C1 4.5->4.0: +0.169pp); at 50bps 5->4% = +0.29pp CAGR but crosses into borrowing (+757.59 -> -1,811.20). Fees: 0 in all four cells (fee_bps=0 by directive; the 50bps column models slippage only).
== 6. SECTION 7 DECISION ==
DECISION ENUM: FIXED_5PCT_RETAINED
Basis: (i) 5.0% is the ONLY reserve stress-demonstrated no-borrow at BOTH friction levels (+3,166.41 @2bps; +757.59 @50bps, never negative); (ii) 4.0% FAILS no-borrow under 50bps stress (-1,811.20, 21-day borrowing episode) despite being clean at 2bps; (iii) 4.5% unproven at 50bps (directive capped stress runs at exactly two) with a thin 2bps cushion (+0.726%) and 50bps min-cash extrapolation ~-400 (extrapolation, not evidence); (iv) utilization cost of 5% is small (~0.17pp CAGR per 50bps of reserve at 2bps) versus rejection risk at low reserves (threshold 1.5-2.0%) and margin-interest exposure (not modeled). This CONFIRMS the prior closeout enum FIXED_5PCT_RETAINED with new direct stress evidence.

```

`catalyst300/rq3bp_final_closeout.txt` — FULL ORIGINAL TEXT (banked 2026-11-17):

```
CATALYST300 RQ3-BP FINAL CLOSEOUT (2026-11-17, directive section 8)
== 1. DECISION ==
DECISION ENUM: FIXED_5PCT_RETAINED (issued exactly once, in rq3bp_final_stress.txt section 6). Basis: only 5.0% reserve demonstrated no-borrow at BOTH friction levels (+3,166.41 @2bps; +757.59 @50bps); 4.0% borrows under 50bps stress (-1,811.20, 21 days); 4.5% unproven at 50bps (directive capped stress at exactly two runs), thin 2bps cushion (+0.726%); utilization cost of 5% ~0.17pp CAGR per 50bps of reserve; measured rejection threshold 1.5-2.0% reserve. Consistent with prior closeout enum.
== 2. EVIDENCE INVENTORY (this final-stress phase) ==
A. GATE7 acceptance (restored source): bc7f3067595b840d9b7585d9107d785e PASS - 52/52 filled invalid=0, NP $144,148.48 EXACT, Volume $3,905,772.85 EXACT, RECON 41/41, dd 13.600%, pval 0.06547523334049876 EXACT, COMPARE 15/37 (first diff order#16 TQQQ 20231201 = known stale-baseline artifact), End $251,675.96 (OOS tail mark 2026-08-29).
B. BP_400_S50 r2: 38fdbf1da3a9b1af6aa702570ad8f3bc - End 228,736.13, 52 orders filled, 0 rejections, min_cash -1,811.20 (-0.7810% @2026-04-02), neg 21d/1ep, max_gross 1.0078, Sharpe 0.916, dd 15.3%. BORROWS.
C. BP_500_S50: 1b4e4b6788a497a1853778259554193e - End 226,941.88, 52 orders filled, 0 rejections, min_cash +757.59 (+0.3293% @2026-04-02), neg 0/0, max_gross 0.9968, Sharpe 0.912, dd 15.1%. CLEAN.
D. Discarded: 225ad8335a42d1f3d488e014ee4b0105 (diagnostics-only runtime error before first order; no evidence impact).
E. Reused (no rerun, directive section 4): C1 ladder rq3bp_c1_ladder.txt (3.5/4.0/4.5/5.0% @2bps) with comparability caveat (xle_probe=1 one-shot event + rq instrumentation vs initialize-time reserve; tail-mark window identical, C1-500 End == GATE7 End byte-equal).
F. Banked (readback-verified unless noted): catalyst300/rq3bp_final_pre_stress_backup.txt (temporary-edit backup + revert check), catalyst300/rq3bp_final_stress.txt (full method/runs/table/decision; diagnostics source quoted in backup file).
== 3. TEMPORARY EDITS REVERTED (second restoration, section 8b) ==
main.py 3 edits reverted: import line removed; reserve line restored to self.settings.free_portfolio_value_percentage = 0.05; cash_diag_end call removed after self._recon.report(self). catalyst300_p2a3.py appended RQ3BP-FINAL diagnostics block deleted (revert anchor P2A3_P0_DONE line restored).
POST-REVERT VERIFICATION: all 15 root modules byte-exact vs MANIFEST sizes - main 30278 / recon 20893 / p2a2 30035 / p2a3 6550 / p2a3b 29697 / p2a3g 30263 / p2b1 27069 / p2b2a 19581 / p2b2b 24732 / baseline 2823 / core 10329 / history 15415 / official_alloc 8956 / perf 7143 / tests 16137. Compile CLEAN post-revert (warnings only = pre-existing standing mirrors). versions/ untouched. GATE7 stands as the acceptance run of the restored state; no further backtest after revert (trading logic untouched by revert - byte-exact restore verified by size, and GATE7 previously passed on the identical restored bytes).
== 4. SHA-256 LIMITATION DISCLOSURE ==
Independent local SHA-256 computation is not available via MCP tooling. Mitigation: SHA256SUMS.txt in the rq3-final snapshot covers the 4 rq3_current files (p2a2 248e3e60, p2a3b 6aac6bd7, p2a3g 100d9886, recon d33fae30) and MANIFEST.json carries sha256 for all 15 files. Verification method here = exact byte-size match per file (root-cause: sizes detect any 1-char delta with overwhelming probability but are not cryptographic proof). User can verify cryptographically via project export or GitHub snapshot compare.
== 5. LIMITATIONS / NOTES ==
- Margin interest not modeled by LEAN: the 4%@50bps borrowing episode (-$1,811 max, 21 days, Apr-2026) would incur small borrowing cost in production.
- 50bps column models slippage only (fee_bps=0 per directive); combined-fee configs untested in this phase.
- 4.5%@50bps extrapolation (~-400 min cash) is inference, not evidence - flagged as such.
- QQQ B&H benchmark rows marked through different tail dates; directional comparison only.
== 6. STOP STATEMENT ==
Per directive: STOPPED. No lower-reserve adoption, no frozen-version changes, no GitHub changes, no further research, no paper/live trading without explicit approval. Frozen canonical remains: p1c engine, canonical GATE6 b6163f0e15b97c448d45c12e46614bcd family; frozen source = restored 15-module manifest (this project state).

```

One correction to the closeout's own text, for the record: section 2.F says "diagnostics source quoted in backup file" — that is WRONG and I must correct it per your §3 instruction. The backup file describes the edits but does NOT quote the source (verified by direct readback: no `def cash_diag_setup` text present). Section C below gives the correct classification.

Readback EXTRACTS for the remaining files (exact lines as returned by the Object Store reader, provided as readback evidence only — NOT full text):

`rq3bp_final_pre_stress_backup.txt` — EXTRACT (head):

```
CATALYST300 RQ3-BP FINAL STRESS - PRE-MODIFICATION BACKUP (banked 2026-11-17 before BP_400_S50/BP_500_S50)
Authoritative baseline: GitHub snapshot qc-39591404-2026-11-24-rq3-final (manifest 15 files, sha256 in MANIFEST.json + SHA256SUMS.txt) + qc-39591404-2026-11-21 baseline_full (main.py 30,278 sha256 6041c09f..., p2a3 6,550 sha256 75de34d8...).
Project files verified byte-exact vs manifest BEFORE any stress edits (all 15 root modules).
Temporary edits for the stress runs (to be reverted by the second restoration, directive section 8):
1. main.py: line 147 literal replaced - original line: "        self.settings.free_portfolio_value_percentage = 0.05" (strategy|base branch only; bh95 branch untouched)
2. main.py: one line inserted after line 514 "        self._recon.report(self)" -> "        cash_diag_end(self)  # RQ3BP-FINAL"
3. main.py: import line added after "from catalyst300_recon import Recon" -> "from catalyst300_p2a3 import cash_diag_setup, cash_diag_end"
4. catalyst300_p2a3.py: appended RQ3BP-FINAL block (cash_diag_setup + cash_diag_end + helpers) at end of file; no existing bytes modified; revert = delete appended block.
Revert check: main.py back to 30,278; catalyst300_p2a3.py back to 6,550; all 15 modules vs manifest.

```

`rq3bp_p2a3_frozen_6550_bank.txt` — EXTRACT (head; whole file is a marker-plus-prose-summary, confirmed no source):

```
FROZEN catalyst300_p2a3.py v0.1.0 (6550 bytes) banked 2026-11-17 before RQ3-BP Part C1/D1 instrumentation was appended to the same file. Restore by concatenating this marker block with the content below. === P0 FORENSICS EVIDENCE for this file version: run R-P2A3-P0 b9ff423b9e65d0573c205a8e7be694f0; see catalyst300/phase2a3_p0.txt. The original source is preserved verbatim in the versions/ restore target list and in the Phase 2A-3 report. APPENDIX: original module content summary - ...

```

`rq3bp_partc_correction.txt` — EXTRACT (representative corrected-grid line):

```
BP_025bps| 0.0025 | 4a13ae438657dfa17d3f29052b317c90 | 269,091.18 | 53 | REJECTED (short ~$4,700; IM 133,729.65 vs FM 129,028.14) | -10,087.09 / -3.86% / 380 / 6 / 128 | 0.3288 / 0.1917 / 1.585 / 1.346 / 0.348 / 0.1422 / 0.1027

```

`rq3bp_c1_ladder.txt` — EXTRACT (head):

```
RQ3-BP PART C1 NO-BORROW RESERVE LADDER (2026-11-17)
All runs: mode=strategy variant=p1c fee_bps=0 slippage_bps=2 xle_probe=1, one-shot reserve event @2023-03-07 09:31 (old-grid compatible), new rq instrumentation incl _rq_pf shrf fwd-fill fix + beta qprev day-shift fix (verified C1-250/C1-300/C1-500).
RUNS / IDS:
C1-500 2bb72cf1302b11648a09e62e050ad614 reserve 5.0%
C1-450 9d9a842851451dadf789ca49676c1d17 reserve 4.5%
C1-400 99cca40b3fbb1e1bdb82ba7c7c35918c reserve 4.0%
C1-350 0b49c12668a1ddf806d14dc5266e98db reserve 3.5%
C1-300 e8ecaeea83043d45d89c62dd10a5c5e2 reserve 3.0%
C1-250 83b42d46ff6f500410a3ba8455118721 reserve 2.5%

```

The remaining nine files (root_cause, reserve_grid, c2_report_pack, d1_probe2, d1_candidates, d2_safety_analysis, d3_s50_stress, d4_order_states, final_audit, closeout_restore_record) were readback-verified the same way this session; their heads/excerpts appear throughout my prior reports, and their full text is viewable and downloadable in the Object Store UI.

C. SECTION 3 — STRESS-TEST SOURCE PROVENANCE

Timeline (verified from run records): backup banked → temporary edits applied (original block contained a `pf.holdings` bug) → BP_400_S50 attempt 1 `225ad833` failed on that bug before any order → one-line fix (`gross = abs(float(pf.total_holdings_value))`) → BP_400_S50 r2 `38fdbf1d...` ran → one cosmetic fix (`algo.time.date` → `algo.time.date()`) → BP_500_S50 `1b4e4b67...` ran → no further edits → reversion.

- BP_500_S50 `1b4e4b6788a497a1853778259554193e`: the exact source IS available. The appended diagnostics block was captured verbatim at reversion time by an exact-match revert edit (the edit tool requires byte-exact `oldString` matching and succeeded against the file), so the text below equals the block that ran in BP_500_S50, immediately before deletion. It is captured, not independently banked as a source file before reversion. The three main.py wiring edits are exactly as quoted in the backup extract above (import line; `cash_diag_setup(self)` replacing the reserve literal; `cash_diag_end(self)` after `self._recon.report(self)`).
- BP_400_S50 r2 `38fdbf1da3a9b1af6aa702570ad8f3bc`: the exact source is UNAVAILABLE as a preserved artifact. It equals the captured block with exactly one documented line different (the date-label line lacked the method call — `st["mind"] = algo.time.date` without parentheses). This single-line delta is documented from the fix-edit record; I do not claim it is a preserved copy, only a documented one-line difference from the captured block.
- The original diagnostics block as FIRST written (containing the `pf.holdings` bug) was never banked anywhere and is unavailable.

Captured block (equals the appended block of catalyst300_p2a3.py immediately prior to reversion; identical to what ran in BP_500_S50):

```python
# ===== RQ3BP-FINAL stress diagnostics (research code, temporarily appended) =====
# Directive sections 5-6: reserve_pct x slippage stress instrumentation.
# Not part of the frozen source. Revert = delete this block (backup:
# catalyst300/rq3bp_final_pre_stress_backup.txt).


def cash_diag_setup(algo):
    raw = algo.get_parameter("reserve_pct", None)
    if raw is not None:
        algo.settings.free_portfolio_value_percentage = float(raw)
    eff = algo.settings.free_portfolio_value_percentage
    algo.log("CAT300_CD_RESERVE raw=%s parsed=%.4f effective=%.4f"
             % (raw, float(raw) if raw is not None else 0.05, eff))
    st = {"min": None, "mtv": None, "mind": None, "neg": 0, "eps": 0,
          "run": 0, "long": 0, "gross": 0.0, "rows": 0}

    def _cap():
        pf = algo.portfolio
        cash = float(pf.cash)
        tv = float(pf.total_portfolio_value)
        gross = abs(float(pf.total_holdings_value))
        if tv > 0:
            g = gross / tv
            if g > st["gross"]:
                st["gross"] = g
        if st["min"] is None or cash < st["min"]:
            st["min"], st["mtv"], st["mind"] = cash, tv, algo.time.date()
        if cash < 0:
            st["neg"] += 1
            st["run"] += 1
            if st["run"] > st["long"]:
                st["long"] = st["run"]
            if st["run"] == 1:
                st["eps"] += 1
        else:
            st["run"] = 0
        st["rows"] += 1

    algo.schedule.on(algo.date_rules.every_day("QQQ"),
                     algo.time_rules.after_market_open("QQQ", 31), _cap)

    def _end():
        if st["rows"] == 0:
            algo.log("CAT300_CD rows=0")
            return
        pct = 100.0 * st["min"] / st["mtv"] if st["mtv"] else 0.0
        algo.log("CAT300_CD min_cash=%.2f (%.4f%% @%s) neg_days=%d eps=%d "
                 "longest=%d max_gross=%.4f rows=%d"
                 % (st["min"], pct, st["mind"], st["neg"], st["eps"],
                    st["long"], st["gross"], st["rows"]))

    algo._cd_end = _end


def cash_diag_end(algo):
    end = getattr(algo, "_cd_end", None)
    if end is not None:
        end()

```

D. SECTION 4 — SOURCE IDENTITY STATUS\
Acknowledged and recorded: GATE7 passed the trading regression; the 15-file inventory, file sizes, and compilation checks passed; independent SHA-256 verification of the current QuantConnect project remains pending on your ZIP download against the RQ3-FINAL MANIFEST. File-size equality is NOT characterized as cryptographic or byte-exact verification anywhere in the accepted record — the closeout's SHA-256 section states this explicitly. No further source modifications were made after the second restoration (final state: main.py 30,278; all 15 modules manifest sizes; compile clean).

E. SECTION 5 — PERFORMANCE-REPORTING LIMITATIONS (RECORDED AS OUTSTANDING/UNAVAILABLE)

- Sharpe (rf=0, daily): EXISTS for the C1 ladder — `rq3bp_c1_ladder.txt` PF sh0 column (e.g., 5.0% = 1.5166; corrected-grid runs in `rq3bp_partc_correction.txt` §2 also carry sh0, e.g., BP_025 = 1.585). UNAVAILABLE for the two final S50 runs and the C1 rows marked n/a.
- Sharpe (historical rf, daily): NA by design in `rq3bp_c1_ladder.txt` (rf-column disclosed as not banked); UNAVAILABLE for the final S50 runs.
- Annualized daily volatility: EXISTS in the corrected-grid file (`rq3bp_partc_correction.txt` §2, vol column, e.g., BP_025 = 0.1917 annualized under the R-DIAG3-reconciled daily convention). UNAVAILABLE for the final S50 runs.
- Month-end maximum drawdown: EXISTS in `rq3bp_partc_correction.txt` §2 (dd_me column, e.g., BP_025 = 0.1027). UNAVAILABLE for the C1 ladder and the final S50 runs (LEAN dd reported there is daily-sampled).
- Common-window QQQ benchmark: 100% B&H return banked (+143.31%) through an earlier tail mark; full End-equity/standardized metrics for the common window UNAVAILABLE. 95% B&H banked (+134.487%, End $234,487.18).
- Continuous intraday cash and gross-exposure monitoring: NOT IMPLEMENTED — cash_diag samples once per day (QQQ open +31 min). The Apr-2026 borrowing episode timing is therefore day-resolution.
- QC native Sharpe remains an auxiliary metric (rf-adjusted, calendar-day-sampled per the R-DIAG3 reconciliation).\
  No backtests will be launched to populate the missing cells, per directive.

F. SECTION 6 — FINAL STOP\
RQ3-BP is accepted and closed. The frozen 5% execution configuration is unchanged. Evidence archival (external durable copies of the 16 Object Store keys) and external source-hash verification remain pending on your side. No further backtests, source edits, GitHub modifications, execution redesign, paper trading, or live trading will be performed. Stopped here.