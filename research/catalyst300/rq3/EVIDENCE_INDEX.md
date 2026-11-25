# Catalyst 300 — RQ3 evidence index

**Source freeze:** `SOURCE_FROZEN`  
**Evidence archive:** `EVIDENCE_TEXT_ARCHIVED`  
**Independent Object Store byte verification:** `UNVERIFIED`  
**QuantConnect project:** `39591404`  
**Source-freeze commit:** `be5890ea0a91070f8a710291448f67a9feb8e6a5`  
**Acquisition date:** 2026-11-25

All three evidence report texts are now archived from the two user-uploaded Markdown documents. The fenced report bodies were extracted without editing, preserving their line breaks and final newline; Markdown fences and chat headings are not part of the archived reports. Hashes below identify these extracted bytes, not independently downloaded QuantConnect Object Store bytes. Mia described Part 2/3 as verbatim copies, and Part 1 as a reconstructed report following loss of the original. Do not label this archive `RQ3_EVIDENCE_COMPLETE` in the stricter original-byte sense.

## Archived files

| Stage | Report / original Object Store key | Bytes | SHA-256 | Provenance |
|---|---|---:|---|---|
| Part 1 | [phase3pit_results.txt](evidence/phase3pit_results.txt) — `catalyst300/phase3pit_results.txt` | 15044 | `2b1cda6a5d1627694b1bb05e46a228750e6455aa63778eb97bee2e175667b1b9` | Rebuilt report, user upload `Pasted markdown (2)(1).md` |
| Part 2 | [phase3p2_results.txt](evidence/phase3p2_results.txt) — `catalyst300/phase3p2_results.txt` | 8317 | `4e7f18b4523c7afe7de468dfd9266ed2cd53a91c3570f783136aa9e9219e9584` | Reported verbatim recovered text, user upload `Pasted markdown(5).md`, second fenced block |
| Part 3 | [phase3p3_results.txt](evidence/phase3p3_results.txt) — `catalyst300/phase3p3_results.txt` | 13886 | `e0cff03ddb9095e0cd37a7f9dfb41268bd09d1784fd80cfb478ae7abef1c949f` | Reported verbatim text, user upload `Pasted markdown(5).md`, first fenced block |

Run `sha256sum -c SHA256SUMS.txt` within [evidence/](evidence/) to verify the three reports against [SHA256SUMS.txt](evidence/SHA256SUMS.txt).

## Run provenance

- Part 1: original cap-cut PIT-2 `59cfaed4eef7d8400dde22b3d86071ed`; exact rerun PIT-3 `3371f49de81fc5c9082e0bcb1fab703e`; recovery PIT-4A `172a464e142b46ee29e141549549e536`, PIT-4B `c6dd9d0ceccad468aa7d53c1e0a16627`. Original discarded PIT-1 `842f8721f9cda91fd06bca31455cbdc7` is preserved in prior research history. Extracted report contains 10 LAG1, 14 LAG2 and 67 LAG1M difference rows.
- Part 2: GATE1 `89748dbea74b79b75e6833692b9e165d`; canonical EXEC5 `a24b03f202711ff7f44c0f92f2e43d4b`. EXEC1/2/3/4 failure or partial-validity disclosures remain in the report.
- Part 3: DDT `2c5f1fab96b090c53cce891bc9291df9`, T1 `397e6dbf7d9a873c4113a54edfb612b1`, S0 `f9bd809258d45d7909117f2e3b304b21`, S2 `af1dd6a982ccce2bd078858462b749f2`, S3 `8c28517529950a4c2cddbf466b832deb`, OPEN `934703e45ca6b0f3c7fb434a9a98d723`, QQQBH `2acbbf94e7bf0bd43e463ffa3bfe8ad2`, R0 `2cc4d8af41aafb43572d47f67f72a6de`, RESTORE `3d6c5fb7e6fe2bcce9d29e7ce43f41f1`. Full configuration and limitations remain in the archived text.

## Review notes — preserved limitations, not alterations to evidence

1. **Reconstruction and source-version gap.** The original PIT Object Store report was lost. PIT-3/4A/4B recovered the missing rows, with a reporting-only `pit_dv_from` / `pit_dv_to` gate in `catalyst300_p2a3g.py` (30,263 to 30,305 bytes, as reported by Mia). The frozen snapshot contains the 30,263-byte file; the 30,305-byte recovery variant was not provided and is not archived or independently hash-verified. No source file is changed by this evidence commit. The temporary R0 main.py edit and intermediate run-specific source versions are not independently frozen by the final snapshot.
2. **PIT remains conditional.** Part 1's "No look-ahead: CONFIRMED" and "Mode B uses no unavailable information" statements are conditional on the assumed release rule. Historical T5YIE publication/vintage timing is not independently established; the formal verdict remains `PIT_CONDITIONAL`. LAG1/2 are limited to pre-2023 lookup dates, and LAG1M skips four early months.
3. **Sharpe reporting.** Part 3 full daily window (2023-03-06 through 2026-08-25): Catalyst rf=0 daily Sharpe 1.507 and DGS3MO historical-rf daily Sharpe 1.262; QQQ rf=0 daily Sharpe 1.373, historical-rf daily Sharpe `nan` (risk-free series not populated). The report's approximate QQQ historical-rf range is not a verified metric. No replacement is invented. LEAN built-in Sharpe is separate.
4. **Window and benchmark inconsistencies.** Part 3 P1 uses 2023-03-31 through 2026-07-31 for the normalized execution attribution, whereas P4's 872-row benchmark comparison (30.093% / 28.875% CAGR) is 2023-03-06 through 2026-08-25. Do not conflate the windows. P1's QQQ "month-end = 1.1842 (25.69%)" and "QQQ B&H engine (Aug-25 tail) 1.4149" are not reconciled with the labeled multiples/CAGRs and P4 terminal NAV; retain as reported, pending clarification of return-versus-multiple notation and dates.
5. **Order-type discrepancy.** Part 2 reports the initial XLE order as MOO and orders 2–52 as MOC. Part 3 says all 52 are MOC. The evidence is preserved without correction; the precise order ledger must resolve this.
6. **Execution attribution.** The L2 2.6907 to L3 2.4931 terminal-wealth decline is about 7.34% relative to L2 (7.93% uplift required relative to L3); the report's -7.93% label mixes denominators. The waterfall has a residual and is an order-dependent approximation, not an exact causal decomposition. The 0% reserve scenario includes a rejected order. No next-session delay experiment is supported by the frozen code.
7. **Investment limitations.** The observed return edge is statistically unproven; the daily test is optimistic and monthly significance is approximate. No risk-matched QQQ+BIL comparison has been completed. Period-B AVOLX remains partially independently verified, pre-2013 IEF is a proxy, actual CAOS crisis behavior is unverified. Preserve `FRAGILE`, `PIT_CONDITIONAL`, `EXECUTION_CONDITIONAL`, and `CONDITIONAL_PAPER_CANDIDATE`. No paper/live deployment or new strategy release is authorized.

## Remaining verification

For strict original-byte completeness, obtain independent Object Store exports and compare hashes where available; original pre-loss PIT bytes may be unrecoverable. Archive the exact 30,305-byte reporting-gated recovery source separately if supplied and approved. The current evidence is complete as three supplied report texts, not a complete raw daily-equity/order-log archive. The prior [RQ3_CLOSEOUT.md](RQ3_CLOSEOUT.md) and all source snapshots remain unchanged.

Related source snapshots: full `fa6fde90235c57def4e08072ee43467fe5f57f8a`; RQ2B `228f098fa4a22a569030a7801d01a68fd3f4d8fe`; RQ3 `be5890ea0a91070f8a710291448f67a9feb8e6a5`.
