# ===== RQ3BP-FINAL stress diagnostics (research code, temporarily appended) =====
# Directive sections 5-6: reserve_pct x slippage stress instrumentation.
# Not part of the frozen source. Revert = delete this block (backup:
# catalyst300/rq3bp_final_pre_stress_backup.txt).


def cash_diag_setup(algo):
    raw = algo.get_parameter("reserve_pct", None)
    if raw is not None:
        algo.settings.free_portfolio_value_percentage = float(raw)
    eff = algo.settings.free_portfolio_value_percentage
    algo.log("CAT300_CD_RESERVE raw=%s parsed=%.4f effective=%.4f"
             % (raw, float(raw) if raw is not None else 0.05, eff))
    st = {"min": None, "mtv": None, "mind": None, "neg": 0, "eps": 0,
          "run": 0, "long": 0, "gross": 0.0, "rows": 0}

    def _cap():
        pf = algo.portfolio
        cash = float(pf.cash)
        tv = float(pf.total_portfolio_value)
        gross = abs(float(pf.total_holdings_value))
        if tv > 0:
            g = gross / tv
            if g > st["gross"]:
                st["gross"] = g
        if st["min"] is None or cash < st["min"]:
            st["min"], st["mtv"], st["mind"] = cash, tv, algo.time.date()
        if cash < 0:
            st["neg"] += 1
            st["run"] += 1
            if st["run"] > st["long"]:
                st["long"] = st["run"]
            if st["run"] == 1:
                st["eps"] += 1
        else:
            st["run"] = 0
        st["rows"] += 1

    algo.schedule.on(algo.date_rules.every_day("QQQ"),
                     algo.time_rules.after_market_open("QQQ", 31), _cap)

    def _end():
        if st["rows"] == 0:
            algo.log("CAT300_CD rows=0")
            return
        pct = 100.0 * st["min"] / st["mtv"] if st["mtv"] else 0.0
        algo.log("CAT300_CD min_cash=%.2f (%.4f%% @%s) neg_days=%d eps=%d "
                 "longest=%d max_gross=%.4f rows=%d"
                 % (st["min"], pct, st["mind"], st["neg"], st["eps"],
                    st["long"], st["gross"], st["rows"]))

    algo._cd_end = _end


def cash_diag_end(algo):
    end = getattr(algo, "_cd_end", None)
    if end is not None:
        end()

