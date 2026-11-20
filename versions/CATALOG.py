"""Catalyst 300 code-version catalog (single tracking point for restores).

Structure:
  versions/
    CATALOG.py                  <- this file: version list + bump rules
    v<MAJOR>_<MINOR>_<PATCH>/   <- one sub-folder per released version
      <module>_vX_Y_Z.py        <- byte-exact archive copies (original name
                                   with a version suffix; restore = create
                                   the file at the project root under the
                                   ORIGINAL name from the archived content)
      VERSION.py                <- per-version manifest: file sizes, status,
                                   verification backtest ids, restore steps

Bump rules:
- PATCH (x.y.Z): metadata, version stamps, logging, documentation only.
  Trading must remain identical; regression gate re-run required.
- MINOR (x.Y.0): new research/diagnostic modules or additive diagnostics;
  trading logic untouched.
- MAJOR (X.0.0): any change to trading rules, execution, or state machines;
  requires fresh sign-off and a new frozen reference.

Version list (newest last):
- v1.0.0  2026-11-17  CURRENT  Phase 1 signed off, "DMS Replicated / Real
  ETF". Byte-exact archive of main.py plus all 7 dependency modules, every
  file carrying __version__ = "1.0.0". Canonical verification targets:
  End $253,233.92 (extended data tail to 2026-08-21), 52 orders, fees $0.00,
  Sharpe 1.096, Sortino 1.329, PSR 46.727%, DD 13.600%,
  p-value 0.06547523334049876, RECON 41/41, BOUNDS rows=870.
"""
