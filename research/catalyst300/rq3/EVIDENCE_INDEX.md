# Catalyst 300 — RQ3 raw evidence index

**Archive status:** `RAW_EVIDENCE_PENDING`  
**Source freeze:** `SOURCE_FROZEN`  
**QuantConnect project:** `39591404`

The entries below are **reported QuantConnect Object Store keys**, not GitHub-hosted evidence files. Mia stated that the logs had been banked and head/tail readback verified; ChatGPT has not retrieved their full bytes, independently verified content, or calculated their SHA-256. `project(3).zip` contains Python project files only, **not** these logs. No placeholder log or fabricated digest is committed.

| Stage | Object Store key | Run(s) described | GitHub raw-file status |
|---|---|---|---|
| RQ3 Part 1 | `catalyst300/phase3pit_results.txt` | `R-P3-PIT-2` `59cfaed4eef7d8400dde22b3d86071ed`; prior discarded run `842f8721f9cda91fd06bca31455cbdc7` | `PENDING` |
| RQ3 Part 2 | `catalyst300/phase3p2_results.txt` | RQ3 Part 2 attribution ladder; raw run IDs should be extracted from the log | `PENDING` |
| RQ3 Part 3 | `catalyst300/phase3p3_results.txt` | Nine runs labeled `R-P3P3-DDT/T1/S0/S2/S3/OPEN/QQQBH/R0/RESTORE`; full IDs should be extracted from log | `PENDING` |

## Evidence completion procedure

1. Export the three original text files directly from QC Object Store, preserving exact bytes. Do not reconstruct raw logs from a conversational report or generate synthetic replacement data.
2. Verify that each export contains the corresponding run IDs, expected report section headings, full metric tables, configuration declarations, and any truncation notices.
3. Compute SHA-256 and byte size locally; preserve an acquisition manifest with timestamp, Object Store key, source environment, and checksum.
4. Add exact files under `research/catalyst300/rq3/evidence/` in a **separately approved commit**, and update this index with verified byte counts, SHA-256 and links.
5. Reconcile quoted metrics, including both project-standard daily Sharpe definitions (rf=0 daily and DGS3MO historical rf daily), precise NAV dates, and report limitations against the newly archived raw logs. Update the `RQ3_CLOSEOUT.md` only when evidence warrants it, retaining an audit trail of any corrections.
6. Only after all three files and provenance are verified may the evidence status be changed to `RQ3_EVIDENCE_COMPLETE`.

## Related source records

- Earlier full source snapshot commit: `fa6fde90235c57def4e08072ee43467fe5f57f8a`.
- Earlier RQ2B final increment commit: `228f098fa4a22a569030a7801d01a68fd3f4d8fe`.
- RQ3 changed-source snapshot: `strategies/catalyst300/snapshots/qc-39591404-2026-11-24-rq3-final/` (commit to be located in Git history after submission).
- Original Phase 1 canonical backtest: `b6163f0e15b97c448d45c12e46614bcd`.
- Historical Mode B reference: 279 monthly decisions; a separate reference, not executable ETF performance.

No Alpaca paper or live trading is authorized by archival of this index.
