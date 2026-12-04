"""Catalyst 300 Phase 1B standardized performance statistics.

Computes reconcilable stats from the complete daily equity series inside
the backtest (no reliance on truncated logs or the Returns chart).
Conventions (documented in the Phase 1B report):
- Daily returns r_t from consecutive daily equity observations.
- CAGR: (V_end / V_start)^(252 / n_days) - 1.
- Max DD: daily; also month-end DD from last trading day of each month.
- Ann vol: sample std(r_t) * sqrt(252).
- Sharpe rf=0: mean(r_t) / std(r_t) * sqrt(252).
- Sharpe rf: mean(r_t - rf_t) / std(r_t - rf_t) * sqrt(252), rf_t = daily
  equivalent of DGS3MO annual yield: (1 + y/100)^(1/252) - 1, forward
  filled over non-observation days.
- Sortino rf=0: mean(r_t) / downside std(r_t) * sqrt(252), downside std
  over negative r_t only (sample std).
- Calmar: CAGR / max daily DD.
- Annual returns: calendar-year compounded from month-end chain.
- Avg invested: mean of holdings_value / total_portfolio_value.
"""

__version__ = "1.0.0"


def _mean(xs):
    return sum(xs) / len(xs) if xs else float("nan")


def _std(xs):
    if len(xs) < 2:
        return float("nan")
    m = _mean(xs)
    return (sum((x - m) ** 2 for x in xs) / (len(xs) - 1)) ** 0.5


def _max_dd(vals):
    peak = vals[0]
    dd = 0.0
    for v in vals:
        peak = max(peak, v)
        if peak > 0:
            dd = max(dd, 1.0 - v / peak)
    return dd


def compute_stats(days, rf=None):
    """days: list of (date, equity, invested_value). rf: dict date->daily rf."""
    if len(days) < 2:
        return {}
    dates = [d for d, _, _ in days]
    vals = [v for _, v, _ in days]
    inv = [i for _, _, i in days]
    rets = [vals[i] / vals[i - 1] - 1.0 for i in range(1, len(vals))]

    total = vals[-1] / vals[0] - 1.0
    n = len(rets)
    cagr = (vals[-1] / vals[0]) ** (252.0 / n) - 1.0
    dvol = _std(rets)
    vol = dvol * (252.0 ** 0.5)
    sharpe0 = _mean(rets) / dvol * (252.0 ** 0.5) if dvol > 0 else float("nan")

    sharpe_rf = float("nan")
    rf_missing = 0
    if rf is not None:
        ex = []
        for i in range(1, len(vals)):
            d = dates[i]
            rf_d = rf.get(d)
            if rf_d is None:
                prior = [k for k in rf if k <= d]
                if prior:
                    rf_d = rf[max(prior)]
                else:
                    # No observation and no prior on this day: the
                    # excess-return sample EXCLUDES the day and counts
                    # it (3D-3A-2D: never a silent zero default).
                    rf_missing += 1
                    continue
            ex.append(rets[i - 1] - rf_d)
        s = _std(ex)
        sharpe_rf = _mean(ex) / s * (252.0 ** 0.5) if s > 0 else float("nan")

    neg = [r for r in rets if r < 0]
    dstd = _std(neg)
    sortino = _mean(rets) / dstd * (252.0 ** 0.5) if dstd and dstd > 0 \
        else float("nan")

    maxdd = _max_dd(vals)

    # Month-end series: last observation per calendar month.
    me = {}
    for d, v in zip(dates, vals):
        me[(d.year, d.month)] = v
    me_vals = [me[k] for k in sorted(me)]
    me_dd = _max_dd(me_vals)

    # Annual returns from month-end chain (first month uses starting equity).
    ann = {}
    prev = vals[0]
    by_ym = sorted(me)
    for idx, (y, m) in enumerate(by_ym):
        v = me[(y, m)]
        ann.setdefault(y, []).append((prev, v))
        prev = v
    ann_ret = {}
    for y, pairs in ann.items():
        acc = 1.0
        for a, b in pairs:
            acc *= b / a
        ann_ret[y] = acc - 1.0

    avg_invested = _mean([iv / v for iv, v in zip(inv, vals) if v > 0])

    return {
        "start_nav": vals[0], "end_nav": vals[-1],
        "start_date": str(dates[0]), "end_date": str(dates[-1]),
        "total_return": total, "cagr": cagr, "vol": vol,
        "sharpe0": sharpe0, "sharpe_rf": sharpe_rf, "sortino": sortino,
        "calmar": cagr / maxdd if maxdd > 0 else float("nan"),
        "maxdd_daily": maxdd, "maxdd_month_end": me_dd,
        "avg_invested": avg_invested, "n_days": n,
        "rf_missing": rf_missing,
        "annual": ann_ret,
    }


def sharpe_grid(days, rf=None):
    """Phase 2A Issue A: candidate daily-Sharpe conventions, computed from
    the full in-backtest daily equity series, to reconcile our stats against
    LEAN's platform Sharpe ratio. Logs a compact grid instead of exporting
    the daily CSV (free-plan backtests cannot write the Object Store)."""
    out = {}
    if len(days) < 3:
        return out
    dates = [d for d, _, _ in days]
    vals = [v for _, v, _ in days]
    rets = [vals[i] / vals[i - 1] - 1.0 for i in range(1, len(vals))]
    n = len(rets)
    span = (dates[-1] - dates[0]).days + 1
    wd = sum(1 for d in dates if d.weekday() < 5)
    out["n"] = n
    out["span"] = span
    out["wd"] = wd
    out["flat"] = sum(1 for r in rets if r == 0.0)

    def stat(xs):
        m = sum(xs) / len(xs)
        s = sum((x - m) ** 2 for x in xs)
        return m, (s / (len(xs) - 1)) ** 0.5, (s / len(xs)) ** 0.5

    SQ252, SQ365 = 252.0 ** 0.5, 365.0 ** 0.5
    m, s_s, s_p = stat(rets)
    out["mean"] = round(m, 8)
    out["sd_s"] = round(s_s, 8)
    out["sd_p"] = round(s_p, 8)
    out["s252_s"] = round(m / s_s * SQ252, 4)
    out["s252_p"] = round(m / s_p * SQ252, 4)
    out["s365_s"] = round(m / s_s * SQ365, 4)
    # Excess-over-rf series, same forward-fill convention as compute_stats.
    if rf is not None:
        ex = []
        rf_sum = 0.0
        for i in range(1, len(vals)):
            d = dates[i]
            rf_d = rf.get(d)
            if rf_d is None:
                prior = [k for k in rf if k <= d]
                rf_d = rf[max(prior)] if prior else 0.0
            rf_sum += rf_d
            ex.append(rets[i - 1] - rf_d)
        me, se_s, se_p = stat(ex)
        out["mean_ex"] = round(me, 8)
        out["sdex_s"] = round(se_s, 8)
        out["rf_ann"] = round(rf_sum / n * 252.0, 4)
        out["e252_s"] = round(me / se_s * SQ252, 4)
        out["e252_p"] = round(me / se_p * SQ252, 4)
        # Calendar-day dilution hypothesis: LEAN's series behaves as if
        # non-trading days contribute 0 return (and rf excess 0), diluting
        # the mean by f=n/span and the sd by sqrt(f), i.e. Sharpe scales
        # by sqrt(f). Reproduce both the diluted series directly and the
        # shortcut scale, for weekday span and calendar span.
        for tag, den in [("cal", span), ("wd", wd)]:
            f = n / den
            m2 = me * f
            ss0 = sum((x - me) ** 2 for x in ex)
            var_s = (ss0 + n * (me - m2) ** 2 + (den - n) * m2 ** 2) / (den - 1)
            out["dil_" + tag] = round(m2 / var_s ** 0.5 * SQ252, 4)
            out["dscale_" + tag] = round(me / se_s * SQ252 * f ** 0.5, 4)
    # Non-flat-days-only variant (drop exact zeros, keep 252 annualization).
    nf = [r for r in rets if r != 0.0]
    if len(nf) > 2:
        mn, sn, _ = stat(nf)
        out["nf252_s"] = round(mn / sn * SQ252, 4)
        out["nf_mean"] = round(mn, 8)
    return out


def to_csv(days, rf=None):
    lines = ["date,equity,invested_value,daily_return,rf_daily"]
    for i in range(len(days)):
        d, v, iv = days[i]
        r = ""
        if i > 0:
            r = "%.10f" % (v / days[i - 1][1] - 1.0)
        f = ""
        if rf is not None:
            prior = [k for k in rf if k <= d]
            f = "%.10f" % rf[max(prior)] if prior else "0"
        lines.append("%s,%.2f,%.2f,%s,%s" % (d, v, iv, r, f))
    return "\n".join(lines)
