# Phase 3B-1 R1 acceptance-closure report

These findings summarize Mia's R1 report for QC DEV project `40154865`. Mia reported 19 R1 runs on B-MICRO, one backtest in flight at a time, with recorded failures retained. Full reported run IDs appear in the [ledger](BACKTEST_LEDGER.csv).

| Probe | Canonical or accepted reference | Finding reported by Mia |
| --- | --- | --- |
| P3R1 | `d58f2842111e7d6f2d349d8e89e94c40` v4 | 8 orders and 8 fills. Mean absolute fill price distance from the official close was 7.37 bps at T−5 and 4.65 bps at T−2. Scheduled handlers ran before `on_data` in the same slice. The report also describes model stacking and a persisted log cap of approximately 20–25k characters. |
| P4R1 | `e1990bdeae3746553c852214f80ea70d` v3 | 10 orders. Q1–Q5 were reported verified. A fill could arrive synchronously inside order submission, before the return of its ticket. The independent review requested the complete queue and multi-sell event evidence. |
| P5R1 | Configurations A–D, each with its own ID in the ledger | Six trades per configuration reported. In the tested setup the Alpaca CASH request showed effective MARGIN, the default CASH case could use unsettled proceeds, the open limit order showed no observed reservation, and Alpaca fees were $0. The documented-versus-observed discrepancy remains inconclusive. |
| P6R1 | `900e61034970074c952af45bdde7794f` v2 | Two orders. Pre-open daily history stopped at the previous session. Post-close history included the completed session exactly once on checked dates. RAW execution prices were observed on event dates. ADJUSTED and SCALED_RAW produced different levels. The report logged 23 exactly-once daily days and zero zero-volume bars. Actual fill-forward behavior remains open. |
| P8R1 | `4145d9bf428628f6ff673492f0d03ea2` v5 | Five orders with nine recorded attempts and three gate passes. Reported guards covered holidays, market closure, deadlines, stale data and unresolved orders. An accepted 12:39 ET MOC filled at the 13:00 early close. The unguarded pre-open market-order control converted to MOO. A blind pre-close cancellation had canceled a legitimate MOC in v4. |

The R1 report refined the original scheduling claim. In these probes `every_day(security)` respected the tradable-day calendar, while explicit `date_rules.on()` callbacks could fire on a holiday. The submission path used an explicit market-open check. The independent review further narrowed the MOC correction to deadlines and order state, including unresolved handling after the expected fill.

The T−5 and T−2 distance figures measure absolute price differences against the official close for the tested runs. Signed execution impact, actual broker latency and an optimal final submission time remain unverified. See the [requirements register](PHASE3B2_REQUIREMENTS.md) for the resulting design decisions.
