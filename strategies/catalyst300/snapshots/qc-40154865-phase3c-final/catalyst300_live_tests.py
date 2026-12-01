# QuantConnect Analysis Platform - do not delete.
from AlgorithmImports import *
from datetime import date

"""
P2 isolation module (Phase 3B-3): order-emitting test injections and the
synthetic self-test live HERE, not in the production engine. Every helper
is fail-closed: on an actual live deployment (lean live mode, or an
explicit deploy_authorized=1 configuration) the injection refuses to run
and the engine records the refusal instead of trading a test path.
"""


def _fail_closed(algo):
    if algo.live_mode or algo._live_authorized == "1":
        algo.log("CAT300_TEST_INJECT_REFUSED "
                 f"{algo.time.date()} live deployment - injection disabled")
        algo._test_injected = True
        return True
    return False


def pre_boot_inject(algo):
    """Test scaffolding, pre-boot only (production on_data routes here)."""
    if _fail_closed(algo):
        return
    if algo._test_open_order:
        bil = algo._securities["BIL"]
        if bil.price > 0:
            algo.limit_order(bil.symbol, 100,
                             round(float(bil.price) * 0.5, 2))
            algo.log("CAT300_TEST_INJECT open_order BIL limit 100 at 50% "
                     "price (resting, never fills)")
    if algo._test_external:
        spy = algo._test_spy
        if spy is not None and spy.price > 0:
            algo.market_order(spy.symbol, 10)
            algo.log("CAT300_TEST_INJECT external_holding SPY 10")
    algo._test_injected = True


def synthetic_selftest(algo):
    """Deterministic helper checks (no orders); the run halts after."""
    ok = []
    # _weight: market value over portfolio value, guarded for tpv <= 0.
    ok.append(("weight_pos", algo._weight(1000.0, 2000.0) == 0.5))
    ok.append(("weight_zero_hold", algo._weight(0.0, 2000.0) == 0.0))
    ok.append(("weight_neg_hold", algo._weight(-500.0, 2000.0) == -0.25))
    ok.append(("weight_zero_tpv", algo._weight(1000.0, 0.0) == 0.0))
    ok.append(("weight_neg_tpv", algo._weight(1000.0, -100.0) == 0.0))
    # _live_config_ok truth table: p1c only; live needs deploy_authorized=1.
    ok.append(("cfg_p1c_hist", algo._live_config_ok("p1c", False, "")))
    ok.append(("cfg_p1c_auth", algo._live_config_ok("p1c", True, "1")))
    ok.append(("cfg_p1c_unauth", not algo._live_config_ok("p1c", True, "")))
    ok.append(("cfg_other_variant",
               not algo._live_config_ok("v9", False, "")))
    ok.append(("cfg_other_live", not algo._live_config_ok("p1b", True, "1")))
    # 7-calendar-day freshness arithmetic boundary.
    ok.append(("seven_day_eq7",
               (date(2026, 1, 5) - date(2025, 12, 29)).days == 7))
    ok.append(("seven_day_gt8",
               (date(2026, 1, 6) - date(2025, 12, 29)).days == 8))
    algo.log(f"CAT300_TEST_SYNTH checks={sum(1 for _, v in ok if v)}"
             f"/{len(ok)} results={ok}")
