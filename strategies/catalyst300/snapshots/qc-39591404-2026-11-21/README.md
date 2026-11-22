# Catalyst 300 — QuantConnect working-source snapshot

- Snapshot label: `qc-39591404-2026-11-21`
- Project: QuantConnect 39591404
- Source: user-uploaded `project(1).zip`
- Original ZIP SHA-256: `bb40ba3888f2aa161e7ccbff44483473e538ad42bdb79bfa3b180db42a99fedf`
- Scope: 15 root-level Python working files. `project/versions/` is intentionally excluded because frozen releases already exist at `strategies/catalyst300/versions/`.
- Context: Phase 2B RQ2B-FINAL Part 1 complete; Part 2 not executed as of this source archive.
- Status: research backup only, NOT a new accepted strategy version.
- Restore: copy these 15 Python files to the root of a new QuantConnect project, then separately restore required market data and Object Store assets.

This snapshot preserves source files exactly; it does **not** contain QC Object Store data, DMS input CSVs, or backtest logs. The `SHA256SUMS.txt` file lists SHA-256 hashes calculated from the ZIP's exact source bytes.
