from AlgorithmImports import *

# 3D-2R R10: INVALID-order classification for the live-path controller,
# moved out of catalyst300_live.py for file-size headroom.
#
# Default-to-block policy: only confirmed funding-class rejections route
# to the bounded batch replacement policy (recoverable); every other
# INVALID outcome stays a global Hard Halt. Unknown outcomes are never
# auto-cleared.

INVALID_RECOVERABLE_KEYS = ("insufficient buying power",
                            "insufficient funds")


def classify_invalid(message):
    m = (message or "").lower()
    return ("recoverable"
            if any(k in m for k in INVALID_RECOVERABLE_KEYS)
            else "unknown")


def handle_invalid(live, order_event):
    """Route one INVALID OrderStatus event for the live controller."""
    cls = classify_invalid(order_event.message)
    if cls == "recoverable":
        # Recoverable funding rejection: NO halt. The batch lifecycle
        # reconciles the residual and replaces the leg within the
        # bounded budget; budget exhaustion escalates to MANUAL review
        # (not a Hard Halt).
        live._live_invalid_recoverable = \
            getattr(live, "_live_invalid_recoverable", 0) + 1
        live.log(f"CAT300_LIVE_INVALID_RECOVERABLE "
                 f"{order_event.symbol.value} {order_event.message}")
    else:
        live._live_halt(f"invalid order {order_event.symbol} "
                        f"{order_event.message}")
