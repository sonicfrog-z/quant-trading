"""Catalyst 300 version manifest - v1.0.0 (FROZEN, signed off 2026-11-17).

Release: v1.0.0 "DMS Replicated / Real ETF" - canonical backtest
R-P1C-2 b6163f0e15b97c448d45c12e46614bcd (End $253,087.66 as-run through
2026-08-18). The extended data tail (through 2026-08-21) is non-canonical.

ARCHIVE INVENTORY (versions/v1_0_0/): every archive was transcribed from a
verbatim in-context readback of the live file and verified byte-exact by
create_file fileSize == live size, plus lint-mirror identity (each archive
reproduces its live file's standing lint warnings at identical line numbers).

    archive                                  bytes   lines  lint mirror
    catalyst300_baseline_v1_0_0.py            2823      71  -
    catalyst300_history_v1_0_0.py            15415     393  221:20, 179:1
    catalyst300_perf_v1_0_0.py                7143     200  164:25
    catalyst300_history_tests_v1_0_0.py      10090     328  16:1 try/catch
    catalyst300_core_v1_0_0.py               10329     251  35, 43, 78, 86
    catalyst300_tests_v1_0_0.py              16137     351  -
    catalyst300_recon_v1_0_0.py              18069     425  323:24, 324:45
    main_v1_0_0.py                           30020     655  581:12 getattr

Line-count convention: line N exists iff a read_file at N returns it
(no trailing empty line counted). Not versioned by design: mia.ipynb,
object-store evidence files, probe backtests.

REGRESSION GATE (restore acceptance): R-P2A2-REG-GATE5
ff036eadba73ef5488cf735880ccd3db - the 13th identical-trading run and the
first with the complete versions/ folder present. Identity values that any
restore must reproduce exactly (parameters compare_with=1, exports=1,
fee_bps=0, mode=strategy, recon_rows=0, slippage_bps=2, variant=p1c):
    End Equity $253,233.92; Total Orders 52; Fees $0.00; Net Profit 153.234%
    Sharpe 1.096; Sortino 1.329; Drawdown 13.600%; PSR 46.727%
    Holdings $239,884.80; Net Profit $144,148.48; Volume $3,905,772.85
    p-value 0.06547523334049876 (one-sided daily excess vs QQQ)
    CAT300_ORDERS submitted=52 filled=52 invalid=0
    CAT300_RECON_SUMMARY months=41 match=41 lev_mismatch=0 sig_mismatch=0
    CAT300_BOUNDS first=2023-03-06 first_eq=100000.00 last=2026-08-21
        last_eq=253233.92 rows=870
    CAT300_COMPARE orders=52 baseline=52 matched=15 diffs=37 (expected:
    diffs begin at order#16 where TQQQ substitution diverges from the
    superseded v9 QQQ baseline - not a failure)

RESTORE PROCEDURE (see CATALOG.py): read the archive file, create_file it
at the project root under its ORIGINAL name (versions/ prefix and the
_v1_0_0 suffix stripped, e.g. main_v1_0_0.py -> main.py), verify the
created fileSize matches the table above, compile clean, then run the
regression gate with the parameters above and require every identity value.

BUMP RULES: any edit to a root module increments the version and creates a
new versions/vX_Y_Z/ subfolder with all eight re-archived files; v1_0_0 is
read-only history. Never edit an archived file in place.

TRANSCRIPTION LESSON (2026-11-17): the recon archive initially landed at
18,086 B (+17) because ",".join was normalized to ", ".join in 11 calls
and 6 continuation lines were re-aligned. Do not normalize idioms,
spacing, or continuation alignment when transcribing; verify with fileSize.
"""
