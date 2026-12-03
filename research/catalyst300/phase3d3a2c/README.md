# Phase 3D-3A-2C — accepted integration checkpoint

Status: `PHASE_3D3A2C_ACCEPTED_AND_CLOSED` (independent review). Phase 2D requires separate explicit authorization. No paper/live approval. Snapshot: `strategies/catalyst300/snapshots/qc-40154865-phase3d3a2c-final/`.

- `FINAL_CLOSURE_REPORT.md`: Mia's user-supplied final report, transcribed from the conversation with Markdown line-break normalization; not a direct Object Store export.
- `INDEPENDENT_REVIEW.md`: independent reviewer synthesis and scope limits.
- `SOURCE_VERIFICATION.txt`: exact local comparison evidence.
- `BACKTEST_LEDGER.csv`: known reported run IDs and outcomes, including superseded/failed runs; prefix/missing IDs are labeled, not reconstructed. No new QC API retrieval.
- `PHASE2D_HANDOFF.md`: execution contract and proposed next-phase gates, not permission to run them.
- `checks.py`, `checks.txt`, `focused_checks.py`, `focused_checks.txt`: unmodified independent mocked-LEAN evidence. To replay, create a scratch directory, copy the two Python review scripts into it, and copy all 14 QC snapshot files (not metadata) into its `project/` subdirectory. Run `python checks.py` and `python focused_checks.py` from that scratch directory; the latter imports and re-executes the former. These scripts are not native LEAN backtests, do not connect to a brokerage, and print assertion outcomes rather than guaranteeing a nonzero exit on a failed assertion. Inspect all counters and FAIL lines. No historical performance is independently established by these tests.

The final native short probe and QC test runs are reported by Mia. Raw full-window NAV, RF, QQQ, and order records are not present. Object Store loss was reported during the campaign; this Git archive preserves the available evidence without claiming recovery of missing raw records. Historical phase reports and older snapshots remain unchanged.
