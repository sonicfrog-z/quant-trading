# Catalyst 300 — RQ2B-FINAL incremental research snapshot

- Snapshot label: `qc-39591404-2026-11-22-rq2b-final`
- QuantConnect project: `39591404`
- Archive supplied by user: `project(2).zip`
- Archive SHA-256: `e6549c0ffbbd2d32aa41062b7138cb173d0093c5a3fea584be524f231e79cbad`
- Base **full** working-source snapshot: [qc-39591404-2026-11-21](../qc-39591404-2026-11-21/)
- Base snapshot Git commit: `fa6fde90235c57def4e08072ee43467fe5f57f8a`
- Snapshot scope: ONLY the changed working-source file `catalyst300_p2b2b.py` (24,732 bytes). The other 14 working Python files match the base snapshot byte-for-byte.
- Current code state: RQ2B-FINAL Parts 2 and 3 completed; Part 1 AVOLX diagnostic code exists in the base full snapshot. RQ3 not started.
- Research conclusion (not a new accepted strategy release): original preregistered RQ2B verdict `FRAGILE`; operational status `CONDITIONAL_READY_FOR_RQ3`.
- `versions/` is excluded and remains unchanged.

## Restoring the working project

1. Restore the 15 Python files from `snapshots/qc-39591404-2026-11-21/` to a fresh QuantConnect project root.
2. Replace ONLY `catalyst300_p2b2b.py` with the version from this incremental snapshot.
3. Validate the restored bytes against both snapshots' `SHA256SUMS.txt` manifests.
4. Restore required external market data / QuantConnect Object Store research evidence separately. Those assets are not included here.

This is a source-only incremental backup, not an execution authorization. No change was made to frozen strategy archives or QuantConnect cloud files.
