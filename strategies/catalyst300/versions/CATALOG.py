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
- v1.0.0  2026-11-17  FROZEN  Phase 1 signed off, "DMS Replicated / Real
  ETF". Byte-exact archive of main.py plus all 7 dependency modules, every
  file carrying __version__ = "1.0.0". Canonical verification targets:
  End $253,233.92 (extended data tail to 2026-08-21), 52 orders, fees $0.00,
  Sharpe 1.096, Sortino 1.329, PSR 46.727%, DD 13.600%,
  p-value 0.06547523334049876, RECON 41/41, BOUNDS rows=870.
- v1.1.0  2026-11-20  SOURCE_FROZEN  Historical Reference Mode B.
  Exact-source snapshot: versions/v1_1_0/, 14 Python modules (13 runtime
  closure + history parser tests). Mia-reported as-run regression PASS:
  R-MODEB-VERIFY c3f68c52d5087181323dce3a7fbcacbb.
  279 months (2003-05 to 2026-07), 19 nonzero/260 zero reference diffs;
  Mode B CAGR 40.59%, OFFAL 40.56%, monthly MaxDD -27.21%.
  Independent clean restore explicitly waived by owner; NOT performed.
  This is source freeze, not independently reproducible trading validation.
  No release Git tag created. Real ETF v1.0.0 is unchanged.

Research checkpoint (not a semantic-version release):
- PHASE_3D3A2D_R4_PREFLIGHT_ACCEPTED (2026-12-04), DEV 40154865.
  Snapshot: snapshots/qc-40154865-phase3d3a2d-r4-preflight/.
  19 QC files; observer 331 + execution 296 checks (mixed local and
  Mia-reported evidence). Normal, Stress, cloud persistence pending.
  See research/catalyst300/phase3d3a2d/. Frozen versions unchanged.
"""
