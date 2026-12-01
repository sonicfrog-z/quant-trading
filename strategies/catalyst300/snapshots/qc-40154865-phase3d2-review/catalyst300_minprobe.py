"""Phase 3C prerequisite 1: RAW-minute mechanism probe (review-directed).

Verifies, for the tradable universe, with MINUTE RAW subscriptions +
DAILY ADJUSTED subscriptions coexisting:
  1. daily-bar delivery exactly-once per session (dual-subscribe swallow
     check across all 9 tickers),
  2. actual RAW minute TradeBar delivery coverage,
  3. Security.Price freshness at T-5/T-2 before close (and 12:55/12:58
     for the 2024-07-03 early close),
  4. the exact G4-B failed history signature vs variants, on a
     minute-subscribed symbol.

Window 2024-06-03..2024-07-05 (P6R1's window: covers a split/dividend
cluster, month-end, and the early close). Never trades; no frozen
engine involvement (main.py returns before super().initialize()).
"""
from AlgorithmImports import *
from datetime import datetime

_TICKS = ("IWB", "QQQ", "BIL", "XLE", "TQQQ",
          "SGOL", "PDBC", "DBMF", "CAOS")
_FRESH_TICKS = ("QQQ", "IWB", "XLE", "TQQQ", "CAOS")
_LOG_DATES = ("2024-06-10", "2024-06-24", "2024-07-03")


class MinProbe:
    """Own subscriptions/handlers; report at on_end via main.py."""

    def __init__(self, a, minute_only=False):
        self._a = a
        self._mo = minute_only
        self._msec = {}
        self._d = {}
        self._m = {}
        self._mvol0 = {}
        self._mlast = {}
        self._fseen = set()
        self._fstat = {}
        a.set_start_date(2024, 6, 3)
        a.set_end_date(2024, 7, 5)
        a.set_cash(100000)
        for t in _TICKS:
            if not minute_only:
                a.add_equity(t, Resolution.DAILY,
                             data_normalization_mode=DataNormalizationMode.ADJUSTED)
            self._msec[t] = a.add_equity(
                t, Resolution.MINUTE,
                data_normalization_mode=DataNormalizationMode.RAW)
        for tm, mm, tg in ((15, 40, "T5"), (15, 58, "T2"),
                           (12, 55, "E5"), (12, 58, "E2")):
            a.schedule.on(a.date_rules.every_day("QQQ"),
                          a.time_rules.at(tm, mm), lambda g=tg: self._fresh(g))
        a.log(f"MINP_BEGIN n={len(_TICKS)} minute=RAW "
              f"daily={'none' if minute_only else 'ADJUSTED'}")

    def on_data(self, data):
        for t, sec in self._msec.items():
            if not data.contains_key(sec.symbol):
                continue
            bar = data[sec.symbol]
            if bar is None:
                continue
            d = bar.end_time.date()
            if (bar.end_time - bar.time).total_seconds() >= 3600:
                dd = self._d.setdefault(t, {})
                dd[d] = dd.get(d, 0) + 1
            else:
                md = self._m.setdefault(t, {})
                md[d] = md.get(d, 0) + 1
                if bar.volume <= 0:
                    z = self._mvol0.setdefault(t, {})
                    z[d] = z.get(d, 0) + 1
                self._mlast[t] = bar.end_time

    def _age(self, t, now):
        last = self._mlast.get(t)
        return (now - last).total_seconds() / 60.0 if last else -1.0

    def _fresh(self, tag):
        now = self._a.time
        key = f"{tag}:{now.date().isoformat()}"
        if tag not in self._fseen or now.date().isoformat() in _LOG_DATES:
            self._fseen.add(tag)
            parts = [f"{t}:{self._msec[t].price:.4f}@{self._age(t, now):.0f}m"
                     for t in _FRESH_TICKS]
            self._a.log(f"MINP_FRESH {key} " + " ".join(parts))
        for t in _TICKS:
            age = self._age(t, now)
            st = self._fstat.setdefault(tag, [0, 0])
            if 0.0 <= age <= 6.0:
                st[0] += 1
            else:
                st[1] += 1

    def report(self):
        a = self._a
        days = list(Time.each_tradeable_day(
            self._msec["QQQ"], datetime(2024, 6, 3), datetime(2024, 7, 5)))
        exp = len(days)
        a.log(f"MINP_REPORT sessions={exp}")
        ok = True
        for t in _TICKS:
            md = self._m.get(t, {})
            tot = sum(md.values())
            zv = sum(self._mvol0.get(t, {}).values())
            lo = min(md) if md else 0
            hi = max(md) if md else 0
            a.log(f"MINP_MINUTE {t} days={len(md)} bars={tot} vol0={zv} "
                  f"range={lo}-{hi}")
            ok = ok and len(md) == exp
            if self._mo:
                n = len(list(a.history[TradeBar](
                    self._msec[t].symbol, datetime(2024, 6, 3),
                    datetime(2024, 7, 5), Resolution.DAILY)))
                a.log(f"MINP_DAILYH {t} hist={n} exp={exp}")
                ok = ok and n == exp
            else:
                d = self._d.get(t, {})
                not_once = sorted(k for k, v in d.items() if v != 1)
                miss = [x.date().isoformat() for x in days if x.date() not in d]
                a.log(f"MINP_DAILY {t} got={len(d)} exp={exp} "
                      f"not_once={len(not_once)} miss={miss[:4]}")
                ok = ok and len(d) == exp and not not_once and md
        for tag in ("T5", "T2", "E5", "E2"):
            st = self._fstat.get(tag)
            if st:
                a.log(f"MINP_FRESHSTAT {tag} fresh={st[0]} stale={st[1]}")
        q = self._msec["QQQ"].symbol
        s = datetime(2024, 6, 10, 9, 30)
        e = datetime(2024, 6, 10, 16, 0)
        n1 = len(list(a.history[TradeBar](
            q, s, e, Resolution.MINUTE, fill_forward=None,
            data_normalization_mode=DataNormalizationMode.RAW)))
        n2 = len(list(a.history[TradeBar](q, s, e, Resolution.MINUTE)))
        n3 = len(list(a.history[TradeBar](
            q, s, e, Resolution.MINUTE,
            data_normalization_mode=DataNormalizationMode.RAW)))
        nd = len(list(a.history[TradeBar](
            q, s, e, Resolution.DAILY,
            data_normalization_mode=DataNormalizationMode.RAW)))
        na = len(list(a.history[TradeBar](
            q, datetime(2024, 6, 3), datetime(2024, 7, 5),
            Resolution.DAILY)))
        a.log(f"MINP_HIST qqq 0610 min_raw_ff={n1} min_def={n2} "
              f"min_raw={n3} day_raw={nd} day_adj_win={na}")
        a.log(f"MINP_END ok={ok}")
