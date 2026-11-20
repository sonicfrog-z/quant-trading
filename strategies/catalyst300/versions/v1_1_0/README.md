# Catalyst300 Historical Reference Mode B — v1.1.0 source freeze

**Status: SOURCE FROZEN; MIA AS-RUN VERIFIED; INDEPENDENT RESTORE WAIVED.** This GitHub archive is a source freeze, not an independently reproduced QuantConnect result or an executable 2003–2026 trading backtest. The owner explicitly waived the clean-environment restore for this source freeze. No release Git tag is being created.

All 14 Python modules were copied without changing their content from the uploaded `project.zip`. Each archive filename uses the `_v1_1_0.py` suffix, preserving the existing Catalyst300 naming convention. `MANIFEST.json` and `SHA256SUMS.txt` give byte sizes and SHA-256 hashes. This is a standalone source snapshot including all imports referenced by the latest `main.py` even if a module is primarily used by other algorithm modes.

## Restore (in an isolated worktree/project)

1. Restore each archived `*_v1_1_0.py` to its `original_path` listed in `MANIFEST.json` (remove the version suffix). **Do not restore into production or overwrite the real-ETF v1.0.0 directory.**
2. Verify every restored file against the listed byte length and SHA-256. Run Python syntax checks; LEAN runtime needs its own `AlgorithmImports`.
3. Using a separately cloned QC project, run the Phase 2A probes with `mode=p2a2`, `p2a2_task=p3g`, `p3g_task=final`, and each `f_task` in `y2022`, `p3fr`, `prov`, `hash`.
4. Collect `phase2af_final_report.txt`, `phase2af_manifest.txt`, all six `phase2af_*.txt` evidence files, their actual QC backtest IDs and hashes, plus all relevant params and data revision details. These **were not present** in the uploaded ZIP.
5. For an **optional future independent reproducibility audit**, compare the full Month/Leverage/Performance/Provenance metrics to the canonical evidence and inspect mismatches. This step was waived for the current source freeze. A later independently verified release or annotated tag requires separate authorization.

## Data/reproducibility caveats

- The DMS returns CSV is requested from an external URL at runtime; FRED T5YIE is pulled through QC history. Code hashes cannot freeze vendor data revisions. Respect vendor/QuantConnect licensing when deciding where to store raw datasets.
- The `_T5_TAIL` and DMS official allocation anchors are embedded in the archived code.
- `catalyst300_p2a3f.py` is kept for forensic reproducibility even though it is not needed by the primary Mode B replay path.
- `mia.ipynb` is excluded because the supplied census says it was unused for the historical reference.
- v1.1.0 is the approved **source-frozen** historical Mode B artifact under the existing MINOR classification. Mia reported an as-run regression PASS. Do not misrepresent it as a clean-restored or independently reproduced release.

## New Mia as-run verification (2026-11-20)

See [`VERIFICATION_AS_RUN.md`](VERIFICATION_AS_RUN.md) for reported metrics and the full run ID. **This was a re-run in QC, not a clean restoration from the GitHub archive.** Archive source file content and SHA-256 hashes remain unchanged.
