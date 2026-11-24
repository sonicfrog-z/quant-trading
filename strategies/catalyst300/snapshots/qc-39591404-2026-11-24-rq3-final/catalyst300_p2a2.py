"""Catalyst 300 Phase 2A-2 analysis harness (validation-only).

Dispatched from initialize when mode="p2a2"; never subscribes, never
orders, never touches the frozen v1.0.0 trading rules. Tasks are chosen
with the p2a2_task parameter:
  ingest - re-download the DMS monthly returns CSV, strict-parse it with
           catalyst300_history, emit the coverage report plus the open
           HFMF-vs-DBMF December check (Deliverable A / E).
  tqqq   - synthetic daily-reset 3x TQQQ from QQQ + DGS3MO financing,
           validated against the DMS TQQQ column and real QC TQQQ with
           the pre-declared ProxyValidator (Deliverable C).
  cash   - pre-BIL cash model candidates (DGS3MO / DTB3 / DTB4WK) vs BIL
           and the DMS BIL column (Deliverable D).
  sl2003 - Deliverable D FSM replay 2003-05..2007-12 on reconstructed
           inputs (chained DMS columns + DTB4WK accrual + FRED T5YIE).
Every log line is derived metadata - counts, month ranges, validator
metrics, single-cell spot values - never a bulk price-path dump.
"""

__version__ = "0.2.1"

from datetime import datetime

import pandas as pd

from AlgorithmImports import *  # noqa: F401,F403 - Resolution for history

from catalyst300_core import EnergyBreakerFSM, SmartLeverageFSM
from catalyst300_history import DmsReturnsParser, ParseError, ProxyValidator

_DMS_URL = ("https://dualmomentumsystems.com"
            "/dual-momentum-calculator?data=returns")

_KEY_COLS = ("IWB", "QQQ", "XLE", "TQQQ", "SGOL", "PDBC", "DBMF", "CAOS",
             "BIL", "IEF", "SHY", "TLT", "BOXX", "HFMF", "SSO", "UPRO",
             "URTY", "TMF", "SHNY", "VOO", "IWD", "KMLM", "HFEQ", "QLD")

_DECEMBERS = ("2019-12", "2020-12", "2021-12", "2022-12", "2023-12",
              "2024-12", "2025-12")

# Synthetic TQQQ fee scenarios (annual fractions): (label, expense, spread
# over DGS3MO on the 2x notional borrow). Pre-declared, not tuned.
_TQQQ_SCENARIOS = (("A", 0.0095, 0.0104), ("B", 0.0094, 0.0078))
_TQQQ_START = "2010-03"      # first full month after the fund's launch
_TQQQ_END = "2023-02"        # last full month reachable in-probe: history
# clips at sim time (start 2023-03-06, last bar 2023-03-03), so 2023-03
# is partial and excluded on both sides; 2023+ coverage rests on the
# banked XVAL identity (DMS TQQQ vs QC ADJUSTED TQQQ, corr 1.0000).
_TQQQ_SPLIT = "2018-01"      # in-sample / out-of-sample boundary


def _ym_range(a, b):
    """Consecutive ym ints (YYYYMM) from a to b inclusive."""
    y, m = divmod(a, 100)
    out = []
    while y * 100 + m <= b:
        out.append(y * 100 + m)
        m += 1
        if m > 12:
            y, m = y + 1, 1
    return out


class P2a2Harness:
    """Parameter-gated Phase 2A-2 tasks executed inside a probe backtest."""

    def __init__(self, algo):
        self._algo = algo
        self._task = str(algo.get_parameter("p2a2_task", "ingest"))

    def run(self):
        if self._task == "ingest":
            self._ingest()
        elif self._task == "tqqq":
            self._tqqq()
        elif self._task == "cash":
            self._cash()
        elif self._task == "sl2003":
            _sl2003(self._algo)
        elif self._task == "prox":
            self._prox()
        elif self._task == "recon":
            _recon(self._algo)
        elif self._task == "p0":
            from catalyst300_p2a3 import p0
            p0(self._algo)
        elif self._task in ("p1", "p2"):
            from catalyst300_p2a3b import p1 as _p23b1, p2 as _p23b2
            (_p23b1 if self._task == "p1" else _p23b2)(self._algo)
        elif self._task == "p3f":
            from catalyst300_p2a3f import f_run
            f_run(self._algo)
        elif self._task == "p3g":
            from catalyst300_p2a3g import g_run
            g_run(self._algo)
        elif self._task == "p2e":
            from catalyst300_p2a3b import p2e_run
            p2e_run(self._algo)
        elif self._task == "p2b1":
            from catalyst300_p2b1 import b1_run
            b1_run(self._algo)
        else:
            raise ValueError("unknown p2a2_task %r" % self._task)

    def _download(self, url):
        text = self._algo.download(url)
        self._algo.log("P2A2_DL len=%d %s" % (len(text), url[-24:]))
        return text

    def _dms(self):
        url = str(self._algo.get_parameter("p2a2_url", _DMS_URL))
        return DmsReturnsParser().parse(self._download(url))

    # ------------------------------------------------------------------
    # Task: ingest
    # ------------------------------------------------------------------
    def _ingest(self):
        algo = self._algo
        ds = self._dms()
        algo.log("P2A2_PARSE columns=%d months=%d first=%s last=%s"
                 % (len(ds.columns), len(ds.months),
                    ds.months[0], ds.months[-1]))
        unknown = [c for c in _KEY_COLS if c not in ds.columns]
        if unknown:
            raise ParseError("strategy columns missing from CSV: %s"
                             % ",".join(unknown))
        for col in _KEY_COLS:
            valid = ds.valid_series(col)
            algo.log("P2A2_COL %s first=%s last=%s n=%d"
                     % (col, valid[0][0], valid[-1][0], len(valid)))
        # Open check (Deliverable E): are DMS's DBMF December values the
        # HFMF column values (managed-futures predecessor) rather than
        # actual DBMF returns? Single-cell spot values only.
        for m in _DECEMBERS:
            if m in ds.months:
                algo.log("P2A2_DEC %s HFMF=%s DBMF=%s"
                         % (m, _fmt(ds.value("HFMF", m)),
                            _fmt(ds.value("DBMF", m))))
        n_both = n_eq = 0
        diffs = []
        for m in ds.months:
            h, d = ds.value("HFMF", m), ds.value("DBMF", m)
            if h is None or d is None:
                continue
            n_both += 1
            if abs(h - d) <= 1e-12:
                n_eq += 1
            elif len(diffs) < 12:
                diffs.append("%s:%+.4f/%+.4f" % (m, h, d))
        algo.log("P2A2_HFMF_DBMF n_both=%d exact=%d first_diffs=%s"
                 % (n_both, n_eq, ";".join(diffs) or "none"))

    # ------------------------------------------------------------------
    # Task: tqqq (Deliverable C)
    # ------------------------------------------------------------------
    def _tqqq(self):
        algo = self._algo
        ds = self._dms()
        closes = _hist_closes(algo, ("QQQ", "TQQQ"), datetime(2009, 12, 1),
                              datetime(2026, 9, 1))
        qqq, real = closes["QQQ"], closes["TQQQ"]
        algo.log("P2A2_HIST qqq_n=%d first=%s | tqqq_n=%d first=%s last=%s"
                 % (len(qqq), qqq.index[0].date(), len(real),
                    real.first_valid_index().date(),
                    real.last_valid_index().date()))
        # Daily risk-free (decimal) aligned to the QQQ bar dates, read
        # through the Fred custom-data type (algo.download does not serve
        # fredgraph.csv; subscriptions do work).
        rf = _fred_hist(algo, "DGS3MO", datetime(2009, 12, 1),
                        datetime(2026, 9, 1)).reindex(qqq.index).ffill()
        r_q = qqq.pct_change().dropna()
        r_real_m = _monthly(real.pct_change().dropna())
        r_f = ((1.0 + rf) ** (1.0 / 252.0)) - 1.0
        r_f = r_f.reindex(r_q.index).ffill()
        dms_t = [(m, v) for m, v in ds.series("TQQQ")
                 if v is not None and _TQQQ_START <= m <= _TQQQ_END]
        for label, expense, spread in _TQQQ_SCENARIOS:
            r_syn = 3.0 * r_q - 2.0 * r_f - expense / 252.0
            syn_m = _monthly(r_syn.dropna())
            for tgt_label, tgt, drop_first in (("dms", dms_t, False),
                                               ("real", r_real_m, True)):
                target = [(m, v) for m, v in tgt
                          if not ((drop_first and m == "2010-02")
                                  or m > _TQQQ_END)]
                pairs = _align(syn_m, target)
                _validate_log(algo, "P2A2_TQQQ", label, tgt_label, pairs,
                              _TQQQ_START, _TQQQ_SPLIT)
        # Worst months of the passing scenario are triaged in the log via
        # the validator metrics; single-month diffs if any target month
        # disagrees by more than 1pp are surfaced by _validate_log.

    # ------------------------------------------------------------------
    # Task: cash (Deliverable D)
    # ------------------------------------------------------------------
    def _cash(self):
        algo = self._algo
        ds = self._dms()
        closes = _hist_closes(algo, ("BIL",), datetime(2007, 5, 1),
                              datetime(2026, 9, 1))
        bil = closes["BIL"]
        bil_m = _monthly(bil.pct_change().dropna())
        algo.log("P2A2_BIL n_daily=%d first=%s last=%s n_months=%d"
                 % (len(bil), bil.index[0].date(), bil.index[-1].date(),
                    len(bil_m)))
        dms_bil = [(m, v) for m, v in ds.series("BIL") if v is not None]
        for cid in ("DGS3MO", "DTB3", "DTB4WK"):
            s = _fred_hist(algo, cid, datetime(2007, 5, 1), datetime(2026, 9, 1))
            algo.log("P2A2_FRED %s first=%s last=%s n=%d"
                     % (cid, s.index[0].date(), s.index[-1].date(), len(s)))
            r = ((1.0 + s.reindex(bil.index).ffill()) ** (1.0 / 252.0)) - 1.0
            model = _monthly(r.dropna())
            for tgt_label, tgt in (("qc", bil_m), ("dms", dms_bil)):
                pairs = [p for p in _align(model, tgt) if p[0] >= "2007-06"]
                _validate_log(algo, "P2A2_CASH", cid, tgt_label, pairs,
                              None, None)

    # ------------------------------------------------------------------
    # Task: prox (Deliverable E) - SGOL/PDBC column provenance checks.
    # No GLD/DBC columns exist in the CSV (73 columns, none named GLD):
    # the DMS SGOL/PDBC columns are themselves the pre-inception proxies,
    # so validate DMS column vs QC ADJUSTED over the real fund overlap.
    # ------------------------------------------------------------------
    def _prox(self):
        algo = self._algo
        ds = self._dms()
        algo.log("P2A2_COLS %s" % ",".join(ds.columns))
        qc_first = {"SGOL": datetime(2009, 9, 1),
                    "PDBC": datetime(2014, 11, 1)}
        for t in ("SGOL", "PDBC"):
            dms_s = [(m, v) for m, v in ds.series(t) if v is not None]
            algo.log("P2A2_PROX %s dms_first=%s dms_n=%d"
                     % (t, dms_s[0][0], len(dms_s)))
            closes = _hist_closes(algo, (t,), qc_first[t],
                                  datetime(2026, 9, 1))
            qc_m = _monthly(closes[t].pct_change().dropna())
            pairs = _align(qc_m, dms_s)
            _validate_log(algo, "P2A2_PROX", t, "dms", pairs, None, None)


# ----------------------------------------------------------------------
# Helpers (pure)
# ----------------------------------------------------------------------
def _fmt(v):
    return "NA" if v is None else "%+.4f" % v


def _close_series(df, ticker):
    """Daily close Series for one ticker from a multi-symbol history frame."""
    closes = df["close"]
    for level in (1, 0):
        try:
            pivot = closes.unstack(level=level)
        except ValueError:
            continue
        cols = [str(c) for c in pivot.columns]
        if ticker in cols:
            s = pivot.iloc[:, cols.index(ticker)]
            # Normalize to midnight so reindex against FRED dates matches.
            s.index = pd.to_datetime(s.index).normalize()
            return s.dropna()
    raise ValueError("ticker %s not found in history frame" % ticker)


def _hist_closes(algo, tickers, start, end, mode=None):
    """Daily close Series per ticker (ADJUSTED by default; pass a
    DataNormalizationMode for RAW etc.). The equities must be added
    to the Securities collection (history requests require it) - they are
    never traded; on_data ignores them because _securities stays empty."""
    syms = [algo.add_equity(t, Resolution.DAILY).symbol for t in tickers]
    df = algo.history(syms, start, end, Resolution.DAILY,
                      data_normalization_mode=(mode if mode is not None
                                               else
                                               DataNormalizationMode.ADJUSTED))
    algo.log("P2A2_HIST rows=%d cols=%s" % (len(df),
                                            ",".join(str(c) for c
                                                     in df.columns)[:80]))
    return {t: _close_series(df, t) for t in tickers}


def _fred_hist(algo, series_id, start, end):
    """Daily FRED observations (decimal) via the Fred custom-data type;
    history on the subscription symbol serves dates before the run start."""
    sym = algo.add_data(Fred, series_id, Resolution.DAILY).symbol
    df = algo.history(sym, start, end, Resolution.DAILY)
    algo.log("P2A2_FREDH %s rows=%d cols=%s"
             % (series_id, len(df),
                ",".join(str(c) for c in df.columns)[:60]))
    cols = [str(c).lower() for c in df.columns]
    if "value" not in cols:
        raise ValueError("no value column in %s history frame" % series_id)
    s = df["value"]
    if isinstance(s.index, pd.MultiIndex):
        s = s.droplevel(0)
    s.index = pd.to_datetime(s.index).normalize()
    return pd.to_numeric(s, errors="coerce").dropna() / 100.0


def _monthly(daily):
    """Compound a Series of daily returns (timestamp index) into a sorted
    [(YYYY-MM, monthly_return)] list (the shape _align expects)."""
    acc = {}
    for ts, r in daily.items():
        key = "%04d-%02d" % (ts.year, ts.month)
        acc[key] = (1.0 + acc.get(key, 0.0)) * (1.0 + float(r)) - 1.0
    return sorted(acc.items())


def _chain(pairs):
    """Chained price index {ym_int: level} from a DMS monthly return
    column. Scale-free: level starts at 1.0 and every non-null month
    multiplies by (1+return), so all pct changes are true returns."""
    out, level = {}, 1.0
    for m, v in pairs:
        if v is None:
            continue
        level *= 1.0 + v
        out[int(m[:4] + m[5:7])] = level
    return out


def _accrual_chain(algo, series_id, start, end):
    """Chained {ym_int: level} cash index from a daily FRED bill-rate
    accrual, (1+y)^(1/252)-1 per observation day, compounded monthly."""
    daily = ((1.0 + _fred_hist(algo, series_id, start, end))
             ** (1.0 / 252.0)) - 1.0
    out, level, cur, acc = {}, 1.0, None, 1.0
    for ts, r in daily.items():
        ym = ts.year * 100 + ts.month
        if ym != cur:
            if cur is not None:
                level *= acc
                out[cur] = level
            cur, acc = ym, 1.0
        acc *= 1.0 + float(r)
    if cur is not None:
        level *= acc
        out[cur] = level
    return out


def _sl2003(algo):
    """Deliverable D FSM replay 2003-05..2007-12 on reconstructed
    inputs: chained DMS return columns for QQQ/IWB month-end closes,
    DTB4WK accrual glued to the DMS BIL column for cash, FRED T5YIE.
    Signal-only - runs the frozen _step, never trades."""
    ds = DmsReturnsParser().parse(
        algo.download(str(algo.get_parameter("p2a2_url", _DMS_URL))))
    census = {c: next((m for m, v in ds.series(c) if v is not None),
                      None) for c in ("QQQ", "IWB", "BIL")}
    algo.log("P2A2_CENSUS qqq=%s iwb=%s bil=%s"
             % (census["QQQ"], census["IWB"], census["BIL"]))
    qqq = _chain(ds.series("QQQ"))
    iwb = _chain(ds.series("IWB"))
    bil = _chain(ds.series("BIL"))
    dtb = _accrual_chain(algo, "DTB4WK", datetime(2001, 1, 1),
                         datetime(2007, 12, 1))
    if not bil:
        cash = dtb
    else:
        cut = min(bil)
        head = {k: v for k, v in dtb.items() if k < cut}
        if head:
            # Splice: scale the BIL chain so the seam pct equals the
            # first BIL month's own DMS return.
            v0 = ds.value("BIL", "%04d-%02d" % divmod(cut, 100))
            scale = head[max(head)] * (1.0 + v0) / bil[cut]
            cash = dict(head, **{k: v * scale for k, v in bil.items()})
        else:
            cash = bil
    algo._me_closes = {"IWB": iwb, "QQQ": qqq, "BIL": cash}
    algo._fix_cb = True
    algo._cb = EnergyBreakerFSM()
    algo._cb_active = False
    algo._regime_alloc = {}
    algo._regime_is_xle_full = False
    algo._sl_fsm = SmartLeverageFSM(persist=True)
    algo._mirror_sl()
    prior = [v for k, v in qqq.items() if k < 200305]
    algo._sl_fsm.ath = max(prior)
    algo.log("P2A2_SL2003_ATH0 ath0=%.6f months=%d cash_n=%d"
             % (max(prior), len(prior), len(cash)))
    # T5YIE observations (percent) exactly as on_data collects them.
    s5 = _fred_hist(algo, "T5YIE", datetime(2003, 1, 1),
                    datetime(2008, 1, 1)) * 100.0
    algo._t5_dates = [ts.date() for ts in s5.index]
    algo._t5_vals = [float(v) for v in s5.values]
    algo.log("P2A2_T5 obs=%d first=%s last=%s"
             % (len(s5), s5.index[0].date(), s5.index[-1].date()))
    n = 0
    for ym in _ym_range(200305, 200712):
        info = algo._step(ym)
        if info is None:
            algo.log("P2A2_SL2003 %d SKIP" % ym)
            continue
        n += 1
        algo.log("P2A2_SL2003 ym=%d cell=%s ath=%.4f dd=%.4f "
                 "qwa=%+.4f bwa=%+.4f sl=%s months=%d trans=%s "
                 "regime=%s cb=%d"
                 % (ym, info["cell"], info["ath"], info["dd"],
                    info["q_wa"], info["b_wa"], info["sl_state"],
                    info["sl_months"], info["transition"] or "-",
                    algo._alloc_str(info["regime"]),
                    1 if info["cb_active"] else 0))
    algo.log("P2A2_SL2003_SUMMARY steps=%d window=200305-200712"
             % n)


class _ReconRun:
    """Deliverable F: full-window signal-only replay of the frozen rules
    on DMS columns + FRED T5YIE. Month m's return = the effective
    allocation from _step(m-1) applied to month m's DMS column returns.
    Breaker approximation: month-end XLE chained closes only (the live
    engine sweeps daily closes; monthly DMS columns cannot) - labeled
    INFERRED in the triage. T5YIE: seeded from history (2003-01 through
    the sim-time clip) then appended live by the frozen on_data handler
    once sim time advances."""

    def __init__(self, algo):
        self._algo = algo
        self._quiet = int(algo.get_parameter("recon_quiet", 0))
        ds = DmsReturnsParser().parse(
            algo.download(str(algo.get_parameter("p2a2_url", _DMS_URL))))
        cols = ("IWB", "QQQ", "BIL", "XLE", "TQQQ", "SGOL", "PDBC",
                "DBMF", "CAOS", "IEF", "VOO")
        firsts = {}
        for c in cols:
            s = [(m, v) for m, v in ds.series(c) if v is not None]
            firsts[c] = (int(s[0][0][:4] + s[0][0][5:7]), len(s))
        algo.log("P2A2_RECON_CENSUS " + " ".join(
            "%s=%d/n%d" % (c, firsts[c][0], firsts[c][1]) for c in cols))
        self._rets = {c: {int(m[:4] + m[5:7]): v
                          for m, v in ds.series(c) if v is not None}
                      for c in cols}
        mins = []
        for c in cols:
            wm = min(self._rets[c].items(), key=lambda kv: kv[1])
            mins.append("%s=%d:%+.4f" % (c, wm[0], wm[1]))
        algo.log("P2A2_RECON_MIN " + " ".join(mins))
        self._voo = self._rets["VOO"]
        self._caos_cut = firsts["CAOS"][0]
        iwb = _chain(ds.series("IWB"))
        qqq = _chain(ds.series("QQQ"))
        xle = _chain(ds.series("XLE"))
        algo._me_closes = {"IWB": iwb, "QQQ": qqq,
                           "BIL": _chain(ds.series("BIL")), "XLE": xle}
        algo._fix_cb = True
        algo._cb = EnergyBreakerFSM()
        algo._cb_active = False
        algo._regime_alloc = {}
        algo._regime_is_xle_full = False
        algo._sl_fsm = SmartLeverageFSM(persist=True)
        algo._mirror_sl()
        prior = [v for k, v in qqq.items() if k < 200305]
        algo._sl_fsm.ath = max(prior)
        algo.log("P2A2_RECON_SETUP ath0=%.6f months=%d"
                 % (max(prior), len(prior)))
        self._xle = xle
        s5 = _fred_hist(algo, "T5YIE", datetime(2003, 1, 1),
                        datetime(2026, 9, 1)) * 100.0
        algo._t5_dates = [ts.date() for ts in s5.index]
        algo._t5_vals = [float(v) for v in s5.values]
        algo._t5yie = algo.add_data(Fred, "T5YIE", Resolution.DAILY).symbol
        algo.log("P2A2_RECON_T5 seed_obs=%d last_seed=%s"
                 % (len(s5), s5.index[-1].date()))
        self._miss = 0
        self._monthly = []
        self._recent = []
        self._yearly = {}
        self._wr = {0: 0.0, 1: 0.0}
        self._wr_dec = {}
        self._last_pairs = []
        self._prev_eff = None
        self._last_eff = None
        self._regime_str = "-"
        self._last_sl, self._last_cb = "idle", False
        self._phase_a()

    # ----------------------------------------------------------- mechanics
    def _asset_ret(self, col, ym):
        if col == "CAOS" and ym < self._caos_cut:
            col = "IEF"  # official IEF-for-CAOS pre-2013-09 proxy
        v = self._rets.get(col, {}).get(ym)
        if v is None:
            self._miss += 1
            return 0.0
        return v

    def _apply(self, eff, m):
        pairs = [(k, w * self._asset_ret(k, m)) for k, w in eff.items()]
        self._last_pairs = pairs
        return sum(v for _, v in pairs)

    def _book(self, m, r):
        if abs(r) > 0.25 and not self._quiet:
            self._algo.log("P2A2_RECON_X ym=%d r=%+.4f alloc=%s"
                           % (m, r, self._algo._alloc_str(self._prev_eff)))
        self._monthly.append((m, r))
        y = m // 100
        self._yearly[y] = (1.0 + self._yearly.get(y, 0.0)) * (1.0 + r) - 1.0
        if m >= 202303:
            self._recent.append((m, r, self._regime_str))
        for k, v in self._last_pairs:
            c = _prov_class(k, m)
            self._wr[c] += v
            self._wr_dec.setdefault(y // 10 * 10, [0.0, 0.0])[c] += v

    def _advance(self, sig):
        self._algo._cb_sweep([(sig, self._xle[sig])], sig)
        info = self._algo._step(sig)
        self._regime_str = self._algo._alloc_str(info["regime"])
        self._prev_eff = info["effective"]
        self._last_eff = info["effective"]
        return info

    # ------------------------------------------------------------ phase A
    def _ev(self, info):
        sl, cb = info["sl_state"], info["cb_active"]
        fire = (bool(info["transition"]) or cb != self._last_cb
                or sl != self._last_sl or info["sl_months"] == 1)
        self._last_sl, self._last_cb = sl, cb
        return fire

    def _phase_a(self):
        algo = self._algo
        info = algo._step(200304)
        self._regime_str = algo._alloc_str(info["regime"])
        self._prev_eff = info["effective"]
        self._last_eff = info["effective"]
        for m in _ym_range(200305, 202302):
            self._book(m, self._apply(self._prev_eff, m))
            info = self._advance(m)
            if self._ev(info) and not self._quiet:
                algo.log("P2A2_RECON_EV ym=%d cell=%s trans=%s sl=%s/%d "
                         "cb=%d regime=%s"
                         % (m, info["cell"], info["transition"] or "-",
                            info["sl_state"], info["sl_months"],
                            1 if info["cb_active"] else 0,
                            self._regime_str))
        self._book(202303, self._apply(self._prev_eff, 202303))

    # ------------------------------------------------------------ phase B
    def on_month(self):
        algo = self._algo
        t = algo.time
        m = t.year * 100 + t.month
        sig = algo._shift_ym(m, -1)
        if 202303 <= sig <= 202607:
            info = self._advance(sig)
            if self._ev(info) and not self._quiet:
                algo.log("P2A2_RECON_EV ym=%d cell=%s trans=%s sl=%s/%d "
                         "cb=%d regime=%s"
                         % (sig, info["cell"], info["transition"] or "-",
                            info["sl_state"], info["sl_months"],
                            1 if info["cb_active"] else 0,
                            self._regime_str))
        self._book(m, self._apply(self._prev_eff, m))
        if m >= 202608:
            self._finalize()

    # ------------------------------------------------------------ finalize
    def _finalize(self):
        algo = self._algo
        for m, r, reg in self._recent:
            algo.log("P2A2_RECON_M ym=%d r=%+.4f alloc=%s" % (m, r, reg))
        tot = self._wr[0] + self._wr[1]
        algo.log("P2A2_RECON_PROV verified=%.4f unverified=%.4f tot=%.4f"
                 % (self._wr[0], self._wr[1], tot))
        for dec in sorted(self._wr_dec):
            v, u = self._wr_dec[dec]
            algo.log("P2A2_RECON_PROV_D y=%ds verified=%.4f unverified=%.4f"
                     % (dec, v, u))
        extra = [(m, self._apply(self._last_eff, m)) for m in (202609, 202610)]
        algo.log("P2A2_RECON_STATS_CUTOFF %s"
                 % _recon_stats(self._monthly, self._voo, self._miss))
        algo.log("P2A2_RECON_STATS_ANCHOR %s"
                 % _recon_stats(self._monthly + extra, self._voo,
                                self._miss))
        for y in sorted(self._yearly):
            algo.log("P2A2_RECON_YR y=%d r=%+.4f" % (y, self._yearly[y]))


def _recon(algo):
    run = _ReconRun(algo)
    algo.schedule.on(algo.date_rules.month_start("QQQ"),
                     algo.time_rules.at(8, 0), run.on_month)


def _prov_class(col, ym):
    # 0 = verified-real exposure, 1 = DMS back-fill / unverified proxy
    if col in ("IWB", "QQQ", "BIL", "XLE", "IEF"):
        return 0
    if col == "DBMF":
        return 0 if ym <= 202507 else 1
    if col == "CAOS":
        return 0 if (ym < 201309 or ym >= 202303) else 1
    if col == "TQQQ":
        return 0 if ym >= 201003 else 1
    if col == "SGOL":
        return 0 if ym >= 200909 else 1
    if col == "PDBC":
        return 0 if ym >= 201411 else 1
    return 1


def _pearson(xs):
    n = len(xs)
    mx = sum(x for x, _ in xs) / n
    my = sum(y for _, y in xs) / n
    cov = sum((x - mx) * (y - my) for x, y in xs)
    vx = sum((x - mx) ** 2 for x, _ in xs) ** 0.5
    vy = sum((y - my) ** 2 for _, y in xs) ** 0.5
    return cov / (vx * vy) if vx and vy else 0.0


def _recon_stats(monthly, voo, miss):
    """Stats block for a [(ym, r)] strategy month list."""
    n = len(monthly)
    eq, rows = 1.0, []
    for ym, r in monthly:
        eq *= 1.0 + r
        rows.append((ym, eq))
    cagr = eq ** (12.0 / n) - 1.0
    pk, pk_ym, ddmax, dd_pk, dd_tr, dd_pk_val = 1.0, rows[0][0], 0.0, None, None, None
    for ym, e in rows:
        if e >= pk:
            pk, pk_ym = e, ym
        dd = 1.0 - e / pk
        if dd > ddmax:
            ddmax, dd_pk, dd_tr, dd_pk_val = dd, pk_ym, ym, pk
    rec = next((ym for ym, e in rows
                if ym > dd_tr and e >= dd_pk_val), None) if dd_tr else None
    pos = sum(1 for _, r in monthly if r > 0) / float(n)
    wmin = None
    for i in range(11, n):
        w = 1.0
        for _, r in monthly[i - 11:i + 1]:
            w *= 1.0 + r
        wmin = w if wmin is None else min(wmin, w)
    w12 = 1.0 - (wmin if wmin is not None else 1.0)
    common = [(r, voo[m]) for m, r in monthly if m in voo]
    cr = _pearson(common) if len(common) > 2 else 0.0

    def seg(a, b):
        ms = [(ym, r) for ym, r in monthly if a <= ym <= b]
        if not ms:
            return 0.0
        e = 1.0
        for _, r in ms:
            e *= 1.0 + r
        return e ** (12.0 / len(ms)) - 1.0

    def cal(y):
        e = 1.0
        cnt = 0
        for ym, r in monthly:
            if ym // 100 == y:
                e *= 1.0 + r
                cnt += 1
        return (e - 1.0) if cnt else 0.0

    return ("n=%d cagr=%.4f maxdd=%.4f ddpeak=%d ddlow=%d ddrec=%s "
            "pos=%.3f worst12=%.4f corr_spx=%.3f(n=%d) miss=%d "
            "y2008=%+.4f y2020=%+.4f y2022=%+.4f d00s=%.4f d10s=%.4f "
            "d20s=%.4f"
            % (n, cagr, ddmax, dd_pk or 0, dd_tr or 0, rec or 0, pos,
               w12 or 0.0, cr, len(common), miss, cal(2008), cal(2020),
               cal(2022), seg(200305, 200912), seg(201001, 201912),
               seg(202001, 202610)))


def _align(proxy, target):
    """Intersect two [(month, value)] lists; returns [(m, p, t)]."""
    t = dict(target)
    out = []
    for m, v in proxy:
        if m in t and t[m] is not None and v is not None:
            out.append((m, v, t[m]))
    return out


def _validate_log(algo, tag, label, tgt_label, pairs, start, split):
    """Run the pre-declared validator on full + split windows; log lines."""
    if len(pairs) < 2:
        algo.log("%s %s %s n=0 SKIP" % (tag, label, tgt_label))
        return
    windows = [("full", pairs)]
    if split:
        windows.append(("is1", [p for p in pairs if p[0] < split]))
        windows.append(("oos", [p for p in pairs if p[0] >= split]))
    for wlabel, wpairs in windows:
        if len(wpairs) < 2:
            continue
        proxy = [(m, p) for m, p, _ in wpairs]
        target = [(m, t) for m, _, t in wpairs]
        passed, reasons, metrics = ProxyValidator().validate(proxy, target)
        algo.log("%s %s %s %s n=%d corr=%.4f te_bp=%.1f rms_bp=%.1f "
                 "vr=%.3f dd_p=%.3f dd_t=%.3f pass=%d%s"
                 % (tag, label, tgt_label, wlabel, len(wpairs),
                    metrics["corr"], metrics["te_bp"], metrics["rms_bp"],
                    metrics["vol_ratio"], metrics["maxdd_proxy"],
                    metrics["maxdd_target"], 1 if passed else 0,
                    "" if passed else " reasons=" + ";".join(reasons[:2])))
        worst = max(wpairs, key=lambda p: abs(p[1] - p[2]))
        algo.log("%s %s %s %s worst %s syn=%+.4f tgt=%+.4f"
                 % (tag, label, tgt_label, wlabel, worst[0], worst[1],
                    worst[2]))
