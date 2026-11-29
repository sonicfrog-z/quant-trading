# probe_common.py
# Shared helpers for the Catalyst 300 - DEV Phase 3B-1 platform probes.
#
# Conventions (Phase 3B-1 directive, Section 5):
#   - Every evidence line is prefixed "PROBE " so log searches find it with a
#     short stem (underscore-suffixed search queries have failed before).
#   - Pre-registered assertions are logged at initialize BEFORE setup.
#   - Helpers never swallow runtime errors: if a called LEAN API does not
#     exist, the probe fails loudly and the call site is fixed.

from AlgorithmImports import *


def assert_log(algo, probe_id, text):
    """Emit a pre-registered assertion line (call at initialize, before setup)."""
    algo.log("PROBE %s ASSERT %s" % (probe_id, text))


def tstamp(algo):
    """Algorithm local time and UTC time, ISO formatted."""
    return "t=%s utc=%s" % (algo.time.isoformat(), algo.utc_time.isoformat())


def sym_name(symbol):
    """Ticker string of a Symbol (equity symbols carry the ticker in .value)."""
    return symbol.value


def acct(algo, tag):
    """Timestamped account-state snapshot: cash, unsettled cash, NAV, margin,
    holdings. Structured single line."""
    pm = algo.portfolio
    held = []
    for kvp in pm:
        h = kvp.value
        if h.quantity == 0:
            continue
        held.append("%s q=%d avg=%.4f mkt=%.4f" % (
            sym_name(kvp.key), h.quantity, h.average_price, h.price))
    algo.log(
        "PROBE ACCT %s %s cash=%.2f unsettled=%.2f tcv=%.2f margin_used=%.2f "
        "margin_rem=%.2f held=[%s]" % (
            tag, tstamp(algo), pm.cash, pm.unsettled_cash, pm.total_portfolio_value,
            pm.total_margin_used, pm.margin_remaining, "; ".join(held)))


def ensure_window(algo, y0, m0, d0, y1, m1, d1):
    """Set the default probe window unless the run supplied sd/ed parameters."""
    if getattr(algo, "_dates_explicit", False):
        return
    algo.set_start_date(y0, m0, d0)
    algo.set_end_date(y1, m1, d1)


def session_close(security, at_time):
    """Actual exchange close at/after at_time (exchange timezone), early-close
    and holiday aware. Never hardcodes 16:00 (directive C1)."""
    return security.exchange.hours.get_next_market_close(at_time, False)


def model_name(obj):
    """Stable name of a LEAN model object for the capability matrix."""
    return str(obj)
