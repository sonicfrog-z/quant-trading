# Phase 3B-1 evidence index

## Evidence available for review

- The source ZIP supplies the current DEV project files. [The snapshot manifest](../../../strategies/catalyst300/snapshots/qc-40154865-phase3b1-r1/MANIFEST.json) records the file identities checked for this archive.
- Mia's initial and R1 reports and the final independent review are available in the shared conversation. The findings documented here are attributed to those reports or explicitly identified as observations from the exported source.
- [BACKTEST_LEDGER.csv](BACKTEST_LEDGER.csv) records 22 identifiable initial entries and 19 R1 entries. Five initial entries and all 19 R1 entries have a full ID as displayed in the shared reports. The other 17 initial entries are prefixes. Mia reported 24 initial runs, so at least two initial entries lack even a distinct identifier in the visible summary. The P5 shorthand includes several versions and account configurations without a complete label-to-ID mapping. The original ledger is needed to resolve the gap.
- Full IDs have been transcribed and checked for 32 hexadecimal characters. QC run identity, actual dates, engine builds, and historical source digests require original records. A source default recorded in the ledger is a property of the uploaded snapshot and does not establish a run's requested or actual window.

## Reported QuantConnect evidence

Paths below are reported Object Store keys in the DEV project. No Object Store exports were supplied with the ZIP.

| Coverage | Reported key or recovery source | Archive status |
| --- | --- | --- |
| Initial P1–P9 | `catalyst300_dev/p1_results.txt` through `catalyst300_dev/p9_results.txt` | Export pending. Mia described the P1–P7 entries as re-banked in R1. |
| Initial run ledger and R1–R9 handoff | `catalyst300_dev/phase3b1_deliverables.txt` | Export pending. Section 1 reportedly contains all 24 full initial IDs. |
| R1 project inventory | `catalyst300_dev/r1a_source_export.txt` | Export pending. The ZIP and manifest now provide independent byte counts and fingerprints for the current snapshot. |
| P3R1 fills and handler order | `catalyst300_dev/p3r1_results.txt` | Export pending. Compare the canonical run's assertions, source snapshot, and event sequence. |
| P4R1 queue and drain | `catalyst300_dev/p4r1_results.txt` and canonical run event log | Export pending. Match Q1–Q5 to submission, fill, order-ID correlation, batch completion, post-fee sizing and reconciliation. |
| P5R1 configuration matrix | `catalyst300_dev/p5_r1d_results.txt` and A–D run logs | Export pending. Retrieve effective models, cash and settlement changes, TQQQ comparisons and open-order reservation observations. |
| P6R1 history and normalization | `catalyst300_dev/p6r1_results.txt` | Export pending. Retain the v1 log-truncation record and the v2 gated logs. |
| P8R1 guards | v5 canonical run log and any existing banked export | The R1 report names no standalone evidence key. Locate the existing canonical evidence and record its actual source. Keep the v4 defect evidence. |
| Corrected interpretation and run records | `catalyst300_dev/r1_corrections.txt` v2 | Export pending. Mia reported a ledger-section correction. |
| Historical source identity | QC backtest source snapshots or dated source exports | Pending for canonical and failed variants. Link a source digest or immutable export per run when available. |

## Canonical references and implications

| Probe | Reference | Source pointer | Review disposition and implication |
| --- | --- | --- | --- |
| P3R1 | `d58f2842111e7d6f2d349d8e89e94c40` | v4, reported. Current counterpart `probe_p3r1.py`. | Pass for observed timing, retain T−5 as the initial control. |
| P4R1 | `e1990bdeae3746553c852214f80ea70d` | v3, reported. Current counterpart `probe_p4r1.py`. | Conditional for the prototype. Keep the planned-sell batch barrier and single execution owner as engine requirements. |
| P5R1 | A–D, [individual run IDs](BACKTEST_LEDGER.csv) | `p5r1_cfg=A/B/C/D`, reported. Current counterpart `probe_p5r1.py`. | Inconclusive for the CASH model discrepancy. Track cash, order reservations and broker buying power independently. |
| P6R1 | `900e61034970074c952af45bdde7794f` | v2, reported. Current counterpart `probe_p6r1.py`. | Conditional for the data architecture. Cross-request signal parity and fill-forward remain open. |
| P8R1 | `4145d9bf428628f6ff673492f0d03ea2` | v5, reported. Current counterpart `probe_p8r1.py`. | Pass for demonstrated guards. Implement deadline-aware handling for every order type. |

## Source observations to reconcile with the historical runs

1. The current P3R1 source registers D2 with the expectation that `on_data` would run before the scheduled handler. Mia reported the opposite observed order. Keep the pre-registered hypothesis and the refuting result. The current source also labels D3 as price freshness and D4 as configuration logging, whereas the R1 summary labels D3 as model stacking and D4 as log-cap disclosure. The original canonical log and source snapshot are needed to map the labels to the recorded evidence.
2. The current P4R1 callback updates probe bookkeeping and enqueues a follow-up action. It leaves follow-up order submission to the drain. The independently reviewed engine design requires capturing events in the callback and applying execution state transitions from one owner. Verify the prototype's order-ID linkage and multi-sell behavior against the canonical event trace.
3. The current P5R1 D5 assertion describes a manual Reg T estimate. The initial P5 report separately describes a ticket-free API route. Tie each buying-power claim to its run, effective model and calculation before treating those records as engine acceptance evidence.
