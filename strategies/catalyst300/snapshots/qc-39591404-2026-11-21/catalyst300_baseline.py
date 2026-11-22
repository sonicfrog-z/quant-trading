"""Canonical Catalyst 300 (v9) order book - regression baseline for compare_with.

Source: R-V9REF identity run f9258119f9d8d0d93ff2da25815bb12f, proven
byte-identical in trading to the Phase 1 canonical backtest
4f0416efda68c657910540ef08b4881d (52 orders, End $214,367.12, realized net
profit $106,797.00, REPLAY_SUMMARY and SL history exact matches).

Rows are (ticker, fill date yyyymmdd, signed fill quantity), in order-id
order (row i = order id i+1). Fill prices are excluded on purpose: they are
data-derived and vendor revisions of adjusted prices would produce float
false positives. A regression is flagged on symbol, fill date or quantity.
"""

__version__ = "1.0.0"

# (id, ticker, fill date, qty) captured from the R-V9REF order book
# 2026-11-17; see the module docstring for provenance.
BASELINE_ORDERS = [
    ("XLE", 20230307, 2456),    # 1  initial entry, marketOnOpen 2023-03-07
    ("XLE", 20230501, -1220),   # 2
    ("TQQQ", 20230501, 3467),   # 3  Smart Leverage deployment
    ("TQQQ", 20230703, -623),   # 4
    ("XLE", 20230703, 298),     # 5
    ("TQQQ", 20230801, -2844),  # 6  SL liquidation
    ("XLE", 20230801, 1562),    # 7
    ("XLE", 20231101, -3096),   # 8
    ("PDBC", 20231101, 3080),   # 9
    ("SGOL", 20231101, 2105),   # 10
    ("DBMF", 20231101, 1622),   # 11
    ("DBMF", 20231201, -1622),  # 12
    ("PDBC", 20231201, -3080),  # 13
    ("SGOL", 20231201, -2105),  # 14
    ("XLE", 20231201, 1536),    # 15
    ("QQQ", 20231201, 154),     # 16
    ("QQQ", 20240301, -154),    # 17
    ("XLE", 20240301, 1664),    # 18
    ("XLE", 20240603, -1605),   # 19
    ("QQQ", 20240603, 154),     # 20
    ("QQQ", 20241101, -154),    # 21
    ("XLE", 20241101, 1725),    # 22
    ("XLE", 20250401, -3320),   # 23
    ("DBMF", 20250401, 2097),   # 24
    ("PDBC", 20250401, 3779),   # 25
    ("SGOL", 20250401, 1662),   # 26
    ("SGOL", 20250501, -878),   # 27
    ("DBMF", 20250501, -1055),  # 28
    ("PDBC", 20250501, -1720),  # 29
    ("CAOS", 20250501, 834),    # 30
    ("CAOS", 20250602, -834),   # 31
    ("DBMF", 20250602, -1042),  # 32
    ("PDBC", 20250602, -2059),  # 33
    ("SGOL", 20250602, -784),   # 34
    ("XLE", 20250602, 1892),    # 35
    ("QQQ", 20250602, 143),     # 36
    ("QQQ", 20250801, -143),    # 37
    ("XLE", 20250801, 1892),    # 38
    ("XLE", 20251103, -1896),   # 39
    ("QQQ", 20251103, 129),     # 40
    ("QQQ", 20260202, -129),    # 41
    ("XLE", 20260202, 1580),    # 42
    ("XLE", 20260401, -3468),   # 43
    ("PDBC", 20260401, 4039),   # 44
    ("DBMF", 20260401, 2342),   # 45
    ("SGOL", 20260401, 1567),   # 46
    ("DBMF", 20260501, -2342),  # 47
    ("PDBC", 20260501, -4039),  # 48
    ("SGOL", 20260501, -1567),  # 49
    ("XLE", 20260501, 3506),    # 50
    ("XLE", 20260701, -1726),   # 51
    ("QQQ", 20260701, 127),     # 52
]
