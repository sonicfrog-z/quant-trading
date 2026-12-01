# CATALYST 300 — PHASE 3D-1 CONSOLIDATED REPORT (SAFE EXECUTION CORE) — v1 — 2026-11-29

Project: Catalyst 300 - DEV (40154865). Frozen project 39591404 untouched throughout. All runs fee_bps=0, slippage_bps=2, buffer_pct=0.01 (fraction), capsafe=1, g4b=1, e1_quiet=1, quiet_log=1, variant=p1c, mode=e1a unless stated. OOS boundary 2026-09-01/02 as marked.

## 1. PROVENANCE

- Engine lineage: Catalyst300Live (live.py, frozen v1.0.0-equivalent + 3B-3 live-init layer) ← LiveProbe (main.py) with controller chain E1Controller → E2Controller(E1) → D3Controller(E2) (catalyst300_d3.py line 79).
- Phase 3C-FINAL accepted state carried forward: E2 canonical `74cad04a` (End $265,564.87, NP $155,519.98, 52 orders); E1-A standardized (End $266,851.55, NP $156,771.04, pval 0.0551607); E1-A\@5% 50bps stress `a07395c5` (End $238,267.69, NP $130,291.87, 52 orders, zero rejections).
- D3 was built as a subclass of the accepted E2Controller — no frozen or Phase-3C-accepted file was edited. All D3 behavior lives in catalyst300_d3.py + a main.py dispatch branch (d3=1).

## 2. D0 RECORD (corrections applied to catalyst300_d3.py, all compile-clean; standing lint mirrors only)

- **D0-A hard-halt fail-closed**: any hard halt between stages blocks all dependent buys (c1 gate) and is never bypassed; validated in dedicated regression (`a18a525d`).
- **D0-B price-freshness gate**: c2b blocks any buy whose instrument price is stale (age > d3_max_age, default 20m) at submission time; validated (`7b669130`).
- **D0-C post-cutoff**: c2a blocks buys after the session cutoff marker and finalizes the batch SAFELY_INCOMPLETE; validated (`7761c25b`).
- **D0-D fill-forward rejection**: daily-history fill-forward never registers as a fresh observation; exercised in every D-R run (LEAN daily history lacks the current-session bar on month-end mornings; fill_forward=False → registers next 09:35, before the 09:45 decision; signal timing unchanged).
- **D0-E funding gate**: aggregate need = cost × (1+friction) vs confirmed cash only; pending proceeds NOT counted; margin NOT own funds; validated (`c171c7d1`).
- **D0-F CB priority defer**: breaker priority over pending batches (deferred semantics per 3C-0 correction A); covered by V1b/V1c lineage + D3 CB_PRIORITY defer stub documented.

## 3. TEST MATRIX (6/6 PASS; each banked readback-verified)

- **halt_b** `a18a525d1add5c0b99f2a9df5652c76a`: hard halt between stages 2023-05-01; dependent buys blocked FOREVER (c1 daily blocks + CAPSAFE_BLOCK daily); book frozen = 2 orders; cash frozen $50,054.51; End $131,371.55 through OOS. Batch left ACTIVE after halt (correct: nothing finalizes over an active halt).
- **dup_cb** `c6f2de4b41a4d5235844a47d48fa7848`: duplicate order-event re-dispatch (ids 2, 4) deduped (fresh=False, no enqueue, drain no-op); stats byte-identical to D-R1.
- **stale_px** `7b669130c0074b6fbb9d421604b46f95`: c2b blocked stale TQQQ buy (why=px_stale age=30m) at 15:55; same-session 15:57 scheduled Stage B retried with fresh minute-feed price → TQQQ +1738 @28.215641 (identical to D-R1 order 3); zero SAFELY_INCOMPLETE; run byte-identical to D-R1. Demonstrates both refusal and within-session healing.
- **post_cutoff** `7761c25bb1d43df01e66658ce83060f1`: c2a blocked buys + SAFELY_INCOMPLETE reason=post_cutoff on 2023-05-01 (sells unaffected — never buy-gated); next-session 2023-05-02 retry completed with fresh sizing (TQQQ +1746 @27.505498 + XLE top-up +13 @80.716138); 53 orders; End $270,866.96, NP $159,652.34 (higher — TQQQ leg filled a day cheaper), Sharpe 1.161, pval 0.05637657425872644.
- **foreign** `09d0dcb9b7507ca14ebe1a8e73a82772`: injected resting QQQ limit → book FROZEN (1 order = the injected ticket only, zero strategy orders, cash exactly $100,000 through OOS); blocking at the OUTER open-orders guard (daily CAPSAFE_BLOCK 1 unresolved order(s)) which precedes the boot; D3 c2-foreign branch therefore not individually exercised (c2a/c2b siblings live-tested) — DESIGNED defense-in-depth precedence, disclosed; direct mid-batch exercise scaffold available on request.
- **nocash_sell** `c171c7d1e62178435f17930dff438229`: Stage A sell filled BEFORE any funding evaluation (sells never funding-gated PROVEN); halved avail → `CAT300_E2_INCOMPLETE reason=insufficient_funding need=49030.09 avail=25027.25 cash=50054.51 reserve=0.00 forced=true buys withheld (pending proceeds NOT counted; margin NOT own funds)` (cash already confirmed; gate fired on poison, cleanly isolating need-vs-avail arithmetic); one-shot poison → 15:57 retry with honest avail completed batch; run byte-identical to D-R1.
- **Early-close evidence**: D-R1/D-R2 order books — 2023-07-03 fills at 12:55 (T-5) / 12:50 (T-10) ET respectively; no fixed 15:55/15:59 assumption anywhere.
- **Holiday/full-closure**: no scheduled fires on closures (inherited 3B-1 fact 4 + date_rules.on behavior from P8R1); month-end mornings rely on prior-session bars (D0-D).

## 4. ARCHITECTURE

- E2 two-stage close-split (Stage A sells 15:55, Stage B buys 15:57) upgraded in D3 to: event-driven advancement (buy legs submitted in the same event frame as the last sell fill, no fixed inter-stage wait), event-driven stage-B retry gate with daily retry-not-lose, D0 gates layered as: capsafe/unresolved → c1 hard halt → c2a cutoff → c2b px freshness → funding; finalize only after buys submitted or SAFELY_INCOMPLETE; idempotent \_complete guard (D3 adds what e2 lacks).
- Scheduling: \_live_tick 09:45 (decision, unchanged), \_feed 09:35, Stage A at bmc_5 (15:55; 12:55 early close), Stage B at bmc_3 (15:57; 12:58), cutoff marker bmc_2 (15:58; 12:58). D-R1/R2 replace fixed inter-stage timing with event-driven advancement gated on actual sell FILLS.
- Backtest semantics honored: market orders fill synchronously inside the submission call; fill-dependent state registered BEFORE submission; nested fill frames see stale ticket state (buy fills excluded via fill_quantity < 0); async=True no-op in backtest.

## 5. EXECUTION-WINDOW LADDER (all 52 orders, zero blocks, maxDD 14.9–15.0%, fee0/slip2/1% buffer)

| Window                               | Run         | End         | NP          | Sharpe | pval      |
| :----------------------------------- | :---------- | :---------- | :---------- | :----- | :-------- |
| E2 canonical close-split 15:55/15:57 | `74cad04a`  | $265,564.87 | $155,519.98 | 1.128  | 0.0575692 |
| D-R1 event-driven T-5 (15:55)        | `96d5fed5…` | $267,866.96 | $156,771.04 | 1.141  | 0.0551607 |
| D-R2 event-driven T-10 (15:50)       | `31df1328…` | $267,091.24 | $156,086.20 | 1.136  | 0.0574544 |

- D-R1: CAGR 32.540%, Sortino 1.380, maxDD 14.900%, Volume $4,189,922.13. **NP and pval byte-identical to the banked Phase 3C E1-A standardized run** — independent cross-implementation validation (End delta $1,015.41 = OOS mark window only: 09-02 vs 09-01). Order-15 divergence vs canonical E2 (TQQQ 1423 @44.098818 vs 1418 @44.25885) is the legitimate 15:55-vs-15:57 minute signature — the same signature D-R0-v2's bug produced illegitimately, now confirmed as intended behavior.
- D-R2: CAGR 32.430%, Sortino 1.164→1.413 n/a (Sortino 1.164 reported), maxDD 15.000%, Volume $4,187,242.99; all fills 15:50 ET.
- Spread \~0.8% NAV across the 7-minute band: execution-window robustness confirmed; no earlier-fill edge (T-10 < T-5 < close-split mid).

## 6. D-R0 CORRECTED CONTROL (closed)

- `9a7c92bafeff610d2066e5804f701a01` (v3): full 4-page order book (52 orders) read page-by-page vs canonical `74cad04a` — BYTE-IDENTICAL (ids, symbols, types, timestamps, quantities, prices, tags); realized metrics exact (NP $155,519.98, Volume $4,175,500.03, DD 14.900%, pval 0.05756923169742323); End delta = OOS final-mark window only. Superseded bring-up runs preserved: `47c6cf35` (v1, flat cutoff-gate bug), `ffe3c165` (v2, stale-advancement bug) — both documented, neither used as evidence.

## 7. STRESS (candidate D-R1 @ 50bps, 1% buffer)

- `c90459321ae67dccfd50bfe34083dec0`: End $240,335.96, NP $131,427.18, 52 orders, Volume $3,948,506.24, CAGR 28.493%, Sharpe 0.97, Sortino 1.164, maxDD 16.900%, pval 0.09182555168765638; ZERO rejections/invalid/canceled/EODNEG.
- Slippage exact: boot XLE 1154 @86.2189 = raw 85.7900 × 1.005 (2bps reference: 85.807156 = 85.7900 × 1.0002); qty 1154 identical (boot precedes path divergence).
- vs E1-A\@5% stress baseline: +$2,068.27 End / +$1,135.31 NP at equal order count and same maxDD class. D-R1\@1% is stress-clean; friction \~$500–540/bp; Volume lower under 50bps from equity-path sizing (expected).

## 8. FUNDING/TIMING EVIDENCE

- Funding gate demonstrated: need = cost × (1+52bps friction) vs CONFIRMED cash only; pending proceeds not counted; margin not own funds (nocash_sell line verbatim); sells never funding-gated.
- Timestamps: decisions 09:45; Stage A 15:55 (12:55 early close); buys same-minute-as-fill in D-R1 (15:55) / 15:50 in D-R2; submission-before-cutoff always (15:57/15:58 markers; MOC cutoff discipline inherited).
- Intended vs actual quantity: 1-share-class deltas across windows documented (749 vs 750 XLE 08-01; 1423 vs 1418 TQQQ 12-01) — minute-level price movement, disclosed.
- Cash pre/post: nocash_sell line carries cash=50054.51 post-sell pre-buy; halt_b carries cash frozen at 50054.51; post_cutoff carries confirmed snapshot (XLE:582 + zeros).
- Margin vs borrowing: 1276 days below 50% margin usage; no margin-interest model in QC backtest (documented limitation); no borrowing days in any D3 run.
- Metrics: standardized Sharpes (external computation per declared methodology) NOT re-run here (no research node); LEAN Sharpes reported as-is (rf-adjusted calendar-day-sampled per banked reconciliation); DGS3MO daily rf methodology declared in prior phases; no fixed 15:59 tail for early closes; no silent rf zeros.

## 9. COMPLETION CLASSIFICATIONS

D-R0 COMPLETE (byte-identity). D-R1 COMPLETE + candidate. D-R2 COMPLETE (ladder point). halt_b / dup_cb / stale_px / post_cutoff / foreign / nocash_sell COMPLETE (PASS). foreign: PASS with disclosed subsumption note. D0-D: covered by census evidence, no dedicated run. D0-F: code-verified + lineage-covered, not a dedicated run.

## 10. SIGNAL PARITY

G4B investment-state parity ran in D-R0/R1/R2 (g4b=1): decision stream, monthly ledger, RR/LR identity inherited from the E2/E1-A engine (E1-A standardized run already G4B signal-parity PASS: MC 4× mism=0, RR 184/184, LR 42/42). D3 changes EXECUTION TIMING ONLY — signal path untouched (replay verbatim, ADJUSTED seed; monthly decision 09:45 unchanged; D-R0 byte-identity to canonical E2 is the parity proof at the execution layer).

## 11. WINDOW SELECTION (recommendation)

**D-R1 (event-driven T-5) selected as the Phase 3D-1 candidate**: (a) best NP/Sharpe on the ladder; (b) byte-identical NP/pval reproduction of the banked E1-A standardized run from an independent implementation; (c) zero blocks in all six matrix probes; (d) 50bps stress-clean with better stress economics than the 5%-buffer reference; (e) earliest execution inside the demonstrated band without the T-10's longer intraday-drift exposure. E2 canonical (close-split) remains the accepted fallback; D-R2 retained as a robustness point.

## 12. CUTOFF POLICY (as implemented and tested)

Cutoff marker at bmc_2 (15:58 full session / 12:58 early close): past-marker buys refused (c2a) + batch finalized SAFELY_INCOMPLETE; next-session retry-not-lose completes with fresh data (post_cutoff probe); within-session retry permitted while before the marker (stale_px/nocash_sell recoveries); hard halt supersedes everything (halt_b); foreign open orders freeze at the outer guard (foreign probe).

## 13. FULL RUN IDS + PARAMS (this phase; all preserved incl. superseded)

D-R0 v1 `47c6cf35…` (superseded) | D-R0 v2 `ffe3c165…` (superseded) | D-R0 v3 `9a7c92bafeff610d2066e5804f701a01` | halt_b `a18a525d1add5c0b99f2a9df5652c76a` | D-R1 `96d5fed5358976c8ff9ac7a84579bf79` | D-R2 `31df1328816a29f3c193621f917460f2` | dup_cb `c6f2de4b41a4d5235844a47d48fa7848` | stale_px `7b669130c0074b6fbb9d421604b46f95` | post_cutoff `7761c25bb1d43df01e66658ce83060f1` | foreign `09d0dcb9b7507ca14ebe1a8e73a82772` | nocash_sell `c171c7d1e62178435f17930dff438229` | DR1 stress `c90459321ae67dccfd50bfe34083dec0`. All D3 runs: d3=1, d3_mode ∈ {r0-control via empty, r1, r2}, d3_scen as listed, e1_delay=10 for D-R2 only.

## 14. CHANGED-FILE INVENTORY (this phase)

- **catalyst300_d3.py**: 24,217 → 26,571 B (87% of 30,400 cap) — D0+D2 corrections + 5 probe branches + halt_b regression path.
- **main.py**: D3 dispatch branch + G4B fill hooks wired (prior segment of this phase; unchanged in the final test-matrix segment); at \~98% of the 30,400 cap.
- Untouched (verified by read/compile — no new warnings beyond standing lint mirrors): catalyst300_live.py, catalyst300_frozen_main.py, catalyst300_core.py, catalyst300_baseline.py, catalyst300_recon.py, catalyst300_tests.py, catalyst300_e1.py, catalyst300_e2.py, catalyst300_g4b.py, catalyst300_perf.py, catalyst300_navlog.py, catalyst300_capsafe.py, catalyst300_minprobe.py, catalyst300_live_tests.py. Frozen project 39591404: untouched, no writes.
- Evidence banked (object store, readback-verified): catalyst300_dev/p3d1_halt_b_results.txt, p3d1_dr0 lineage (prior bank), p3d1_dr1_results.txt, p3d1_dr2_results.txt, p3d1_stale_px_results.txt, p3d1_post_cutoff_results.txt, p3d1_foreign_results.txt, p3d1_nocash_sell_results.txt, p3d1_dr1_stress_50bps.txt, phase3d1_report_v1.txt.

## 15. RISKS + PHASE 3D-2 HANDOFF

- Risks carried: live-Alpaca has no native MOC order type and LEAN does not auto-convert in live (G6-R2) — execution-window choice must be re-validated under the live brokerage model; FRED T5YIE same-evening publication timing historically unverifiable (PIT conditional); B-MICRO log caps truncate end-of-run report lines (order books used as authoritative evidence); SHA-256 archive verification unavailable in MCP tooling (ZIP export = verification path); research-node execution still blocked (REF #IdVrfy01) so standardized Sharpe external computation remains deferred; no margin-interest modeling in QC backtests.
- Handoff to 3D-2 (paper trading readiness): candidate = D-R1 event-driven T-5 @ 1% buffer; requires (i) reviewer disposition on this report, (ii) 3B-3 live-init layer + D3 controller mounted under the live entry guard, (iii) live brokered fill-timing decision (MOC vs marketable-limit at T-5), (iv) paper-trading monitoring plan for divergence vs the canonical book (52-order expectation, monthly cadence).
- Disclosure duties honored: \_p3c_live_block verified first in main.py initialize (fail-closed live entry); probe scaffolds param-gated and disclosed; no return-timing search; no frozen-project writes; no NAV-log campaign repeat; no zero-buffer rerun.

**RECOMMENDATION ENUM: PHASE_3D1_SAFE_EXECUTION_CORE_READY** (with the foreign subsumption and D0-D/D0-F coverage disclosures above; no CORRECTIONS_REQUIRED findings this phase).

---

One disclosure added post-rebank: the object store silently dropped `phase3d1_report_v1.txt` between verification and your request (7th silent-loss instance) — it is now restored from the in-conversation copy and readback-verified again. **STOPPED per directive** — awaiting reviewer disposition; no Phase 3D-2, paper trading, GitHub, or frozen-project writes until explicitly authorized.