# Catalyst300 Mode B — Mia as-run verification, 2026-11-20

**Evidence level:** User-supplied report from Mia, not independently retrieved from QuantConnect API or raw logs. Local source integrity was independently checked against user-supplied `project.zip` on the same date. Do not conflate these two verifications.

## Verified run identity

- Run label: `R-MODEB-VERIFY`
- Backtest ID: `c3f68c52d5087181323dce3a7fbcacbb`
- Reference: Phase 2A-FINAL `P3FRc` acceptance; reference run ID and raw evidence file are not included here.
- Mode: DMS monthly reference replay, **not** executable stock/ETF trading.
- Window: 2003-05 through 2026-07 (279 months).
- Completion: `P3H_DONE task=p3fr`; no runtime errors reported. A zero-order, flat-equity QC algorithm shell is expected for the historical replay.
- Original hash-probe backtest ID: `4e66808957db0af9809eda834b5ccf16` (`R-P2AF-HASH`). **This is a Backtest ID, not a SHA-256 value.**

## Mia-reported acceptance comparison

| Metric | R-MODEB-VERIFY | Mia-reported P3FRc reference | Match |
|---|---:|---:|---|
| Monthly difference census | 19 nonzero, 260 zero | Same | exact |
| 279-month MAE | 0.000079 | Same | exact |
| 279-month RMSE | 0.000502 | Same | exact |
| 279-month max absolute difference | 0.006448 | Same | exact |
| 279-month mean signed difference | +0.000019 | Same | exact |
| 279-month correlation | 1.0000 | Same | display-precision identical |
| 2023+ MAE / max abs | 0.000001 / 0.000023 | Same | exact |
| Terminal normalized NAV, Mode B | 2755.5022 | Same | exact |
| Terminal normalized NAV, OFFAL | 2741.0953 | Same | exact |
| Terminal ratio (B/OFFAL) | 1.0053 | Same | exact |
| CAGR Mode B / OFFAL | 40.59% / 40.56% | Same | exact at reported precision |
| Monthly MaxDD | 27.21% (2020-10) | Same | exact at reported precision |
| Worst rolling 12m | −11.89% (2018-09) | Same | exact at reported precision |

The user's report states that project compilation completed with zero warnings and that no code edits occurred since `R-P2AF-HASH`. Those claims are not independently verifiable from this package alone. The report does not establish that the runtime-provided DMS CSV / FRED history is byte-immutable.

## Independently checked on supplied ZIP

- The 13 named runtime modules match Mia's most recent byte-size table, including 29,608 B for `catalyst300_p2a2.py`, 6,550 B for `catalyst300_p2a3.py`, 8,597 B for `catalyst300_p2a3f.py`, and 26,395 B for `catalyst300_p2a3g.py`.
- The snapshot also includes `catalyst300_history_tests.py` (10,090 B), which is optional for the active replay closure but useful for recovering parser checks: **14 Python archive files in total**.
- The 14 archive copies match the 14 original files in user-supplied `project.zip` byte-for-byte; `MANIFEST.json` retains the raw SHA-256 and byte lengths.
- Project ZIP SHA-256: `876fc1b740fef216aeef2cbe460b62a2ddb4d884b3a4376817e4938d97defa42`.

## Independent restore waived; possible future audit

The repository owner explicitly chose to skip a clean independent restore for the current v1.1.0 **source freeze**, and no Git tag is created. The points below remain optional future reproducibility-audit work, not blockers for saving exact source bytes.

1. Preserve Phase 2A-FINAL original `phase2af_manifest.txt`, final report and six raw evidence objects, including actual full source hashes, run IDs and source/vendor data timestamps.
2. In a clean isolated QC project restore archived sources with original names, compare hashes and perform the intended Mode B probes.
3. Reconcile results and data revisions to the earlier accepted runs; record the fresh restore backtest ID and first differing row if any.
4. Keep Real ETF `v1.0.0` untouched. `SOURCE_FROZEN` reflects the approved archive; any later independently reproduced release or tag is a separate decision.
