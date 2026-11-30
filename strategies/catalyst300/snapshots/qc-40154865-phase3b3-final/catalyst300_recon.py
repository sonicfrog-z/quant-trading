"""Phase 1C reconciliation (VALIDATION ONLY - contains no trading logic).

Official Dual Momentum Systems Catalyst 300 data, used exclusively as
validation targets:
- 41 in-sample monthly allocations 2023-03..2026-07 (percent, rounded).
- 9 official in-sample monthly returns 2025-11..2026-07.
Out-of-sample months (2026-08 onward) are excluded entirely. Trading
decisions in the algorithm derive solely from signals; nothing here
feeds the state machines or orders.
"""

__version__ = "1.0.0"

OFFICIAL_ALLOC = {
    202303: {"XLE": 100.0},
    202304: {"XLE": 100.0},
    202305: {"XLE": 50.0, "TQQQ": 50.0},
    202306: {"XLE": 50.0, "TQQQ": 50.0},
    202307: {"XLE": 50.0, "TQQQ": 50.0},
    202308: {"XLE": 100.0},
    202309: {"XLE": 100.0},
    202310: {"XLE": 100.0},
    202311: {"DBMF": 33.3, "PDBC": 33.3, "SGOL": 33.3},
    202312: {"XLE": 50.0, "TQQQ": 50.0},
    202401: {"XLE": 50.0, "TQQQ": 50.0},
    202402: {"XLE": 50.0, "TQQQ": 50.0},
    202403: {"XLE": 100.0},
    202404: {"XLE": 100.0},
    202405: {"XLE": 100.0},
    202406: {"XLE": 50.0, "QQQ": 50.0},
    202407: {"XLE": 48.1, "QQQ": 51.9},
    202408: {"XLE": 49.1, "QQQ": 50.9},
    202409: {"XLE": 48.3, "QQQ": 51.7},
    202410: {"XLE": 46.8, "QQQ": 53.2},
    202411: {"XLE": 100.0},
    202412: {"XLE": 100.0},
    202501: {"XLE": 100.0},
    202502: {"XLE": 100.0},
    202503: {"XLE": 100.0},
    202504: {"DBMF": 33.3, "PDBC": 33.3, "SGOL": 33.3},
    202505: {"CAOS": 50.0, "DBMF": 16.7, "PDBC": 16.7, "SGOL": 16.7},
    202506: {"XLE": 50.0, "TQQQ": 50.0},
    202507: {"XLE": 50.0, "TQQQ": 50.0},
    202508: {"XLE": 100.0},
    202509: {"XLE": 100.0},
    202510: {"XLE": 100.0},
    202511: {"XLE": 50.0, "QQQ": 50.0},
    202512: {"XLE": 51.0, "QQQ": 49.0},
    202601: {"XLE": 51.1, "QQQ": 48.9},
    202602: {"XLE": 100.0},
    202603: {"XLE": 100.0},
    202604: {"DBMF": 33.3, "PDBC": 33.3, "SGOL": 33.3},
    202605: {"XLE": 100.0},
    202606: {"XLE": 100.0},
    202607: {"XLE": 50.0, "QQQ": 50.0},
}

OFFICIAL_RET = {
    202511: 0.52, 202512: -0.48, 202601: 7.85, 202602: 9.52,
    202603: 10.26, 202604: 2.20, 202605: -5.70, 202606: -4.98,
    202607: 2.76,
}


def shift_ym(ym, k):
    y, m = divmod(ym, 100)
    m -= k
    while m <= 0:
        m += 12
        y -= 1
    return y * 100 + m


def classify(ours, official):
    """Classify one holding month. ours: ticker->fraction (targets)."""
    o = {k for k, v in official.items() if v > 0}
    u = {k for k, v in ours.items() if v > 0}
    if o == u:
        return "MATCH"
    o_tech, u_tech = o & {"QQQ", "TQQQ"}, u & {"QQQ", "TQQQ"}
    if (o - {"QQQ", "TQQQ"}) == (u - {"QQQ", "TQQQ"}) \
            and o_tech and u_tech and o_tech != u_tech:
        return "LEVERAGE_STATE_MISMATCH"
    return "SIGNAL_MISMATCH"


class Recon:
    """Daily capture of per-asset holdings -> month-end weights and NAV."""

    def __init__(self):
        self._days = []

    def capture(self, algo):
        if not algo._daily:
            return
        d = algo._daily[-1][0]
        if self._days and self._days[-1][0] == d:
            return
        vals = {t: algo.portfolio[s.symbol].holdings_value
                for t, s in algo._securities.items()}
        px = {t: algo.securities[s.symbol].close
              for t, s in algo._securities.items()}
        self._days.append((d, algo._daily[-1][1], vals, px))

    def month_ends(self):
        """{ym: (nav, invested-normalized weights)} at each month's last day."""
        out = {}
        for d, nav, vals, _px in self._days:
            tot = sum(vals.values())
            w = ({t: v / tot for t, v in vals.items()} if tot > 0 else {})
            out[d.year * 100 + d.month] = (nav, w)
        return out

    def _p1d(self, algo):
        """Phase 1D validation block: Model A (DMS reference,
        month-end-to-month-end at official weights, total-return
        adjusted closes) vs Model B (tradable LEAN month-end NAVs),
        plus the April 2026 execution bridge from actual records."""
        last = {}
        by_date = {}
        for d, nav, vals, px in self._days:
            last[d.year * 100 + d.month] = (nav, px)
            by_date[d.strftime("%Y%m%d")] = (nav, px, vals)
        ea = eb = 0.0
        ca = cb = co = 1.0
        n = 0
        for ym in sorted(OFFICIAL_RET):
            s_ym = shift_ym(ym, 1)
            if s_ym not in last or ym not in last:
                continue
            pnav, spx = last[s_ym]
            enav, epx = last[ym]
            alloc = OFFICIAL_ALLOC[ym]
            ra = sum(w / 100.0 * (epx[t] / spx[t] - 1.0)
                     for t, w in alloc.items()
                     if spx.get(t, 0) > 0 and epx.get(t, 0) > 0)
            rb = enav / pnav - 1.0
            da = ra * 100.0 - OFFICIAL_RET[ym]
            db = rb * 100.0 - OFFICIAL_RET[ym]
            ea += abs(da)
            eb += abs(db)
            ca *= 1.0 + ra
            cb *= 1.0 + rb
            co *= 1.0 + OFFICIAL_RET[ym] / 100.0
            n += 1
            algo.log(f"CAT300_P1D_M ym={ym} off={OFFICIAL_RET[ym]:.2f} "
                     f"mA={ra * 100:+.2f} mB={rb * 100:+.2f} "
                     f"eA={da:+.2f} eB={db:+.2f}")
        if n:
            algo.log(f"CAT300_P1D_MSUM n={n} maeA={ea / n:.2f} "
                     f"maeB={eb / n:.2f}")
            algo.log(f"CAT300_P1D_CSUM offC={(co - 1) * 100:+.2f} "
                     f"mAC={(ca - 1) * 100:+.2f} mBC={(cb - 1) * 100:+.2f}")
        # April 2026 bridge: XLE held through the Apr 1 close, basket after.
        n3, p3, v3 = by_date["20260331"]
        n1, p1, v1 = by_date["20260401"]
        n0, p0, v0 = by_date["20260430"]
        bask = ("DBMF", "PDBC", "SGOL")
        exp3 = sum(v3.values()) / n3
        exp1 = sum(v1.values()) / n1
        rx1 = p1["XLE"] / p3["XLE"] - 1.0
        rb1 = sum(p1[t] / p3[t] - 1.0 for t in bask) / 3.0
        rest = sum(p0[t] / p1[t] - 1.0 for t in bask) / 3.0
        baskm = sum(p0[t] / p3[t] - 1.0 for t in bask) / 3.0
        xlem = p0["XLE"] / p3["XLE"] - 1.0
        w0331 = ",".join(f"{t}:{v3[t] / n3 * 100:.1f}" for t in sorted(v3)
                         if v3[t] > 0.01)
        w0401 = ",".join(f"{t}:{v1[t] / n1 * 100:.1f}" for t in sorted(v1)
                         if v1[t] > 0.01)
        algo.log(f"CAT300_P1D_APR nav0331={n3:.2f} nav0401={n1:.2f} "
                 f"nav0430={n0:.2f} exp0331={exp3:.4f} exp0401={exp1:.4f}")
        algo.log(f"CAT300_P1D_APR w0331={w0331} w0401={w0401}")
        for tag, pp in (("0331", p3), ("0401", p1), ("0430", p0)):
            algo.log("CAT300_P1D_PX d=2026" + tag + " " + " ".join(
                f"{t}={pp[t]:.4f}" for t in ("XLE", "QQQ") + bask))
        algo.log(f"CAT300_P1D_APR xle_d1={rx1 * 100:+.3f} "
                 f"bask_d1={rb1 * 100:+.3f} bask_rest={rest * 100:+.2f} "
                 f"bask_m={baskm * 100:+.2f} xle_m={xlem * 100:+.2f}")
        timing = (rb1 - rx1) * exp3
        modelb = n0 / n3 - 1.0
        algo.log(f"CAT300_P1D_APR timing={timing * 100:+.2f} "
                 f"modelB={modelb * 100:+.2f} modelA={baskm * 100:+.2f} "
                 f"modelA95={baskm * 95:.2f} off=2.20")
        rets = []
        prev = None
        for d, nav, _v, _p in self._days:
            if prev:
                rets.append(nav / prev - 1.0)
            prev = nav
        if len(rets) > 2:
            mu = sum(rets) / len(rets)
            sd = (sum((r - mu) ** 2 for r in rets)
                  / (len(rets) - 1)) ** 0.5
            algo.log(f"CAT300_P1D_SH n={len(rets)} mu_bp={mu * 1e4:.2f} "
                     f"sd_bp={sd * 1e4:.2f} "
                     f"sharpe0_td={mu / sd * 252 ** 0.5:.3f}")

    def _p1e(self, algo):
        """Phase 1E: independent validation. Independent Model A is
        simulated from OUR engine's ledger targets and market prices
        only; the official DMS tables are read strictly after the model
        is computed (comparison stage only)."""
        targets = {}
        for r in algo._ledger_rows:
            eff = r.get("effective")
            if eff:
                targets[int(r["ym"])] = {t: float(v)
                                         for t, v in eff.items()}
        if 202302 not in targets:
            targets[202302] = {"XLE": 1.0}  # engine's initial decision
        days = sorted(self._days, key=lambda x: x[0])
        first_day, last_day = {}, {}
        for d, _n, _v, _p in days:
            k = d.year * 100 + d.month
            first_day.setdefault(k, d)
            last_day[k] = d
        spot = {d: (_n, _v) for d, _n, _v, _p in days}

        def sim(inv_frac):
            nav_at = {}
            sleeve = 0.0
            cash = 100000.0
            w = {}
            executed = {}
            n_tr = 0
            prev = None
            for d, _n, _v, px in days:
                if prev is not None and w:
                    sr = sum(w[t] * (px[t] / prev[t] - 1.0)
                             for t in w if prev.get(t, 0) > 0)
                    sleeve *= 1.0 + sr
                    if sr > -0.99:
                        for t in w:
                            if prev.get(t, 0) > 0:
                                w[t] = w[t] * (px[t] / prev[t]) / (1.0 + sr)
                k = d.year * 100 + d.month
                if last_day[k] == d and k in targets:
                    tgt = targets[k]
                    changed = (set(tgt) != set(executed)
                               or any(abs(tgt[t] - executed.get(t, 0.0))
                                      > 1e-9
                                      for t in set(tgt) | set(executed)))
                    tot = sleeve + cash
                    drift = 0.0
                    for t, tw in tgt.items():
                        cur = (w.get(t, 0.0) * sleeve / tot
                               if tot > 0 else 0.0)
                        drift = max(drift, abs(cur - tw))
                    if changed or drift > 0.10:
                        tot = sleeve + cash
                        sleeve = tot * inv_frac
                        cash = tot - sleeve
                        w = dict(tgt)
                        executed = dict(tgt)
                        n_tr += 1
                prev = px
                if last_day[k] == d:
                    nav_at[k] = sleeve + cash
            return nav_at, n_tr

        nav95, tr95 = sim(0.95)
        nav100, tr100 = sim(1.0)
        s95 = ",".join(f"{nav95[ym] / nav95[shift_ym(ym, 1)] - 1.0:.4f}"
                       for ym in sorted(OFFICIAL_RET))
        s100 = ",".join(f"{nav100[ym] / nav100[shift_ym(ym, 1)] - 1.0:.4f}"
                        for ym in sorted(OFFICIAL_RET))
        algo.log("CAT300_P1E_BLIND Independent Model A built from engine "
                 f"ledger targets + prices only: trades95={tr95} "
                 f"trades100={tr100}")
        algo.log(f"CAT300_P1E_BLIND mA95=[{s95}]")
        algo.log(f"CAT300_P1E_BLIND mA100=[{s100}]")
        # ---- comparison stage: official tables enter only here ----
        me = self.month_ends()

        def corr(a, b):
            n = len(a)
            ma_ = sum(a) / n
            mb_ = sum(b) / n
            cov = sum((x - ma_) * (y - mb_) for x, y in zip(a, b))
            va = sum((x - ma_) ** 2 for x in a) ** 0.5
            vb = sum((y - mb_) ** 2 for y in b) ** 0.5
            return cov / (va * vb) if va > 0 and vb > 0 else float("nan")

        ea = eb = 0.0
        ca = cb = co = 1.0
        ra_l, rb_l, ro_l = [], [], []
        max_a = max_b = 0.0
        for ym in sorted(OFFICIAL_RET):
            r100 = nav100[ym] / nav100[shift_ym(ym, 1)] - 1.0
            r95 = nav95[ym] / nav95[shift_ym(ym, 1)] - 1.0
            pnav = me.get(shift_ym(ym, 1), (0.0,))[0]
            enav = me.get(ym, (0.0,))[0]
            rb = enav / pnav - 1.0 if pnav > 0 else float("nan")
            off = OFFICIAL_RET[ym]
            da = (r100 - off / 100.0) * 100.0
            db = (rb - off / 100.0) * 100.0
            ea += abs(da)
            eb += abs(db)
            max_a = max(max_a, abs(da))
            max_b = max(max_b, abs(db))
            ca *= 1.0 + r100
            cb *= 1.0 + rb
            co *= 1.0 + off / 100.0
            ra_l.append(r100 * 100.0)
            ro_l.append(float(off))
            rb_l.append(rb * 100.0)
            algo.log(f"CAT300_P1E_M ym={ym} off={off:.2f} "
                     f"mA={r100 * 100:+.2f} mA95={r95 * 100:+.2f} "
                     f"mB={rb * 100:+.2f} eA={da:+.2f} eB={db:+.2f}")
        n = len(ra_l)
        algo.log(f"CAT300_P1E_MSUM n={n} maeA={ea / n:.2f} "
                 f"maeB={eb / n:.2f} maxA={max_a:.2f} maxB={max_b:.2f}")
        algo.log(f"CAT300_P1E_CSUM offC={(co - 1) * 100:+.2f} "
                 f"mAC={(ca - 1) * 100:+.2f} mBC={(cb - 1) * 100:+.2f}")
        algo.log(f"CAT300_P1E_CORR corr_off_mA={corr(ro_l, ra_l):.3f} "
                 f"corr_off_mB={corr(ro_l, rb_l):.3f}")
        # ---- three-level allocation audit ----
        n_l2 = n_drift = n_w1 = n_tot = 0
        df_mx = de_mx = df_sum = 0.0
        for ym in sorted(OFFICIAL_ALLOC):
            eff = targets.get(shift_ym(ym, 1), {"XLE": 1.0})
            off = OFFICIAL_ALLOC[ym]
            osum = sum(off.values())
            offn = {t: v / osum for t, v in off.items()}
            is_tgt = (set(offn) == set(eff) and all(
                abs(offn[t] - eff.get(t, 0.0)) <= 0.005 for t in offn))
            if is_tgt:
                n_l2 += 1
            else:
                n_drift += 1
            _nf, vf = spot[first_day[ym]]
            _ne, ve = spot[last_day[ym]]
            tf = sum(vf.values())
            te = sum(ve.values())
            wf = {t: vf[t] / tf for t in vf if vf[t] > 0 and tf > 0}
            we = {t: ve[t] / te for t in ve if ve[t] > 0 and te > 0}
            df = max([abs(wf.get(t, 0.0) - offn.get(t, 0.0))
                      for t in set(wf) | set(offn)] or [0.0])
            de = max([abs(we.get(t, 0.0) - offn.get(t, 0.0))
                      for t in set(we) | set(offn)] or [0.0])
            df_sum += df
            df_mx = max(df_mx, df)
            de_mx = max(de_mx, de)
            n_tot += 1
            if df <= 0.01:
                n_w1 += 1
            if (not is_tgt) or df > 0.01:
                f1 = ",".join(f"{t}:{wf[t] * 100:.1f}" for t in sorted(wf))
                f2 = ",".join(f"{t}:{we[t] * 100:.1f}" for t in sorted(we))
                f3 = ",".join(f"{t}:{offn[t] * 100:.1f}"
                              for t in sorted(offn))
                algo.log(f"CAT300_P1E_W ym={ym} off={f3} start={f1} "
                         f"end={f2} dF={df * 100:.1f} dE={de * 100:.1f}")
        algo.log(f"CAT300_P1E_AL n={n_tot} target_rows={n_l2} "
                 f"drift_rows={n_drift} within1pp_start={n_w1} "
                 f"maxdF={df_mx * 100:.1f} meandF={df_sum / n_tot * 100:.2f} "
                 f"maxdE={de_mx * 100:.1f}")

    def report(self, algo):
        # RQ3 Part 3 daily-basis diagnostics (param p3_daily=1); placed
        # before the mode guard so strategy AND qqq_bh runs emit it.
        if str(algo.get_parameter("p3_daily", "0")) == "1":
            self._p3_daily(algo)
        if algo._mode not in ("strategy", "base"):
            return
        if algo.get_parameter("recon_p1e", 0):
            self._p1e(algo)
            return
        if algo.get_parameter("recon_p1d", 0):
            self._p1d(algo)
        me = self.month_ends()
        rows, n_match, n_lev, n_sig = [], 0, 0, 0
        for ym in sorted(OFFICIAL_ALLOC):
            sig = shift_ym(ym, 1)
            row = next((r for r in algo._ledger_rows if r["ym"] == sig), None)
            eff = dict(row["effective"]) if row else {"XLE": 1.0}
            cls = classify(eff, OFFICIAL_ALLOC[ym])
            if cls == "MATCH":
                n_match += 1
            elif cls == "LEVERAGE_STATE_MISMATCH":
                n_lev += 1
            else:
                n_sig += 1
            nav, w = me.get(ym, (0.0, {}))
            rows.append((ym, cls, eff, nav, w))
        algo.log(f"CAT300_RECON_SUMMARY months={len(rows)} match={n_match} "
                 f"lev_mismatch={n_lev} sig_mismatch={n_sig}")
        for ym, cls, eff, nav, w in rows:
            if cls == "MATCH":
                continue
            off = ",".join(f"{k}:{v:.1f}" for k, v in
                           sorted(OFFICIAL_ALLOC[ym].items()))
            ours = ",".join(f"{k}:{v * 100:.1f}" for k, v in
                            sorted(eff.items()))
            algo.log(f"CAT300_RECON_DIFF ym={ym} cls={cls} "
                     f"official={off} target={ours}")
        # Deliverable A compact table (targets, leverage state, actual w).
        # recon_rows=0 drops the per-month rows to free log budget for
        # end-of-run diagnostics (Sharpe grid / bounds); summary is kept.
        rows_on = str(algo.get_parameter("recon_rows", "1")) == "1"
        for ym, cls, eff, nav, w in rows:
            if not rows_on:
                continue
            t = ",".join(f"{k}:{v * 100:.0f}" for k, v in sorted(eff.items()))
            wa = ",".join(f"{k}:{v * 100:.0f}" for k, v in sorted(w.items()))
            algo.log(f"CAT300_RECON_A ym={ym} cls={cls} tgt={t} act={wa} "
                     f"nav={nav:.0f}")
        # Official 9-month return comparison (Layer 2, tradable backtest).
        errs = []
        for ym in sorted(OFFICIAL_RET):
            prev = me.get(shift_ym(ym, 1))
            cur = me.get(ym)
            if prev is None or cur is None or prev[0] <= 0:
                continue
            r = (cur[0] / prev[0] - 1.0) * 100.0
            err = r - OFFICIAL_RET[ym]
            errs.append(err)
            if rows_on:
                algo.log(f"CAT300_RECON_RET ym={ym} official={OFFICIAL_RET[ym]:.2f} "
                         f"lean={r:.2f} err={err:+.2f}")
        if errs:
            mae = sum(abs(e) for e in errs) / len(errs)
            algo.log(f"CAT300_RECON_RET_SUM n={len(errs)} mae={mae:.2f} "
                     f"maxabs={max(abs(e) for e in errs):.2f}")
        live = [e for e in algo._sl_events
                if e["start"] >= 202303]
        algo.log("CAT300_RECON_EPISODES " + "; ".join(
            f"{e['start']}..{e['end']} m={e['months']} "
            f"reason={e['reason'] or 'open'}" for e in live))

    def _p3_daily(self, algo):
        """RQ3 Part 3 daily-basis diagnostics (param p3_daily=1).
        Drawdown episodes with dates/durations, worst rolling 12-month
        return (daily and month-end bases), worst daily returns.
        Read-only on algo._daily; no trading impact."""
        days = list(getattr(algo, "_daily", []))
        if len(days) < 3:
            return
        dates = [d for d, _, _ in days]
        vals = [v for _, v, _ in days]
        n = len(vals)
        # drawdown episodes (depth > 0.5%): peak -> trough -> recovery
        eps = []
        pk_i, pk_v = 0, vals[0]
        tr_i, tr_v = 0, vals[0]
        for i in range(1, n):
            v = vals[i]
            if v >= pk_v:
                if pk_v > 0 and 1.0 - tr_v / pk_v > 0.005:
                    eps.append((1.0 - tr_v / pk_v, dates[pk_i],
                                dates[tr_i], dates[i],
                                (dates[tr_i] - dates[pk_i]).days,
                                (dates[i] - dates[pk_i]).days))
                pk_i, pk_v, tr_i, tr_v = i, v, i, v
            elif v < tr_v:
                tr_i, tr_v = i, v
        open_dd = 1.0 - tr_v / pk_v if pk_v > 0 else 0.0
        if open_dd > 0.005:
            eps.append((open_dd, dates[pk_i], dates[tr_i], None,
                        (dates[tr_i] - dates[pk_i]).days,
                        (dates[-1] - dates[pk_i]).days))
        eps.sort(key=lambda e: -e[0])
        for j, e in enumerate(eps[:3]):
            algo.log("P3_DD_EP %d depth=%.4f peak=%s trough=%s rec=%s "
                     "pk2tr=%dd pk2rec=%dd"
                     % (j, e[0], e[1], e[2], e[3] or "OPEN", e[4], e[5]))
        # worst rolling 12m: daily (252-obs) and month-end bases
        w12d = min(vals[i + 252] / vals[i] - 1.0
                   for i in range(n - 252)) if n > 252 else float("nan")
        me = {}
        for d, v in zip(dates, vals):
            me[(d.year, d.month)] = v
        mk = sorted(me)
        w12m = min(me[mk[i]] / me[mk[i - 12]] - 1.0
                   for i in range(12, len(mk))) if len(mk) > 12 \
            else float("nan")
        # worst daily returns (5 most negative) with dates
        rets = [(vals[i] / vals[i - 1] - 1.0, dates[i])
                for i in range(1, n)]
        worst = sorted(rets, key=lambda x: x[0])[:5]
        algo.log("P3_W12 daily252=%.4f monthend=%.4f" % (w12d, w12m))
        algo.log("P3_TAILS " + "; ".join("%s %+.4f" % (d, r)
                                         for r, d in worst))
        algo.log("P3_DAILY_DONE rows=%d episodes=%d" % (n, len(eps)))
