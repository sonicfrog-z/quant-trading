"""Phase 3B-2B live-path probe (TEMPORARY main.py).

The frozen Phase 1B algorithm is preserved byte-exact (30,290 B) in
catalyst300_frozen_main.py and is restored to main.py after the live-path
backtests. This probe runs Catalyst300Live (frozen decisions + live-ready
plumbing) over the canonical window.

Bootstrap case selection via parameter live_start=YYYYMMDD (default:
frozen start 2023-03-06 = Case A).
"""
from AlgorithmImports import *
from catalyst300_live import Catalyst300Live


class LiveProbe(Catalyst300Live):
    pass
