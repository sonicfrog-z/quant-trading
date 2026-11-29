# Catalyst 300 DEV Phase 3B-1 R1 source snapshot

| Item | Record |
| --- | --- |
| QuantConnect project | Catalyst 300 - DEV, `40154865`, as identified by Mia's R1 report and the supplied export |
| Source export | `project(6).zip`, with payload under `project/` |
| ZIP SHA-256 | `8e0abe5856a19f13085f080156f730cb3d6f451b76a009dc582aca984b34fa72` |
| Payload | 16 Python files totaling 84,234 bytes and one notebook of 1,029 bytes |
| Status | Source snapshot verified against the supplied ZIP. Historical run provenance and raw evidence remain pending. |

This directory contains the complete exported probe project. `main.py` dispatches P1–P9 and the five R1 variants. `probe_common.py` holds shared helpers. The notebook is the exported sample QuantBook notebook with no saved cell outputs.

[MANIFEST.json](MANIFEST.json) lists all 17 files, their roles, sizes, and SHA-256 digests. From this directory, run `sha256sum -c SHA256SUMS.txt` to verify the payload. The ZIP digest identifies the original input archive. The Git snapshot contains its extracted payload.

To restore the layout, place the 17 listed files at the root of an isolated QuantConnect Python research project. Keep the filenames intact so the dispatcher's imports resolve. The project depends on QuantConnect LEAN and its data environment. Run parameters and source defaults belong to individual probes. See the [research handoff](../../../../research/catalyst300/phase3b1/HANDOFF.md) for limitations and the reported run records.

This is a research artifact under the DEV project. The older strategy releases and snapshots for QC project `39591404` retain their own provenance. Historical backtest snapshots or equivalent dated exports are needed to link individual runs to source bytes.
