# Catalyst 300 — RQ3 final research source snapshot

**Status:** `SOURCE_FROZEN / RAW_EVIDENCE_PENDING`  
**Project:** QuantConnect `39591404`  
**Snapshot label:** `qc-39591404-2026-11-24-rq3-final`  
**Input archive:** `project(3).zip`  
**Archive SHA-256:** `a6b7fb8c02a9054781591c09dde5e4056468313110fd9e1c58eb5a4399beb2d4`

This is an **incremental, byte-exact research source archive**, not a new accepted strategy release and not authorization for live or paper trading. It preserves four files changed since the prior snapshots:

- `catalyst300_p2a2.py` — RQ3 execution-study diagnostics integration.
- `catalyst300_p2a3b.py` — RQ3 Part 2 real-ETF comparison and Part 3 attribution diagnostics.
- `catalyst300_p2a3g.py` — RQ3 Part 1 PIT/lag-probe logic.
- `catalyst300_recon.py` — RQ3 Part 3 daily-risk diagnostics.

The remaining **11 current working Python files are intentionally not duplicated**. Their exact restore paths, SHA-256 digests, byte counts, and Git Blob SHA-1 IDs are recorded in [`MANIFEST.json`](MANIFEST.json). `SHA256SUMS.txt` validates the four Python files in this directory with `sha256sum -c SHA256SUMS.txt`.

## Complete 15-file recovery

From a checkout containing this commit and the two older snapshots:

1. Recover the baseline full snapshot at `strategies/catalyst300/snapshots/qc-39591404-2026-11-21/` (Commit `fa6fde90235c57def4e08072ee43467fe5f57f8a`).
2. Overlay `catalyst300_p2b2b.py` from `strategies/catalyst300/snapshots/qc-39591404-2026-11-22-rq2b-final/` (Commit `228f098fa4a22a569030a7801d01a68fd3f4d8fe`).
3. Overlay all four Python modules in this directory.
4. Verify all 15 recovered source files against `MANIFEST.json` (SHA-256 and size). The restore paths are authoritative if any path differs from this abbreviated procedure.

Preserve existing `strategies/catalyst300/versions/` files; do not replace the more recent GitHub `versions/CATALOG.py` with the older copy inside the QC export.

## Evidence and limitations

The three RQ3 research evidence logs were reportedly banked and readback-verified by Mia in QuantConnect Object Store, but **none is present in the uploaded ZIP**. This commit does **not** contain those raw logs or prove their complete-byte integrity. See [`research/catalyst300/rq3/EVIDENCE_INDEX.md`](../../../../research/catalyst300/rq3/EVIDENCE_INDEX.md) and [`RQ3_CLOSEOUT.md`](../../../../research/catalyst300/rq3/RQ3_CLOSEOUT.md) at repository root for reported findings and evidence retrieval requirements.

The source snapshot also excludes historical input data, QC Object Store, order/fill logs, trading infrastructure and backtest runtime. Frozen v1.0.0/v1.1.0 strategy versions are unchanged.
