# probe_p6r1.py - R1-E: alternative daily-data architectures (history-based).
#   A = Raw Minute subscription + explicit ADJUSTED daily history requests
#   B = Raw Minute subscription + explicit SCALED_RAW daily history requests
#   signal-only = independent Daily ADJUSTED subscription (IWB)
# Window 2024-06-03..2024-07-05 covers: NVDA 10:1 split (2024-06-10), QQQ dividend
# (ex ~2024-06-24), month-end 2024-06-28, early close 2024-07-03 (13:00).
# Demonstrations: completed-daily-only, no look-ahead, exactly-once delivery,
# execution-vs-adjusted independence, raw price/quantity behavior, adjustment
# basis consistency (returns/ATH/drawdown per mode), fill-forward zero-volume.

from AlgorithmImports import *

from probe_common import assert_log, ensure_window, tstamp, sym_name, model_name

# v2: log only on these dates so the full tail (dividend basis, month-end, END)
# persists under the B-MICRO log cap. v1 (4b7b3b67) banked daily lines 06-03..06-17.
_P6R1_GATE = {datetime(2024, 6, 3).date(), datetime(2024, 6, 10).date(),
              datetime(2024, 6, 11).date(), datetime(2024, 6, 25).date(),
              datetime(2024, 6, 28).date(), datetime(2024, 7, 3).date(),
              datetime(2024, 7, 5).date()}


def setup(algo):
    ensure_window(algo, 2024, 6, 3, 2024, 7, 5)
    assert_log(algo, "P6R1", "E1 pre-open (08:00) daily history returns only COMPLETED sessions (last bar = previous session); post-close request includes today exactly once.")
    assert_log(algo, "P6R1", "E2 market fills on RAW minute subscription equal RAW prices; ADJUSTED/SCALED_RAW series are independent of execution prices.")
    assert_log(algo, "P6R1", "E3 RAW shows split/dividend gaps and raw volumes; ADJUSTED and SCALED_RAW are gapless in returns; do NOT assume ScaledRaw == frozen Adjusted.")
    assert_log(algo, "P6R1", "E4 signal-only daily ADJUSTED subscription delivers each session exactly once.")
    algo._q = algo.add_equity("QQQ", Resolution.MINUTE,
                              data_normalization_mode=DataNormalizationMode.RAW)
    algo._n = algo.add_equity("NVDA", Resolution.MINUTE,
                              data_normalization_mode=DataNormalizationMode.RAW)
    algo._iwb = algo.add_equity("IWB", Resolution.DAILY)
    for tag, sec in [("QQQ", algo._q), ("NVDA", algo._n), ("IWB", algo._iwb)]:
        for cfg in sec.subscriptions:
            algo.log("PROBE P6R1_CFG %s res=%s norm=%s fill_fwd=%s" % (
                tag, cfg.resolution, cfg.data_normalization_mode, cfg.fill_data_forward))
    algo._p6r1_daily_seen = {}       # IWB date -> count
    algo._p6r1_divs = []
    algo._p6r1_fills = []
    algo._p6r1_nvol = 0
    algo._data_hooks.append(_data_hook(algo))
    algo._order_hooks.append(_order_hook(algo))
    algo._end_hooks.append(lambda: on_end_report(algo))
    algo.schedule.on(algo.date_rules.every_day(algo._q.symbol),
                     algo.time_rules.at(8, 0), _pre_open(algo))
    algo.schedule.on(algo.date_rules.every_day(algo._q.symbol),
                     algo.time_rules.at(16, 5), _post_close(algo, 16, 5))
    # execution probes: split day + dividend ex-date candidates
    algo.schedule.on(algo.date_rules.on("2024-06-10"), algo.time_rules.at(9, 35),
                     _buy(algo, algo._n, 1, "SPLITDAY"))
    algo.schedule.on(algo.date_rules.on("2024-06-24"), algo.time_rules.at(9, 35),
                     _buy(algo, algo._q, 1, "DIVDAY"))


def _pre_open(algo):
    def handler():
        if algo.time.date() not in _P6R1_GATE:
            return
        for sym, tag in [(algo._q.symbol, "QQQ"), (algo._n.symbol, "NVDA")]:
            df_a = algo.history(sym, 5, Resolution.DAILY,
                                data_normalization_mode=DataNormalizationMode.ADJUSTED)
            df_s = algo.history(sym, 5, Resolution.DAILY,
                                data_normalization_mode=DataNormalizationMode.SCALED_RAW)
            last_a_t = df_a.index.get_level_values("time").max() if len(df_a) else None
            last_s_t = df_s.index.get_level_values("time").max() if len(df_s) else None
            if last_a_t is None:
                algo.log("PROBE P6R1_HIST_PRE %s EMPTY" % tag)
                continue
            ca = float(df_a.loc[df_a.index.get_level_values("time") == last_a_t, "close"].iloc[0])
            cs = float(df_s.loc[df_s.index.get_level_values("time") == last_s_t, "close"].iloc[0])
            algo.log("PROBE P6R1_HIST_PRE %s t=%s last_adj_t=%s adj_close=%.6f last_scaled_t=%s scaled_close=%.6f today=%s lookahead=%s" % (
                tag, tstamp(algo), str(last_a_t), ca, str(last_s_t), cs,
                algo.time.date(), bool(last_a_t.date() >= algo.time.date())))
    return handler


def _post_close(algo, h, m):
    def handler():
        if algo.time.date() < datetime(2024, 6, 3).date():
            return
        for sym, tag in [(algo._q.symbol, "QQQ"), (algo._n.symbol, "NVDA")]:
            df_a = algo.history(sym, 60, Resolution.DAILY,
                                data_normalization_mode=DataNormalizationMode.ADJUSTED)
            df_r = algo.history(sym, 60, Resolution.DAILY,
                                data_normalization_mode=DataNormalizationMode.RAW)
            df_s = algo.history(sym, 60, Resolution.DAILY,
                                data_normalization_mode=DataNormalizationMode.SCALED_RAW)
            today = algo.time.date()
            n_today = 0
            for t in df_a.index.get_level_values("time"):
                if t.date() == today:
                    n_today += 1
            if algo.time.date() not in _P6R1_GATE:
                continue
            algo.log("PROBE P6R1_HIST_POST %s t=%s today_bars=%d exactly_once=%s n_rows=%d" % (
                tag, tstamp(algo), n_today, n_today <= 1, len(df_a)))
            if algo.time.date() == datetime(2024, 6, 28).date():
                _month_end(algo, tag, df_a, df_r, df_s)
            if algo.time.date() == datetime(2024, 6, 25).date() and tag == "QQQ":
                _basis_rows(algo, tag, df_a, df_r, df_s, ["2024-06-21", "2024-06-24", "2024-06-25"])
            if algo.time.date() == datetime(2024, 6, 11).date() and tag == "NVDA":
                _basis_rows(algo, tag, df_a, df_r, df_s, ["2024-06-06", "2024-06-07", "2024-06-10", "2024-06-11"])
    return handler


def _month_end(algo, tag, df_a, df_r, df_s):
    # returns within the window (adjacent closes) per mode; ATH and max drawdown
    closes = {}
    for name, df in [("adj", df_a), ("raw", df_r), ("scaled", df_s)]:
        times = df.index.get_level_values("time")
        closes[name] = df.assign(t=times).set_index("t")["close"].astype(float)
    for name, s in closes.items():
        s = s.sort_index()
        rets = s.pct_change().dropna()
        biggest_gap = rets.abs().max()
        peak = s.cummax()
        dd = (s / peak - 1.0).min()
        ath = s.max()
        algo.log("PROBE P6R1_MONTHEND %s mode=%s month_end_close=%.6f ath=%.6f maxdd=%.6f worst_daily_ret=%.6f n=%d" % (
            tag, name, s.iloc[-1], ath, dd, rets.min(), len(s)))


def _basis_rows(algo, tag, df_a, df_r, df_s, dates):
    for d in dates:
        target = datetime.strptime(d, "%Y-%m-%d")
        vals = []
        for name, df in [("adj", df_a), ("raw", df_r), ("scaled", df_s)]:
            times = df.index.get_level_values("time")
            mask = [t.date() == target.date() for t in times]
            if any(mask):
                c = float(df["close"][mask].iloc[0])
                vals.append("%s=%.6f" % (name, c))
            else:
                vals.append("%s=NA" % name)
        if "raw=NA" in [v for v in vals]:
            algo.log("PROBE P6R1_BASIS %s %s %s (raw missing)" % (tag, d, ";".join(vals)))
            continue
        raw = float([v for v in vals if v.startswith("raw=")][0][4:])
        adj = float([v for v in vals if v.startswith("adj=")][0][4:])
        sc = float([v for v in vals if v.startswith("scaled=")][0][7:])
        algo.log("PROBE P6R1_BASIS %s %s %s adj/raw=%.6f scaled/raw=%.6f" % (
            tag, d, ";".join(vals), adj / raw, sc / raw))


def _buy(algo, sec, qty, tag):
    def handler():
        t = algo.market_order(sec.symbol, qty, tag="P6R1_" + tag)
        algo.log("PROBE P6R1_BUY_SUB %s oid=%d" % (tag, t.order_id))
    return handler


def _data_hook(algo):
    def hook(data: Slice):
        for div in data.dividends.values():
            algo._p6r1_divs.append((sym_name(div.symbol), div.time.date(), div.distribution))
            algo.log("PROBE P6R1_DIV_EVENT %s %s per_share=%.6f" % (
                sym_name(div.symbol), div.time.date(), div.distribution))
        for kvp in data.bars:
            bar = kvp.value
            name = sym_name(kvp.key)
            if name == "IWB" and bar.volume > 0:
                d = bar.end_time.date()
                algo._p6r1_daily_seen[d] = algo._p6r1_daily_seen.get(d, 0) + 1
            if name in ("QQQ", "NVDA") and bar.volume == 0:
                algo._p6r1_nvol += 1
                if algo._p6r1_nvol <= 5:
                    algo.log("PROBE P6R1_FFWARN %s zero_volume_bar end=%s close=%.6f" % (
                        name, bar.end_time.isoformat(), bar.close))
            # split-day raw behavior snapshot
            if name == "NVDA" and bar.end_time.hour == 16 and bar.volume > 0 and \
                    bar.end_time.date() in (datetime(2024, 6, 7).date(),
                                            datetime(2024, 6, 10).date()):
                algo.log("PROBE P6R1_SPLIT_RAW %s close=%.6f volume=%d" % (
                    bar.end_time.date(), bar.close, bar.volume))
    return hook


def _order_hook(algo):
    def hook(order_event: OrderEvent):
        if order_event.status != OrderStatus.FILLED:
            return
        algo._p6r1_fills.append((sym_name(order_event.symbol),
                                 order_event.fill_price))
        algo.log("PROBE P6R1_FILL %s qty=%d px=%.6f" % (
            sym_name(order_event.symbol), order_event.fill_quantity,
            order_event.fill_price))
    return hook


def on_end_report(algo):
    bad = [d for d, n in algo._p6r1_daily_seen.items() if n != 1]
    algo.log("PROBE P6R1_END daily_days=%d not_once=%s zero_vol_bars=%d divs=%s fills=%s" % (
        len(algo._p6r1_daily_seen), bad[:5], algo._p6r1_nvol,
        [(s, str(d), round(x, 6)) for s, d, x in algo._p6r1_divs],
        [(s, round(p, 6)) for s, p in algo._p6r1_fills]))
